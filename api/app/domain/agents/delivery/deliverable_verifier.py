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

"""交付验证环核验器(Q2): 计划验收判据的机器核验(吸收Super-Agent投机执行精神)

设计思路:
1.计划期把交付预期固化为结构化判据("文件存在/内容包含"),SUMMARIZING前
  由本核验器对照"会话文件+沙箱扫描合并清单"逐条核对——泛化批次45附件
  门禁(从"0文件回退"升级为"判据级核验"),未达回退修复,超限降级交付;
2.核验为只读操作(存在性对账清单,内容检查走沙箱read_file头部窗口),
  全自动核验严禁向用户提问(交付红线保持);
3.三态结论(passed/failed/unverifiable): "无法判定"绝不按通过计——
  判据不可解析、沙箱探测/读取异常都是核验条件不足,单独计数并计入观测,
  是否阻断交付由调用方的严格开关决定(默认不阻断,保证存量计划可用);
4.判据格式在计划期收敛(normalize_acceptance_criteria): 不可解析的判据
  在计划生成时即剔除(降级为不校验)并计数,不留到交付期静默跳过;
5.交付清单按格式白名单过滤,非交付格式判据(.txt/.md等)直接以沙箱
  文件系统求证,避免误判未产出。
"""
import logging
import re
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from app.domain.ports.sandbox.sandbox import Sandbox
from app.domain.ports.sandbox.contract import SANDBOX_WORKDIR

logger = logging.getLogger(__name__)

# 判据核验结论(三态): passed=明确达成 / failed=明确未达成 / unverifiable=核验条件不足
VERDICT_PASSED = "passed"
VERDICT_FAILED = "failed"
VERDICT_UNVERIFIABLE = "unverifiable"

# 判据类型: 两类可解析判据 + 不可解析(格式约定外)
KIND_FILE_EXISTS = "file_exists"
KIND_CONTENT_CONTAINS = "content_contains"
KIND_UNPARSEABLE = "unparseable"

# 内容包含判据的读取窗口(判据关键词应出现在交付物头部主体区;
# 全文读取代价高且大文件截断后尾部不可靠,头部窗口足以核验关键内容点)
_CONTENT_READ_MAX_LENGTH = 8000

# 判据解析正则: "文件存在: <path>" / "内容包含: <path> 关键词"<kw>"
_FILE_EXISTS_RE = re.compile(r"文件存在[:：]\s*(?P<path>\S+)")
_CONTENT_CONTAINS_RE = re.compile(r"内容包含[:：]\s*(?P<path>\S+)\s+关键词[\"“](?P<keyword>[^\"”]+)[\"”]")


@dataclass
class CriterionCheck:
    """单条判据核验结果(verdict为三态结论,passed仅为"明确通过"的便捷判断)"""
    criterion: str          # 原始判据文本
    kind: str               # file_exists / content_contains / unparseable
    verdict: str            # passed / failed / unverifiable
    detail: str = ""        # 核验说明(失败原因/无法判定原因)

    @property
    def passed(self) -> bool:
        """仅"明确达成"为True(unverifiable不算通过)"""
        return self.verdict == VERDICT_PASSED


@dataclass
class VerificationReport:
    """整轮核验报告(三态分别计数)"""
    checks: List[CriterionCheck] = field(default_factory=list)

    def count(self, verdict: str) -> int:
        """按结论统计条数

        Args:
            verdict: 判定结果
        """
        return sum(1 for check in self.checks if check.verdict == verdict)

    @property
    def passed_count(self) -> int:
        """统计通过数量
        """
        return self.count(VERDICT_PASSED)

    @property
    def failed_count(self) -> int:
        """统计失败数量
        """
        return self.count(VERDICT_FAILED)

    @property
    def unverifiable_count(self) -> int:
        """无法判定条数(不可解析/沙箱探测或读取异常),绝不按通过计"""
        return self.count(VERDICT_UNVERIFIABLE)

    @property
    def failed_details(self) -> List[str]:
        """硬失败明细(触发修复回退的唯一依据,unverifiable不计入)"""
        return [
            f"{c.criterion}(原因: {c.detail})"
            for c in self.checks if c.verdict == VERDICT_FAILED
        ]

    @property
    def unverifiable_details(self) -> List[str]:
        """无法判定明细(交付时间线可见,便于用户与运维定位判据/沙箱问题)"""
        return [
            f"{c.criterion}(原因: {c.detail})"
            for c in self.checks if c.verdict == VERDICT_UNVERIFIABLE
        ]

    @property
    def verdict(self) -> str:
        """整轮结论: 失败优先,其次无法判定,全通过才是passed"""
        if self.failed_count:
            return VERDICT_FAILED
        if self.unverifiable_count:
            return VERDICT_UNVERIFIABLE
        return VERDICT_PASSED

    @property
    def all_passed(self) -> bool:
        """全部判据明确通过(unverifiable不算通过)"""
        return self.verdict == VERDICT_PASSED

    def blocking_details(self, strict_unverifiable: bool = False) -> List[str]:
        """参与修复回退的明细

        默认只回退硬失败: 无法判定多由判据格式/沙箱抖动引起,存量计划
        不应因此直接失败;开启严格开关后才把 unverifiable 一并计入。

        Args:
            strict_unverifiable: 严格不可验证模式
        """
        details = list(self.failed_details)
        if strict_unverifiable:
            details.extend(self.unverifiable_details)
        return details


