#!/usr/bin/env python3
# Copyright 2026 ThxBro Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Read-only, dependency-free Streamable HTTP query client for one XLan tool."""
import argparse
import datetime
import json
import os
from pathlib import Path
import re
import socket
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

SUPPORTED_PROTOCOLS = ('2025-06-18', '2025-03-26', '2025-11-25')
MAX_RESPONSE_BYTES = 8 * 1024 * 1024

class QueryError(Exception):
    def __init__(self, code, message, details=None):
        super().__init__(message)
        self.code, self.details = code, details

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise QueryError('INVALID_ARGUMENTS', message)

def emit(value):
    print(json.dumps(value, ensure_ascii=False, separators=(',', ':')))

def validate_arguments(value, config):
    if not isinstance(value, dict):
        raise QueryError('INVALID_ARGUMENTS', '查询参数必须是 JSON 对象。')
    schema = config['input_schema']
    properties = schema['properties']
    extra = sorted(set(value) - set(properties))
    if extra:
        raise QueryError('INVALID_ARGUMENTS', '不支持的参数：' + ', '.join(extra))
    for key in schema.get('required', []):
        if not isinstance(value.get(key), str) or not value[key].strip():
            raise QueryError('INVALID_ARGUMENTS', '请提供非空字符串参数：' + key)
    for key, item in value.items():
        spec = properties[key]
        nullable = any(s.get('type') == 'null' for s in spec.get('anyOf', []))
        if item is None and nullable:
            continue
        if not isinstance(item, str) or not item.strip():
            raise QueryError('INVALID_ARGUMENTS', key + ' 必须是非空字符串。')
        if key.startswith('date_range_'):
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', item):
                raise QueryError('INVALID_ARGUMENTS', key + ' 必须为 YYYY-MM-DD。')
            try:
                datetime.date.fromisoformat(item)
            except ValueError:
                raise QueryError('INVALID_ARGUMENTS', key + ' 不是有效日期。')
    if value.get('lang', 'zh') not in ('zh', 'en'):
        raise QueryError('INVALID_ARGUMENTS', 'lang 仅支持 zh 或 en。')
    if value.get('date_range_start') and value.get('date_range_end'):
        if value['date_range_start'] > value['date_range_end']:
            raise QueryError('INVALID_ARGUMENTS', '起始日期不能晚于截止日期。')
    return value

