#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""授权鉴权指标：权限快照缓存与有效权限解析来源。"""
from prometheus_client import Counter

# 权限快照缓存请求计数(hit命中/miss未命中/read_error读异常/write_error写异常)
AUTHZ_SNAPSHOT_CACHE = Counter(
    "authz_snapshot_cache_total",
    "权限快照缓存请求计数(按结果分)",
    ["result"],
)

# 有效权限码解析来源计数(cache=快照命中/database=回源数据库)
AUTHZ_PERMISSION_RESOLVE = Counter(
    "authz_permission_resolve_total",
    "作用域权限码解析计数(按来源分)",
    ["source"],
)

# 鉴权拒绝计数(mode=on/shadow, reason=missing_code/not_member/...)
AUTHZ_DENIALS = Counter(
    "authz_denials_total",
    "鉴权拒绝计数(按模式与原因分)",
    ["mode", "reason"],
)