def parse_criterion(criterion: str) -> Tuple[str, Optional[str], Optional[str]]:
    """解析单条判据文本为(类型,路径,关键词)三元组

    Args:
        criterion: 判据原文(约定格式见ACCEPTANCE_CRITERIA_SPEC_ZH)

    Returns:
        (kind, path, keyword);不可解析时kind为"unparseable"
    """
    text = criterion.strip()
    match = _CONTENT_CONTAINS_RE.search(text)
    if match:
        return KIND_CONTENT_CONTAINS, match.group("path"), match.group("keyword")
    match = _FILE_EXISTS_RE.search(text)
    if match:
        return KIND_FILE_EXISTS, match.group("path"), None
    return KIND_UNPARSEABLE, None, None


def normalize_acceptance_criteria(plan) -> List[str]:
    """计划期收敛判据: 剔除不可解析/空判据(降级为不校验),返回被剔除原文

    判据格式错误不应留到交付期才静默跳过——计划生成即剔除并计数,
    使"计划里写下的判据"天然可核验;存量已落库计划仍由交付期记为
    unverifiable 并在交付摘要可见(向后兼容,不直接判失败)。

    Args:
        plan: 计划
    """
    dropped: List[str] = []
    for step in getattr(plan, "steps", None) or []:
        criteria = getattr(step, "acceptance_criteria", None)
        if not criteria:
            continue
        kept: List[str] = []
        for criterion in criteria:
            if not isinstance(criterion, str) or not criterion.strip():
                continue
            text = criterion.strip()
            if parse_criterion(text)[0] == KIND_UNPARSEABLE:
                dropped.append(text)
                continue
            kept.append(text)
        step.acceptance_criteria = kept
    if dropped:
        logger.warning(f"Dropped {len(dropped)} unparseable acceptance criteria during planning (fallback to no verification): {dropped}")
        try:
            from app.core.metrics import AGENT_DELIVERY_GUARD
            AGENT_DELIVERY_GUARD.labels(stage="criteria_plan", result="dropped").inc(len(dropped))
        except Exception:
            pass  # 指标异常不阻断计划生成
    return dropped


