# 任务清单（Tasks）：<功能名>

> 配套：[spec.md](./spec.md)
> 规则：每单元一提交；提交信息全英文并符合 `<type>(<scope>): <English summary>`（见 [CONSTITUTION C6](../CONSTITUTION.md)）；关闭态必须有"与现状一致"的断言测试；提交前跑单元测试 + 全量回归 + `tsc --noEmit`。
> 勾选即代表**已执行并验证**，不是"计划要做"。

## T0 基线确认

- [ ] HEAD / 分支：`xxxxxxx`，工作区干净
- [ ] 迁移 head：`xxxxx`（`alembic current` 一致）
- [ ] 后端基线：`xxx passed / x skipped`
- [ ] 前端基线：`xx 文件 / xxx passed`，`tsc --noEmit` 无错误

## T1 <单元名>

### T1.1 契约 / 开关
- [ ] <文件>：<改动>
- [ ] 开关默认值与回退值确认

### T1.2 后端实现
- [ ] <文件:函数>：<改动>
- [ ] 异常 / 降级路径处理

### T1.3 后端测试
- [ ] `test_xxx.py`：<用例清单>

### T1.4 前端实现
- [ ] <文件>：<改动>
- [ ] 开关关闭时渲染与现状一致

### T1.5 前端测试
- [ ] `xxx.test.tsx`：<用例清单>

### T1.6 真实验证 + 提交
- [ ] 真实路径：<命令 / 页面> → 观察结果：
- [ ] 回归：后端 `xxx passed` / 前端 `xxx passed`
- [ ] 提交：`feat(ui): add session search` = `xxxxxxx`

## T9 收尾

- [ ] 全量回归（后端 + 前端 + `tsc --noEmit`），数字记录在案
- [ ] `spec.md` 偏差记录已回写
- [ ] 部署 / 打包验证（如涉及）
- [ ] 未收口项以 `- [ ] 遗留：...` 形式保留，写明原因与后续计划
- [ ] 提交哈希、版本号、镜像/安装包信息汇总
