#!/usr/bin/env python
# -*- coding: utf-8 -*-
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

"""
@File    : app_index.py
本地文件索引引擎(P3索引域, 方案§5.5 IndexEngine最小切片)

设计要点:
- 范围: 授权目录内文件元数据(路径/大小/mtime), 不索引文件内容——
  "找文件"场景MVP; 内容索引随IndexEngine后续演进
- 存储: SQLite FTS5(内嵌运行时自带), 文件名CJK bigram预分词列
  (与云端knowledge cjk_tokenizer同构, 中文文件名可检索)
- WAL降级(hermes apply_wal_with_fallback移植): 索引库可能位于网络盘
  同步目录, WAL不兼容文件系统自动降级journal_mode=DELETE
- 安全: 仅索引授权目录内文件; 全程本机, 零字节内容出隧道(v3铁律)
"""
import json
import os
import re
import sqlite3
import time

# 索引库默认位置(用户目录, 与安装目录解耦)
DEFAULT_DB_PATH = os.path.join(
    os.path.expanduser("~"), ".thxbro", "index.db",
)
# 单目录扫描文件数上限(防误授权巨型目录拖垮)
_MAX_FILES_PER_DIR = 200_000
# 忽略的目录名(系统/版本控制噪音)
_SKIP_DIRS = {".git", ".svn", "__pycache__", "node_modules", "$RECYCLE.BIN", "System Volume Information"}
# 检索返回上限
_SEARCH_LIMIT = 50
# bigram分词: CJK连续段两两组合, 拉丁/数字整词
# 捕获组保留CJK段(re.split无捕获组会丢弃分隔段)
_CJK_SPLIT_RE = re.compile(r"([\u4e00-\u9fff]+)")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")


def tokenize_name(name: str) -> str:
    """文件名预分词: CJK bigram + 拉丁整词(FTS5 unicode61对CJK不分词,
    预分词列与云端检索链路同构保证中文可命中)"""
    tokens = []
    for seg in _CJK_SPLIT_RE.split(name):
        if not seg:
            continue
        if _CJK_RE.fullmatch(seg):
            # CJK段: bigram(≥2字符) + 整段(保完整词命中优先级)
            tokens.extend(seg[i:i + 2] for i in range(max(1, len(seg) - 1)))
            tokens.append(seg)
        else:
            tokens.append(seg)
    return " ".join(tokens)