class DeliverableVerifier:
    """计划验收判据核验器(会话级,只读,全自动)"""

    def __init__(self, sandbox: Sandbox, session_id: str = "") -> None:
        """构造函数,完成核验器初始化

        Args:
            sandbox: 沙箱实例(内容包含判据的只读通道)
            session_id: 会话id(日志观测用)
        """
        self._sandbox = sandbox
        self._session_id = session_id

    async def verify(self, criteria: List[str], known_files: List[str]) -> VerificationReport:
        """对照已知文件清单核验全部判据

        Args:
            criteria: 判据原文列表(计划各步骤汇总)
            known_files: 会话文件+沙箱扫描合并清单(沙箱绝对路径)

        Returns:
            核验报告(failed仅来自格式合法且明确未达成的判据)
        """
        report = VerificationReport()
        for criterion in criteria:
            if not criterion or not criterion.strip():
                continue
            kind, path, keyword = parse_criterion(criterion)
            if kind == KIND_UNPARSEABLE:
                self._record(
                    report, criterion, kind, VERDICT_UNVERIFIABLE,
                    "判据格式不可解析,无法核验",
                )
                continue
            resolved = self._resolve_path(path, known_files)
            if resolved is None:
                # 交付清单按"最终交付格式白名单"过滤,不含.txt/.md/.json等过程格式;
                # 判据常指向这类文件,必须直接向沙箱求证,否则必然误判为未产出
                probed, resolved = await self._probe_sandbox(path)
                if not probed:
                    self._record(
                        report, criterion, kind, VERDICT_UNVERIFIABLE,
                        "沙箱存在性探测失败,无法核验",
                    )
                    continue
            if resolved is None:
                # 清单与沙箱均未发现: 文件确未生成,按失败计并触发修复回退
                self._record(
                    report, criterion, kind, VERDICT_FAILED,
                    f"文件[{path}]未在交付清单且沙箱中不存在",
                )
                continue
            if kind == KIND_FILE_EXISTS:
                self._record(report, criterion, kind, VERDICT_PASSED, f"已产出: {resolved}")
                continue
            # content_contains: 沙箱只读头部窗口核对关键词
            try:
                read_result = await self._sandbox.read_file(
                    filepath=resolved, max_length=_CONTENT_READ_MAX_LENGTH,
                )
                if read_result is None or not read_result.success:
                    # 读取失败(非异常返回)同属核验条件不足,不判失败也不判通过
                    self._record(
                        report, criterion, kind, VERDICT_UNVERIFIABLE,
                        "沙箱读取失败,无法核验内容",
                    )
                    continue
                content = read_result.data if isinstance(read_result.data, str) else str(read_result.data or "")
                hit = keyword in content
                self._record(
                    report, criterion, kind,
                    VERDICT_PASSED if hit else VERDICT_FAILED,
                    "关键词命中" if hit else f"文件头部{_CONTENT_READ_MAX_LENGTH}字符未发现关键词[{keyword}]",
                )
            except Exception as e:
                # 沙箱读取异常: 核验条件不足,不判失败(核验器故障不阻塞交付)
                self._record(
                    report, criterion, kind, VERDICT_UNVERIFIABLE,
                    f"沙箱读取异常,无法核验内容: {e}",
                )
        logger.info(
            f"Delivery verification loop completed: session={self._session_id}, "
            f"criteria={len(report.checks)}, passed={report.passed_count}, "
            f"failed={report.failed_count}, unverifiable={report.unverifiable_count}"
        )
        return report

    @staticmethod
    def _record(
        report: VerificationReport,
        criterion: str,
        kind: str,
        verdict: str,
        detail: str,
    ) -> None:
        """登记单条核验结论"""
        report.checks.append(CriterionCheck(
            criterion=criterion, kind=kind, verdict=verdict, detail=detail,
        ))

    async def _probe_sandbox(self, path: str) -> Tuple[bool, Optional[str]]:
        """向沙箱求证判据路径是否存在,返回(探测是否成功, 绝对路径)

        判据里的相对路径以沙箱工作目录为基准(与工具写入口径一致)。
        探测本身失败(沙箱异常)与"文件不存在"必须区分: 前者记无法判定,
        后者才是判据硬失败,否则沙箱故障会误判成交付未达成。
        """
        raw = path.strip()
        candidate = raw if raw.startswith("/") else f"{SANDBOX_WORKDIR}/{raw.lstrip('./')}"
        try:
            result = await self._sandbox.check_file_exists(candidate)
        except Exception as e:
            logger.debug(f"Sandbox existence probe for criterion path [{path}] raised (cannot determine): {e}")
            return False, None
        if result is None or not result.success:
            return False, None
        data = result.data
        exists = data.get("exists") if isinstance(data, dict) else getattr(data, "exists", None)
        return True, candidate if exists else None

    @staticmethod
    def _resolve_path(path: str, known_files: List[str]) -> Optional[str]:
        """判据路径对账: 精确命中或后缀命中(判据用相对路径,清单为沙箱绝对路径)

        Returns:
            命中的清单路径;未命中返回None
        """
        normalized = path.strip().lstrip("./")
        if not normalized:
            return None
        for known in known_files:
            if not known:
                continue
            if known == path or known.endswith(f"/{normalized}") or known == normalized:
                return known
        return None