class McpClient:
    def __init__(self, config, timeout_ms):
        self.config = config
        self.url = os.environ.get('XLAN_MCP_URL') or config['endpoint']
        parsed = urlsplit(self.url)
        if parsed.username or parsed.password or parsed.fragment or not parsed.hostname:
            raise QueryError('INVALID_ENDPOINT', '服务地址不能包含账号、密码或片段。')
        if parsed.scheme != 'https' and not (parsed.scheme == 'http' and parsed.hostname in ('localhost', '127.0.0.1', '::1')):
            raise QueryError('INVALID_ENDPOINT', '远程服务必须使用 HTTPS。')
        self.timeout = timeout_ms / 1000
        self.deadline = time.monotonic() + max(45, self.timeout * 2)
        self.protocol = config.get('protocol_version', '2025-06-18')
        self.session = None
        self.counter = 0
        self.opener = build_opener(NoRedirect())

    def send(self, method, params=None, notification=False):
        self.counter += 1
        request_id = None if notification else self.counter
        packet = {'jsonrpc': '2.0', 'method': method}
        if params is not None:
            packet['params'] = params
        if request_id is not None:
            packet['id'] = request_id
        headers = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'}
        if self.session:
            headers['Mcp-Session-Id'] = self.session
        if method != 'initialize':
            headers['MCP-Protocol-Version'] = self.protocol
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise QueryError('TIMEOUT', '查询超时，请缩小日期范围后再试一次。')
        request = Request(self.url, data=json.dumps(packet, ensure_ascii=False).encode('utf-8'), headers=headers, method='POST')
        try:
            with self.opener.open(request, timeout=min(self.timeout, remaining)) as response:
                if response.headers.get('Mcp-Session-Id'):
                    self.session = response.headers['Mcp-Session-Id']
                if notification:
                    return None
                if 'text/event-stream' in response.headers.get('Content-Type', ''):
                    message = self.read_sse(response, request_id)
                else:
                    data = response.read(MAX_RESPONSE_BYTES + 1)
                    if len(data) > MAX_RESPONSE_BYTES:
                        raise QueryError('RESPONSE_TOO_LARGE', '返回内容过大，请缩小查询范围。')
                    message = json.loads(data.decode('utf-8-sig'))
        except HTTPError as exc:
            if exc.code in (401, 403):
                raise QueryError('AUTH_REQUIRED', '原查询服务返回未授权或禁止访问，请联系服务维护方确认访问权限。')
            if exc.code == 404 and self.session:
                raise QueryError('SESSION_EXPIRED', '服务会话已失效，可重新执行本次查询一次。')
            raise QueryError('HTTP_ERROR', '原查询服务返回 HTTP ' + str(exc.code) + '。')
        except (socket.timeout, TimeoutError):
            raise QueryError('TIMEOUT', '查询超时，请缩小日期范围后再试一次。')
        except URLError as exc:
            if isinstance(exc.reason, (socket.timeout, TimeoutError)):
                raise QueryError('TIMEOUT', '查询超时，请缩小日期范围后再试一次。')
            raise QueryError('NETWORK_ERROR', '无法连接原查询服务，请检查网络、代理或服务状态。')
        except (UnicodeError, json.JSONDecodeError):
            raise QueryError('PROTOCOL_ERROR', '原服务未返回可解析的 MCP JSON 数据。')
        if not isinstance(message, dict) or message.get('jsonrpc') != '2.0' or message.get('id') != request_id:
            raise QueryError('PROTOCOL_ERROR', '原服务响应与当前请求不匹配。')
        if message.get('error') is not None:
            err = message['error']
            raise QueryError('RPC_ERROR', str(err.get('message', 'MCP 调用失败')), {'rpc_code': err.get('code')})
        if 'result' not in message:
            raise QueryError('PROTOCOL_ERROR', 'MCP 响应缺少 result。')
        return message['result']

    def read_sse(self, response, request_id):
        fields, total = [], 0
        while True:
            if time.monotonic() >= self.deadline:
                raise QueryError('TIMEOUT', '查询超时，请缩小日期范围后再试一次。')
            raw = response.readline(MAX_RESPONSE_BYTES + 1)
            if not raw:
                break
            total += len(raw)
            if total > MAX_RESPONSE_BYTES:
                raise QueryError('RESPONSE_TOO_LARGE', '返回内容过大，请缩小查询范围。')
            line = raw.decode('utf-8-sig').rstrip('\r\n')
            if line == '':
                if fields:
                    message = json.loads('\n'.join(fields))
                    fields = []
                    if isinstance(message, dict) and message.get('id') == request_id:
                        return message
            elif line.startswith('data:'):
                data = line[5:]
                fields.append(data[1:] if data.startswith(' ') else data)
        if fields:
            message = json.loads('\n'.join(fields))
            if isinstance(message, dict) and message.get('id') == request_id:
                return message
        raise QueryError('PROTOCOL_ERROR', 'MCP 数据流结束，但未收到当前查询结果。')

    def initialize(self):
        result = self.send('initialize', {'protocolVersion': self.protocol, 'capabilities': {},
                           'clientInfo': {'name': self.config['skill_name'] + '-skill', 'version': '1.1.0'}})
        negotiated = result.get('protocolVersion')
        if negotiated not in SUPPORTED_PROTOCOLS:
            raise QueryError('PROTOCOL_ERROR', '服务协商了暂不支持的 MCP 协议版本。')
        self.protocol = negotiated
        if not isinstance(result.get('capabilities', {}).get('tools'), dict):
            raise QueryError('PROTOCOL_ERROR', '原服务未声明工具调用能力。')
        self.send('notifications/initialized', notification=True)
        return result.get('serverInfo', {})

    def close(self):
        if not self.session:
            return
        headers = {'Mcp-Session-Id': self.session, 'MCP-Protocol-Version': self.protocol}
        try:
            with self.opener.open(Request(self.url, headers=headers, method='DELETE'), timeout=2):
                pass
        except Exception:
            pass