class LocalFileIndex:
    """授权目录文件索引: 增量构建 + FTS检索"""

    def __init__(self, authorized_dirs, db_path: str = DEFAULT_DB_PATH):
        self._dirs = [os.path.abspath(d) for d in authorized_dirs]
        self._db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        os.makedirs(os.path.dirname(self._db_path), exist_ok=True)
        conn = sqlite3.connect(self._db_path)
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            # WAL降级(方案§5.5: 网络盘等不兼容文件系统自动回退)
            try:
                conn.execute("PRAGMA journal_mode=WAL")
            except sqlite3.OperationalError:
                conn.execute("PRAGMA journal_mode=DELETE")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS files (
                    path TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    size INTEGER NOT NULL,
                    mtime REAL NOT NULL,
                    indexed_at REAL NOT NULL
                )
            """)
            # FTS5表: name_tokens为预分词列(bigram), path/size/mtime冗余便于直出
            conn.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS files_fts USING fts5(
                    name_tokens, path, size, mtime
                )
            """)
            # 元数据表(键值): 记录最近构建时间, 供"索引过旧"引导判定(S1.3)
            conn.execute(
                "CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT)"
            )

    def build(self) -> dict:
        """增量索引: walk授权目录, 新增/变更upsert, 消失删除"""
        started = time.time()
        conn = self._connect()
        seen = set()
        added = updated = skipped = 0
        try:
            cur = conn.cursor()
            for root_dir in self._dirs:
                count = 0
                for dirpath, dirnames, filenames in os.walk(root_dir):
                    dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
                    for filename in filenames:
                        count += 1
                        if count > _MAX_FILES_PER_DIR:
                            skipped += 1
                            continue
                        full = os.path.join(dirpath, filename)
                        try:
                            stat = os.stat(full)
                        except OSError:
                            continue
                        seen.add(full)
                        row = cur.execute(
                            "SELECT mtime FROM files WHERE path=?", (full,)
                        ).fetchone()
                        if row is None:
                            cur.execute(
                                "INSERT INTO files VALUES(?,?,?,?,?)",
                                (full, filename, stat.st_size, stat.st_mtime, started),
                            )
                            cur.execute(
                                "INSERT INTO files_fts(name_tokens,path,size,mtime) VALUES(?,?,?,?)",
                                (tokenize_name(filename), full, stat.st_size, stat.st_mtime),
                            )
                            added += 1
                        elif row[0] != stat.st_mtime:
                            cur.execute(
                                "UPDATE files SET name=?,size=?,mtime=?,indexed_at=? WHERE path=?",
                                (filename, stat.st_size, stat.st_mtime, started, full),
                            )
                            cur.execute("DELETE FROM files_fts WHERE path=?", (full,))
                            cur.execute(
                                "INSERT INTO files_fts(name_tokens,path,size,mtime) VALUES(?,?,?,?)",
                                (tokenize_name(filename), full, stat.st_size, stat.st_mtime),
                            )
                            updated += 1
            # 消失文件清理
            removed = 0
            for (path,) in cur.execute("SELECT path FROM files").fetchall():
                if path not in seen:
                    cur.execute("DELETE FROM files WHERE path=?", (path,))
                    cur.execute("DELETE FROM files_fts WHERE path=?", (path,))
                    removed += 1
            conn.commit()
            cur.execute(
                "INSERT OR REPLACE INTO meta(k, v) VALUES('built_at', ?)",
                (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(started)),),
            )
            conn.commit()
        finally:
            conn.close()
        return {
            "ok": True, "added": added, "updated": updated, "removed": removed,
            "skipped": skipped, "elapsed_ms": int((time.time() - started) * 1000),
        }

    def search(self, query: str, limit: int = _SEARCH_LIMIT) -> dict:
        """FTS检索: query经同款bigram分词后match(OR语义)"""
        tokens = tokenize_name(query).split()
        if not tokens:
            return {"ok": True, "total": 0, "hits": []}
        match_expr = " OR ".join(f'"{t}"' for t in tokens)
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT path, size, mtime FROM files_fts WHERE files_fts MATCH ? "
                "ORDER BY rank LIMIT ?",
                (match_expr, max(1, min(limit, _SEARCH_LIMIT))),
            ).fetchall()
        except sqlite3.OperationalError as e:
            return {"ok": False, "error": f"检索失败: {e}", "total": 0, "hits": []}
        finally:
            conn.close()
        return {
            "ok": True, "total": len(rows),
            "hits": [
                {"path": p, "size": s,
                 "mtime": time.strftime("%Y-%m-%d %H:%M", time.localtime(m))}
                for p, s, m in rows
            ],
        }

    def stats(self) -> dict:
        conn = self._connect()
        try:
            (total,) = conn.execute("SELECT COUNT(*) FROM files").fetchone()
            (db_size,) = conn.execute(
                "SELECT page_count*page_size FROM pragma_page_count(), pragma_page_size()"
            ).fetchone()
            (built_at,) = conn.execute(
                "SELECT v FROM meta WHERE k='built_at'"
            ).fetchone() or (None,)
        finally:
            conn.close()
        return {"ok": True, "files": total, "db_bytes": db_size,
                "built_at": built_at, "dirs": self._dirs}


def handle_index_op(args: list, authorized_dirs, db_path: str = None) -> str:
    """@app-index入口: build|search <q>|status → JSON结果(供云端工具解析)

    只读内建能力(无shell注入面, 不经命令审批); 目录范围硬约束授权目录;
    db_path默认用户目录(APP_INDEX_DB可覆盖, 供测试隔离)。
    """
    try:
        op = args[0] if args else "status"
        index = LocalFileIndex(
            authorized_dirs, db_path or os.environ.get("APP_INDEX_DB") or DEFAULT_DB_PATH,
        )
        if op == "build":
            result = index.build()
        elif op == "search":
            if len(args) < 2:
                return json.dumps({"ok": False, "error": "缺少检索词"}, ensure_ascii=False)
            result = index.search(" ".join(args[1:]))
            # 空命中附带索引健康度(S1.3): 供云端区分"索引空/过旧"与"确实无此文件"
            if result.get("ok") and not result.get("total"):
                stat = index.stats()
                result["index_stats"] = {
                    "files": stat.get("files", 0),
                    "built_at": stat.get("built_at"),
                    "dirs": len(authorized_dirs or []),
                }
        else:
            result = index.stats()
        return json.dumps(result, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)
