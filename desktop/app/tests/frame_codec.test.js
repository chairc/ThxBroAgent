// Copyright 2026 ThxBro Contributors
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

const assert = require('node:assert/strict');
const { PassThrough } = require('node:stream');
const { test } = require('node:test');
const { configureSidecarEncoding, toFrame } = require('../frame_codec');

test('each child stream preserves Chinese and emoji at every byte boundary', function () {
  const child = { stdout: new PassThrough(), stderr: new PassThrough() };
  configureSidecarEncoding(child);
  const out = '{"path":"资料📁"}\n{"name":"文件"}\n';
  const err = '连接失败🔌';
  let received = '';
  let diagnostic = '';
  child.stdout.on('data', function collect(text) { received += text; });
  child.stderr.on('data', function collectError(text) { diagnostic += text; });
  const output = Buffer.from(out);
  const errors = Buffer.from(err);
  for (let i = 0; i < output.length; i++) {
    child.stdout.write(output.subarray(i, i + 1));
    if (i < errors.length) child.stderr.write(errors.subarray(i, i + 1));
  }
  child.stdout.end();
  child.stderr.end();
  assert.equal(received, out);
  assert.equal(diagnostic, err);
});

test('stdin remains a single ASCII-safe line', function () {
  const payload = { path: '文档📁', text: 'first\nsecond' };
  const frame = toFrame(payload);
  assert.match(frame, /^[\x20-\x7e]+\n$/);
  assert.deepEqual(JSON.parse(frame), payload);
});