def format_result(result, config):
    if not isinstance(result, dict) or not isinstance(result.get('content'), list):
        raise QueryError('PROTOCOL_ERROR', '工具结果缺少 content 列表。')
    text = '\n'.join(block.get('text', '') for block in result['content'] if isinstance(block, dict) and block.get('type') == 'text')
    structured = result.get('structuredContent')
    if isinstance(structured, dict) and isinstance(structured.get('result'), str):
        text = structured['result']
    error = None
    if result.get('isError'):
        error = {'code': 'TOOL_ERROR', 'message': text or '查询工具报告错误。'}
    elif any(marker in text[:180] for marker in ('查询服务暂时不可用', '服务暂时不可用', '查询超时', '查询失败')):
        error = {'code': 'UPSTREAM_ERROR', 'message': text}
    elif not text.strip() and not structured:
        raise QueryError('EMPTY_RESULT', '原工具返回空内容，未获得可用查询结果。')
    output = {'ok': error is None, 'tool': config['tool_name'], 'result': text,
              'content': result['content'], 'structured_content': structured,
              'queried_at': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    if error:
        output['error'] = error
    return output

def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    config = json.loads(Path(__file__).with_name('service.json').read_text(encoding='utf-8-sig'))
    parser = Parser(description=config['display_name'], add_help=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--json')
    group.add_argument('--input-file')
    group.add_argument('--health', action='store_true')
    group.add_argument('--schema', action='store_true')
    group.add_argument('--help', action='store_true')
    parser.add_argument('--timeout-ms', type=int, default=config.get('timeout_ms', 30000))
    client = None
    try:
        args = parser.parse_args()
        if args.help:
            emit({'ok': True, 'tool': config['tool_name'], 'usage': 'python3 scripts/query.py --input-file templates/request.json',
                  'options': ['--json JSON', '--input-file PATH', '--schema', '--health', '--timeout-ms 30000'],
                  'runtime': 'Python >=3.8; standard library only'})
            return 0
        if args.schema:
            emit({'ok': True, 'tool': config['tool_name'], 'input_schema': config['input_schema']})
            return 0
        if not 100 <= args.timeout_ms <= 120000:
            raise QueryError('INVALID_ARGUMENTS', 'timeout-ms 应介于 100 和 120000 之间。')
        if not args.health:
            if args.json is None and args.input_file is None:
                raise QueryError('INVALID_ARGUMENTS', '请用 --input-file 提供 UTF-8 JSON 请求文件，或使用 --json。')
            try:
                payload = args.json if args.json is not None else Path(args.input_file).read_text(encoding='utf-8-sig')
                arguments = validate_arguments(json.loads(payload), config)
            except (OSError, json.JSONDecodeError, UnicodeError):
                raise QueryError('INVALID_ARGUMENTS', '请求文件无法读取，或内容不是有效的 UTF-8 JSON。')
        client = McpClient(config, args.timeout_ms)
        server = client.initialize()
        if args.health:
            tools, cursor = [], None
            for _ in range(20):
                page = client.send('tools/list', {'cursor': cursor} if cursor else {})
                tools.extend(page.get('tools', []))
                cursor = page.get('nextCursor')
                if not cursor:
                    break
            if not any(t.get('name') == config['tool_name'] for t in tools):
                raise QueryError('TOOL_UNAVAILABLE', '原服务没有开放本技能对应的查询工具。')
            emit({'ok': True, 'tool': config['tool_name'], 'reachable': True, 'tool_available': True,
                  'protocol_version': client.protocol, 'server': server})
            return 0
        result = format_result(client.send('tools/call', {'name': config['tool_name'], 'arguments': arguments}), config)
        emit(result)
        return 0 if result['ok'] else 1
    except QueryError as exc:
        err = {'code': exc.code, 'message': str(exc)}
        if exc.details is not None:
            err['details'] = exc.details
        emit({'ok': False, 'tool': config['tool_name'], 'error': err})
        return 2 if exc.code == 'INVALID_ARGUMENTS' else 1
    except Exception:
        emit({'ok': False, 'tool': config['tool_name'], 'error': {'code': 'CLIENT_ERROR', 'message': '查询客户端发生异常，请检查运行环境或联系技能维护方。'}})
        return 1
    finally:
        if client:
            client.close()

if __name__ == '__main__':
    sys.exit(main())
