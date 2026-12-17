# AGENTS.md

本仓库采用 **Spec Coding（规格驱动开发）**。任何 AI 助手在开始改动前，必须先读：

1. **[.specs/CONSTITUTION.md](.specs/CONSTITUTION.md)** —— 全栈开发硬约束，优先级最高
2. **[.specs/README.md](.specs/README.md)** —— 工作流与变更分级（L0–L3）

## 最低行为要求

- L2 及以上改动（新功能 / 跨前后端 / 改接口或 SSE 事件 / 架构调整）：先有 `.specs/features/YYYYMM-<slug>/spec.md` 与 `tasks.md`，再动代码。
- L0/L1（单点修复、局部行为、样式、类型、测试修正）：不写 spec，但要说清根因并跑相关测试。
- 契约只增不改：统一响应体 `{code,msg,data}`；SSE 新字段必须可选有默认；前端必须降级。
- 新功能默认关闭（`api/app/core/features.py`），关闭态必须有"与现状一致"的断言测试。
- 禁止：伪造测试结果、跳过既有测试、改规格外文件、`git push`/破坏性 git 操作、改 `.env` 密钥。
- **禁止修改 `api/skills/` 目录下任何文件**（含新增、删除、重命名、格式化与批量补写许可头）：该目录为第三方/内置技能包只读源，运行时事实源为数据库（详见 CONSTITUTION §2）。
- 任何代码新增、更新、修改、删除或重构后，必须同步更新受影响目录的 `README.md`；新增目录必须先建 README（详见 CONSTITUTION C11）。
- 任何代码改动完成后，必须检查并清除因本次改动而失效的残留：未引用的方法/类/参数/导入/配置项/类型定义、被注释掉的旧实现与临时调试代码；确需保留须在 `spec.md` 偏差记录写明理由（详见 CONSTITUTION C12）。
- 源码与脚本文件（`.py` / `.ts` / `.tsx` / `.js` / `.mjs` / `.cjs` / `.sh` / `.ps1` / `.css` / `.html`）必须携带 Apache 2.0 许可文件头，样板见 [LICENSE](LICENSE) 附录；新增文件自带，不得破坏 shebang / 编码行 / 指令注释位（`api/skills/` 只读排除，不得补头或修改；详见 CONSTITUTION C13）。
- 收尾必须回写 `spec.md` 的偏差记录，未收口项在 `tasks.md` 标 `- [ ] 遗留：...`。

## 代码与注释规范

- Python 注释与 docstring 统一使用 **Google Style**：
  - 模块头说明文件用途，不写作者、时间等元信息。
  - 公共函数/类写摘要，并按需补 `Args` / `Returns` / `Raises` 等段落。
  - 标题行与 `Args` / `Returns` 描述行末尾不加句号。
- 注释描述"做什么/为什么"，不复述代码；改代码时同步更新对应注释。
- 所有实现必须落在当前架构内：后端 `interfaces → application → domain ← infrastructure`，依赖只能向内，`domain` 不得反向依赖外层。
- 跨层调用必须走既有端口（Protocol）、UoW、Service 与 `bootstrap/wiring` 依赖注入；禁止绕过既有服务直接访问数据库/外部客户端。
- 禁止在架构外新增平行目录、旁路实现或第二套同类逻辑；新增代码放入既有对应模块。
- 确需调整架构（新增层、改变依赖方向、替换核心机制）时，按 L3 先出规格并评审，不得直接编写。
- 前端与桌面端同样遵循各自既有目录结构与约束，不得另起体系。

## 验证命令

```bash
# 后端（api/）
python -m pytest -q

# 前端（ui/）
pnpm test && pnpm exec tsc --noEmit
```

## 注意

- `docs/` 被 `.gitignore` 屏蔽，只作参考文档；新规格一律写到 `.specs/`。
- `.specs/features/*` 为本地工作产物，**不入库**（`.gitignore` 已屏蔽，仅保留 `.gitkeep`）：spec、tasks 与偏差记录只在本地维护，不要误以为文件丢失或尝试提交。入版本库的仅为长期规约，见下一条。
- 长期规约入库：`.specs/CONSTITUTION.md`、`.specs/README.md`、`.specs/FRONTEND_GUIDE.md`、`.specs/APPLICATION_LAYOUT.md`、`.specs/INFRASTRUCTURE_LAYOUT.md`、`.specs/ASSESSMENT.md` 与 `.specs/templates/`。
- 前端细则见 `.specs/FRONTEND_GUIDE.md`（CONSTITUTION 为其上位约束）。
