# Spec Coding 工作区

> 本目录是项目从 vibe coding 转向 **Spec Coding（规格驱动开发）** 的唯一入口。
> 生效范围：所有由 AI（Cursor / Trae / Claude Code 等）参与的后端、前端、桌面端、沙箱与文档改动。
> 硬约束正文见 [CONSTITUTION.md](./CONSTITUTION.md)；适配度评估见 [ASSESSMENT.md](./ASSESSMENT.md)。

---

## 1. 为什么要转

本项目已是 28 万行级、前后端 + 桌面端 + 沙箱的准生产系统，单人主导、AI 高频参与、日均提交约 11 次。
在这个体量下，"想到哪改到哪"的 vibe coding 有三个不可控：

1. **契约漂移**：SSE 事件字段、`{code,msg,data}` 响应体被顺手改动，前端静默降级或报错。
2. **隐式耦合**：`api/app/application/agents/service.py`、`api/app/domain/agents/core/agent_base.py` 等热点文件被多轮改写的上下文只有 AI 记忆里那一份。
3. **不可验证的"完成"**：没有验收断言，AI 说"已实现"但没人能证明开关关闭时行为不变。

Spec Coding 用"先冻结规格、再按任务清单实现、最后按清单验收"替代"边聊边改"。

## 2. 目录结构

```
.specs/
├── README.md              # 本文件：工作流与索引
├── CONSTITUTION.md        # 项目开发约束（全栈硬规则，AI 必读）
├── APPLICATION_LAYOUT.md  # 应用层目录规范（门面 + 共享基座 + 能力子包）
├── INFRASTRUCTURE_LAYOUT.md # 基础设施层规范（端口适配器 + 持久化 + 外部能力）
├── FRONTEND_GUIDE.md      # 前端细则（技术栈 / 组件规范 / 权限规范 / 接口契约快照）
├── ASSESSMENT.md          # Spec Coding 适配度评估与备选约束方案
├── templates/
│   ├── spec.md            # 规格模板
│   ├── tasks.md           # 任务清单模板
│   └── checklist.md       # 提交/验收自检清单模板
└── features/
    └── YYYYMM-<slug>/     # 一个功能单元一个目录
        ├── spec.md
        ├── tasks.md
        └── checklist.md
```

> `docs/` 被 `.gitignore` 的 `**/docs/` 屏蔽（现有文档靠 `git add -f` 入库）。
> 入版本库的仅为上列长期规约与模板；具体功能的规格、任务清单与偏差记录属于本地工作产物，不入库。

## 3. 六步工作流

| 步骤 | 动作 | 产出 | 门禁 |
|---|---|---|---|
| ① 定级 | 按 §4 判断本次改动的级别 | — | L2 及以上必须走本流程 |
| ② 写规格 | 复制 `templates/spec.md`，写目标/非目标/契约/开关/测试 | `spec.md`（状态 draft） | 用户或负责人确认后才可转 approved |
| ③ 拆任务 | 复制 `templates/tasks.md`，拆到"一次提交可完成"的粒度 | `tasks.md` | 每项都能独立验证、独立回退 |
| ④ 实现 | 严格按 `tasks.md` 顺序改代码，一单元一提交 | 代码 + 测试 | 不允许超出规格范围"顺手优化"；提交信息必须全英文并符合 C6 |
| ⑤ 验收 | 按 `templates/checklist.md` 逐项勾选，跑全量回归 | `checklist.md` + 回归数字 | 未勾满不得声明完成 |
| ⑥ 同步文档 | 按 [CONSTITUTION C11](./CONSTITUTION.md) 更新受影响目录 README | README 变更 | 目录结构 / 模块表 / 依赖边界与代码一致 |

**残留清理（C12）**：代码改动完成后，须在受影响范围（含前端、桌面端、沙箱、测试与脚本）检索并清除本次改动造成的死代码——未引用的方法 / 类 / 参数 / 导入 / 配置项 / 类型定义、被注释掉的旧实现与临时调试代码；确需保留须在 `spec.md` 偏差记录写明理由。与本单元无关的历史死代码不得顺手删除。

**状态流转**：`draft → approved → implementing → verifying → done`，异常终止标 `abandoned` 并写明原因。
规格一旦 approved，实现与规格的**任何偏差都必须回写到 `spec.md` 的"偏差记录"章节**，不得只留在对话里。

**README 同步（C11）**：每个包目录都必须有 README；新增目录必须新建，新增 / 重命名 / 删除文件必须更新目录结构与模块表，职责或依赖变化必须改写对应段落。README 与代码不一致视为"未完成"。

**只读目录（CONSTITUTION §2）**：`api/skills/` 为第三方/内置技能包源，**禁止任何修改**（含新增、删除、重命名、格式化与批量补写许可文件头）；运行时事实源为数据库，确需更新技能包须由外部来源整体替换并经用户明确确认，任何提交不得包含该目录改动。

**提交信息（C6）**：提交信息的 subject、body 和 footer 均使用英文，格式为 `<type>(<scope>): <English summary>`，例如 `feat(ui): add session search`、`fix(login): handle expired tokens`、`i18n(prompts): sync English prompt assets`。`scope` 必填；允许的 type 与具体约定见 [CONSTITUTION C6](./CONSTITUTION.md)。

**i18n 同步（CONSTITUTION §2.1）**：涉及接口/界面文案、提示词、运行期文案或工具 schema 的改动，必须同步中英文并在规格中写明语言矩阵；中文提示词改动后先同步英文再执行 `manifest --sync`，`REPLY_LANGUAGE_MODE=off` 逐字一致断言不得省略。

## 4. 变更分级与准入

| 级别 | 判定 | 是否必须写 spec | 最低要求 |
|---|---|---|---|
| L0 | 单文件、单点修复（文案、样式、类型错误、测试修正） | 否 | 说清根因 + 跑相关测试 |
| L1 | 局部行为调整，不跨模块、不改契约（如单个组件的展示逻辑） | 否 | 简述意图 + 前端 `pnpm test` / 后端对应模块测试 |
| L2 | 新增功能、跨前后端、新增/修改接口或 SSE 事件 | **是** | 完整 `spec.md` + `tasks.md` + `checklist.md` |
| L3 | 架构调整、执行链路改造、数据模型变更、依赖升级 | **是 + 设计评审** | L2 全部 + 风险/回退方案 + 迁移与灰度计划 |

拿不准时按高一级处理。

**i18n 相关定级**：单条既有文案的错别字修正可按 L0；新增/修改提示词资产、语言选择逻辑、用户可见兜底文案、工具 schema 描述或新增语言，按 **L2** 处理（须写语言矩阵与关闭态断言）。

## 5. 与现有约束资产的关系

| 资产 | 定位 | 处理方式 |
|---|---|---|
| [CONSTITUTION.md](./CONSTITUTION.md) | 全栈总纲，优先级最高 | 新增；与旧规则冲突时以本文件为准 |
| [APPLICATION_LAYOUT.md](./APPLICATION_LAYOUT.md) | 应用层目录规范 | 应用用例域按门面、共享基座和能力子包组织 |
| [INFRASTRUCTURE_LAYOUT.md](./INFRASTRUCTURE_LAYOUT.md) | 基础设施层目录规范 | 适配器、持久化、共享技术设施的目录与依赖边界 |
| [FRONTEND_GUIDE.md](./FRONTEND_GUIDE.md) | 前端细则（Next 16 / shadcn / Tailwind / 接口契约快照） | 从 `ui/.cursor/rules.general.mdc` 迁入，作为 CONSTITUTION 前端章节的展开；原文件已删除 |
| `docs/spec.md`、`docs/tasks.md` | 上一轮"CoworkOS 对标优化 v2.0"的真实规格 | 保留为**范本** |
| `docs/0x-*.md` | 架构/开发/部署指南 | 事实参考，不作为行为约束 |
| `AGENTS.md`（根目录） | AI 工具自动加载入口 | 只做指针与摘要，不复制正文 |

## 6. 常用验证命令

```bash
# 后端（在 api/ 下）
python -m pytest -q                      # 全量
python -m pytest tests/app/<path> -q     # 单模块
REPLY_LANGUAGE_MODE=off python -m pytest -q  # 关闭态逐字一致回归
python -m app.domain.agents.prompts.registry.manifest  # 中文提示词是否已同步英文（--sync 刷新基线）

# 前端（在 ui/ 下）
pnpm test                                # vitest run
pnpm exec tsc --noEmit                   # 类型检查
pnpm lint                                # eslint
pnpm lint:i18n                           # i18n 中文残留扫描(白名单须写理由)
pnpm build

# 迁移检查（在 api/ 下）
alembic current                          # 必须与仓库唯一 head 一致
```

## 7. 新功能起步

```bash
# 在本地工作区新建功能规格目录（不入库），复制 templates/ 下 spec.md、tasks.md、checklist.md 后填写
# spec 为 draft 时不要开始写实现
```
