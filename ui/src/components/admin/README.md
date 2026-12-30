# 管理端组件（admin）

`/admin` 系统管理面板的视图组件集合，由 `system-management-panel.tsx` 按 `?tab=` 每次只渲染当前视图；切换时整块右侧页面重挂载并播放入场过渡。
导航由左侧面板的管理台树形结构承担（`admin-nav-tree.tsx`）：一级大类（用户管理 / 技能管理 / Bot 管理 /
能力接入 / 内容管理 / 资产与配额 / 平台设置），二级为大类内成员视图；成员视图取值即地址栏 `?tab=` 取值，
旧取值与别名保持可用。

## 目录内容

| 文件 | 职责 |
|---|---|
| `system-management-panel.tsx` | 面板内容容器：按 `?tab=` 仅渲染当前视图（旧视图卸载、新视图重挂载）、共享 MCP/A2A 数据；PageHeader 保持稳定，内容区随视图重挂载并附加与前台路由一致的 `motion-route` 入场类（避免首帧后启动动画造成闪动） |
| `admin-nav-tree.tsx` | 管理台左侧树形导航：大类展开/收起、成员视图切换、当前视图高亮、超长标签悬停滚动；复用 `visibleAdminGroups` 做页面码与资料库开关过滤 |
| `admin-navigation.ts` | 导航模型：大类与成员视图定义、`?tab=` 解析与旧别名、页面权限码过滤（只依赖 `can(page.admin.*)` 与功能开关，仅无平台码的组织管理员回退用户大类）、越权视图回退 |
| `admin-navigation.test.ts` | 导航模型断言：别名映射、非法值回退、页面码过滤、资料库关闭隐藏配额、成员归属完整 |
| `user-center.tsx` | 用户与组织域外壳：平台模式按 `page.admin.*` 提供四个分区（用户 / 角色 / 权限 / 组织；组织分区平台管理员凭页面码进入且由 `admin.organizations.read` 门控内容）并按计划开关追加计划分区（计划对超管或持 `billing.plan.manage` 的平台管理员可见）；组织 owner/admin 模式只保留四分区、顶部提供组织切换，所有数据限定当前组织（由 `/organization` 路由承载，`organization-entry` 装配） |
| `user-center.test.tsx` | 外壳断言：默认四分区、计划开关追加计划、页面码裁剪分区、持 `billing.plan.manage` 展示计划分区、组织管理员使用组织用户视图 |
| `user-center-nav.ts` | 用户域分区模型：取值与 `view` 解析、组织模式过滤与不可见分区回退、旧取值别名、平台分区 → 页面码映射 |
| `user-center-nav.test.ts` | 分区模型断言：非法值回退、组织模式隐藏计划、越权分区收敛 |
| `org-user-management.tsx` | 组织作用域用户管理：成员列表、搜索、添加普通用户（添加弹窗复用 `searchMode="exact"` 完整用户名或手机号精确搜索的用户选择器，选中用户后才可保存）、编辑组织角色、移除成员；与平台用户管理保持同一表格视觉，平台身份恒为普通用户 |
| `user-picker.tsx` | 用户选择器：平台模式复用 `adminApi.listUsers`（可按平台角色过滤，属主候选传 `role="user"` 仅列普通用户），服务端分页 + 300ms 防抖搜索，滚动到底自动加载下一页；组织模式复用 `adminApi.searchOrganizationCandidates`，`searchMode="fuzzy"`（默认，平台管理员/超管）按关键词模糊搜索，`searchMode="exact"`（普通用户身份的组织 owner/admin）聚焦与输入不请求、不展开下拉框，输入完整用户名或手机号点击「搜索」或按 Enter 后按 `exact` 精确查询并展示结果；选择后只回填用户 ID |
| `user-picker.test.tsx` | 用户选择器断言：组织模糊模式关键词搜索、组织精确模式延迟搜索与完整用户名/手机号参数、搜索结果选择、空输入禁用搜索、平台模式自动加载行为不变 |
| `user-organization-panel.tsx` | 组织分区：超管全量管理（分页列表、创建、编辑、归档、删除、导入导出与成员管理；列表与导出优先展示组织订阅计划名称 `plan_name` 并本地化内置名称，新建/编辑弹窗的计划选项仅包含启用中的组织套餐与兼容存量套餐、不出现个人套餐，成员弹窗可转移属主，添加成员时平台管理员/超管可模糊搜索，普通用户身份的组织 owner/admin 仅可按完整用户名或手机号精确搜索并选中用户后才可点击添加）；平台管理员需 `admin.organizations.read` 只读查看（列表/详情/成员，写入口隐藏；无读码不请求并提示无权限）；组织 owner/admin 只管理当前组织（详情 + 成员弹窗 + 角色编辑）；新建组织属主候选仅普通用户 |
| `user-role-panel.tsx` | 角色分区：列表/新建/请求逻辑与权限门控；平台模式读取需 `admin.roles.read`、平台角色权限目录需 `admin.permissions.read`、平台视图的组织角色权限目录需 `admin.permissions.org.read`（走 `/admin/permissions/organization`）、写操作需 `admin.roles.write`；组织模式读取需 `org.read`、写操作需 `org.role.manage`；内置角色名称只读、权限可配置；权限矩阵按角色作用域过滤（平台角色仅 `admin.*` / `page.admin.*` / `asset.*` / `billing.plan.manage`，组织角色仅 `org.*` / `page.organization.*` / `asset.*`，其中组织端 `asset.*` 由后端按平台内置 `user` 角色已勾选码过滤），新建角色弹窗同步过滤；缺少读取码或权限目录码显示无权限提示 |
| `role-editor-panel.tsx` | 角色选中详情编辑面板：名称/描述、只读提示、权限矩阵与保存，及只读态与提示文案的判定纯函数 |
| `role-editor-panel.test.tsx` | 角色编辑面板只读态判定与渲染断言 |
| `user-permission-panel.tsx` | 权限分区：平台读取需 `admin.permissions.read`、组织读取需 `org.read`；目录只读（作用面分区内再按分类分组，页面访问与管理操作分开；可按分类/作用面/关键词筛选，支持导出）+「分配权限」弹窗（平台角色需 `admin.roles.write` 且需 `admin.roles.read` 加载角色，组织角色需 `org.role.manage`；弹窗权限矩阵按平台 / 组织角色作用域过滤）；缺少读取码显示无权限提示 |
| `user-plan-panel.tsx` | 计划分区：按个人/组织类别筛选（分段筛选控件）与新建计划；横向四列计划卡片展示当前套餐名称、描述（内置默认描述本地化）、是否默认标记、计划类别徽标与逐条图标权益列表（存储容量转可读单位、模型档位本地化），内置计划按名称显示专属图标，默认套餐带主题边框强调；点击卡片或编辑打开弹窗，统一修改名称（Free/Pro/Max/Ultra 预设下拉 + 自定义）、描述、档位排序、计划类别与权益（支持自由添加内置/自定义权益条目与删除已有条目，存储容量数字+单位、模型档位下拉），弹窗关闭重开或切换计划时按目标计划重新初始化表单；删除前弹窗确认（默认计划与存在订阅记录的计划不可删）；另提供额度发放/调整、积分换算配置与用户/组织订阅分配（用户按用户名或手机号模糊搜索，结果与加载态由输入关键词绑定最近一次搜索结果派生，清空关键词即隐藏旧结果且不发起请求；组织按 ID；按主体类型过滤可选计划）；入口对超管或持 `billing.plan.manage` 的平台管理员开放 |
| `plan-entitlement-fields.tsx` | 计划权益字段渲染：`storage.bytes` 接入 `StorageSizeInput`、`models.tier` 下拉、其余沿用文本输入；未知权益键回退显示原 key |
| `credit-pricing-dialog.tsx` | 积分换算配置弹窗：默认换算率、模型倍率、功能倍率与缓存权重全量保存 |
| `user-detail-dialog.tsx` | 用户详情：平台身份、组织内角色、有效权限与有效权益只读预览，可切换组织作用域；有效权益套餐优先显示计划名称 `plan_name`（内置计划本地化），缺失回退 `plan_key`；`entitlements.exempt` 为真（或旧响应按 `platform_role` 兜底）时展示套餐豁免徽标 |
| `user-detail-dialog.test.tsx` | 用户详情：有效权益套餐豁免徽标与旧响应缺字段按平台身份兜底断言 |
| `batch-action-bar.tsx` | 批量操作条：展示选中数量、承载批量动作与清空选择 |
| `csv-import-dialog.tsx` | 通用 CSV 导入弹窗：模板下载、逐行校验预览、顺序执行与成功/失败汇总 |
| `permission-category.ts` | 权限分类 → 文案键的显式映射，避免模板字符串拼动态键 |
| `permission-label.ts` | 内置权限码 → 名称/说明文案键的显式映射（覆盖全部内置码含页面访问/审计/配额码与前台 asset 任务/自动化/资料库码）；未登记权限码回退后端英文种子 |
| `role-label.ts` | 角色名称/描述的多语言展示：组织系统模板恒本地化，平台角色仅在仍为默认英文名时本地化，管理员改名后原样展示 |
| `role-permission-scope.ts` | 角色作用域权限过滤：`isRolePermissionCode` / `filterRolePermissionCodes` / `filterRolePermissionCatalog`，平台角色仅保留 `admin.*` / `page.admin.*` / `asset.*` / `billing.plan.manage`，组织角色仅保留 `org.*` / `page.organization.*` / `asset.*` |
| `general-config.tsx` | 通用配置容器：持有状态、初始化与保存请求；平台品牌、侧边栏、登录方式、注册方式、邮箱 SMTP 与 Agent 配置；品牌/导航/登录/SMTP 仍超管专属，Agent 配置按 `admin.settings.read` 加载、`admin.settings.write` 编辑（无读码提示无权限，无写码只读禁用并隐藏保存）；开关文案不绑定控件，图片上传使用本地化按钮 |
| `general-config-tab-panels.tsx` | 通用配置各标签页表单面板与开关/输入辅助组件，仅接收配置值并转发交互回调 |
| `general-config.test.tsx` | 登录配置分区、第三方平台内嵌与“点击文案不切换开关”的行为断言 |
| `admin-export-refresh-actions.tsx` | 用户/权限/组织列表共用导出当前页与刷新按钮（可按需关闭当前页提示，保留权限面板既有可访问性输出） |
| `general-config-tab-panels.test.tsx` | 配置标签页面板渲染与回调转发断言 |
| `third-party-login.tsx` | 第三方登录平台配置（内嵌于登录配置「其他登录方式」）：CRUD、启停、排序、密钥只写不读、连通性测试 |
| `user-management.tsx` | 平台用户管理容器：状态、请求、权限门控与弹窗编排（行渲染、工具栏、待注销区块、编辑/权限/删除/会话详情弹窗与 CSV 解析均已拆出）；查看与筛选需 `admin.users.read`，创建/编辑/启停/重置密码/删除需 `admin.users.write`；无读码显示无权限且不请求列表；角色展示名取平台角色表（需 `admin.roles.read`，无读码时不请求角色列表并回退内置角色名）；操作按钮按动作码显隐（平台管理员持写码也可编辑/删除普通用户），超管账户受保护；待注销账户区块为超管专属；平台管理员隐藏超管行的「查看会话」入口；列表采用原生 `<table>`（`table-auto` + `min-w-[1120px]` 横向滚动）共享列宽，独立「套餐信息」列 `whitespace-nowrap` 不截断不换行，超管/平台管理员无套餐时展示豁免徽标，优先展示 `plan_name`（内置计划本地化）、缺失回退 `plan_key`；编辑弹窗新增套餐信息区与「取消套餐」（需 `billing.plan.manage` 且订阅计划开关开启）：二次确认提示风险与影响范围，确认后调用取消接口、刷新列表并关闭弹窗；删除入口打开 `DeleteUserDialog` |
| `delete-user-dialog.tsx` | 删除用户确认流程：资产影响面预检、处置方案与放行勾选、删除提交与结果汇总 |
| `user-table-row.tsx` | 用户表格行：角色徽标/下拉、套餐与状态单元格、启停/权限/详情/会话/编辑/删除入口及门控 |
| `user-list-toolbar.tsx` | 用户列表工具栏：搜索、角色与 MCP/A2A 筛选、创建/导入入口、导出刷新与总数提示 |
| `user-pending-deletion-section.tsx` | 超管待注销账户区块：列表、刷新、加载/错误/空态与撤销入口 |
| `user-permission-dialog.tsx` | 分配权限弹窗：角色选择、权限树勾选、全选/取消与个人密钥编辑 |
| `user-profile-dialog.tsx` | 用户编辑弹窗：资料预填、角色/套餐/密码分区、部分更新字段计算与提交 |
| `user-session-detail-content.tsx` | 管理端只读会话详情：时间线/复盘切换、文件列表与预览/VNC 切换 |
| `user-plan-label.ts` | 用户套餐展示名解析纯函数（内置计划本地化、缺失回退 `plan_key`） |
| `user-csv-import.ts` | 用户 CSV 导入行解析纯函数（字段读取、角色规范化与去重集合） |
| `user-csv-import.test.ts` | CSV 行解析校验顺序、本地化表头与角色规范化断言 |
| `user-management.test.tsx` | 读取码门控、平台管理员写操作入口、会话查看入口、超管保护、独立套餐信息列渲染与不换行样式、编辑弹窗取消套餐确认/权限与开关门控、角色表读取码门控与角色名替换断言 |
| `delete-user-dialog.test.tsx` | 资产影响面展示、归档隐藏放行位与载荷、取消不发请求、失败提示断言 |
| `permission-gate.tsx` | 按权限码显隐子节点的通用闸门（`code` / `orgId` / `fallback`）；只做前端可见性，服务端同码校验仍是安全边界 |
| `service-management.tsx` | 服务管理容器：左侧标签按权限过滤并切换 MCP（`admin.mcp.read`）/ A2A（`admin.a2a.read`）/ 服务使用情况（`admin.server.overview.read`），无任何可见标签提示无权限；仅渲染当前标签并随切换重挂载；共享 MCP/A2A 列表按对应读码加载 |
| `service-management.test.tsx` | 标签整页切换断言：切换 MCP / A2A / 服务使用情况时旧视图卸载、仅渲染当前子视图 |
| `mcp-management.tsx` | MCP 服务管理：列表、创建/编辑、启停、工具探测与白名单推荐；查看按 `admin.mcp.read`、编辑按 `admin.mcp.write`（无写码只读隐藏新增/编辑/删除/类别入口）；创建/编辑/删除已按写码委派，不再超管专属；表单校验与参数构造委派给 `mcp-form-model.ts` |
| `mcp-form-model.ts` | MCP 表单纯逻辑：初值生成、基础与稳定性字段按序校验、白名单过滤与创建/更新参数构造 |
| `mcp-form-model.test.ts` | MCP 表单校验顺序、稳定性边界与参数构造断言 |
| `mcp-health-panel.tsx` | MCP 服务健康与延迟视图：成功率、窗口 p95、最大耗时与最近失败原因（本副本进程内采集，跨副本以 Prometheus 为准） |
| `a2a-management.tsx` | A2A 服务管理：列表、创建/编辑、启停与卡片元数据；查看按 `admin.a2a.read`、编辑按 `admin.a2a.write`（无写码只读隐藏写入口）；表单校验与鉴权载荷构造委派给 `a2a-form-model.ts` |
| `a2a-form-model.ts` | A2A 表单纯逻辑：基础字段与鉴权载荷校验、静态请求头解析、创建/更新参数构造 |
| `a2a-form-model.test.ts` | A2A 表单校验顺序、鉴权载荷与参数构造断言 |
| `user-service-usage.tsx` | 用户服务使用情况：分页列表、健康状态；查看按 `admin.server.overview.read`（无读码不请求），启停按服务类型分别校验 `admin.mcp.write` / `admin.a2a.write`；所有权转移仅超管；MCP/A2A 切换播放内容入场过渡 |
| `user-service-usage.test.tsx` | 服务使用情况动效断言：MCP/A2A 切换入场过渡开/关、列表 `motion-fade-up` / `motion-list-item` 渲染 |
| `skill-review-queue.tsx` | 内容审核技能队列：查看按 `admin.content.review.read`、通过/驳回按 `admin.content.review.write`；无读码不请求并提示，无写码只读隐藏审核操作；状态切换播放内容入场过渡 |
| `skill-review-queue.test.tsx` | 审核队列动效断言：状态切换入场过渡开/关、列表动效类渲染 |
| `replay-view-panel.tsx` | 会话步骤回放面板：步骤状态、工具成败与回放时间线 |
| `transfer-ownership-dialog.tsx` | 资产所有权转移弹窗（Bot / MCP / A2A / 用户服务共用） |
| `model-provider.tsx` | 模型供应商入口：直接渲染数据库模型目录（分类/官方/个人/用量） |
| `model-catalog-admin.tsx` | 模型目录（左侧栏四视图：问题分类模型 / 问答官方模型 / 问答个人模型 / 用量统计）；读取需 `admin.model.read`、写入需 `admin.model.write`（无读码提示无权限且不请求，无写码隐藏增删改/启停/巡检/默认入口）；分类模型固定 fast 角色；参数组可设置模型「积分消耗倍率」（默认 1，允许 0；存入模型 `params.credit_multiplier`，0 判定为免费模型、非 0 为收费模型）与「缓存 token 权重」（0~1，留空不写入，沿用全局积分换算配置；存入 `params.cached_token_weight`） |
| `model-catalog-editor-sheet.tsx` | 模型目录右侧编辑抽屉：标题描述、接入/能力/参数/配额四组表单、连接测试与保存按钮及结果提示（状态与请求仍在 `ModelCatalogAdmin`） |
| `model-usage.tsx` | 用量报表：日期范围 + 分组维度（模型/用户/天）+ 柱状图 + 表格 + 前端本地 CSV 导出 |
| `content-governance.tsx` / `content-review.tsx` | 内容治理与审核；内容治理查看按 `admin.content.governance.read`、归档按 `admin.content.governance.write`（无读码不请求，无写码只读隐藏归档）；内容审核由 `SkillReviewQueue` 按 `admin.content.review.*` 门控；内容治理顶部分段控件切换记忆 / 技能时，分区内容复用统一入场过渡（动效关闭时瞬时切换） |
| `content-governance.test.tsx` | 无读码不请求断言与分区切换双状态断言：无 `admin.content.governance.read` 提示无权限且不请求，动效开启播放一次、关闭零调用 |
| `skill-management.tsx` | 系统技能管理：持有状态、请求、权限判断与分页；查看 / 版本 / 导入报告按 `admin.skill.read`，编辑 / 发布 / 启停 / 回滚按 `admin.skill.write`；无读码不请求并提示，无写码只读隐藏写入口 |
| `skill-management-dialogs.tsx` | 技能编辑/详情/版本/举报四个弹窗组件与共享类型（仅接收数据与回调） |
| `skill-management-dialogs.test.tsx` | 技能弹窗展示、回调转发与交互断言 |
| `tool-pack-management.tsx` | 工具包管理：按 `admin.tools.read` 加载；无读码提示无权限且不请求；只读展示工具包清单与加载状态 |
| `bot-management.tsx` | Bot 管理：持有列表/详情状态、权限判断与请求；查看按 `admin.bot.read`（无读码不请求并提示），创建 / 发布版本 / 启停 / ACL 授权按 `admin.bot.write`（无写码只读隐藏写入口）；页面标题区块统一为 `text-base font-medium` 标题 + `text-xs text-muted-foreground` 描述；ACL `manage` 不包含 `use`，管理员对他人 Bot 仅可停用/归档（由后端 `can_manage` / `can_admin_operate` 约束） |
| `bot-detail-panel.tsx` | Bot 选中详情面板：详情概览、版本管理与 ACL 授权区（仅接收数据与回调）；导出列表共用的状态徽标与错误态 |
| `bot-management.test.tsx` | 读取码门控、只读隐藏写入口与不请求 ACL、选中后版本→详情→ACL 加载顺序、`can_manage=false` 约束、草稿保存与版本刷新断言 |
| `desktop-release-manager.tsx` | 桌面端版本管理：读取需 `admin.releases.read`、发布/删除需 `admin.releases.write`；无读码提示无权限且不请求，无写码只读隐藏上传与删除入口 |
| `asset-overview.tsx` / `orphan-assets.tsx` | 资产总览（`admin.asset.overview.read`）与孤儿资产（查看 `admin.asset.orphans.read`、归档 `admin.asset.orphans.write`）；无读码不请求并提示，孤儿资产无写码隐藏归档入口并提示只读；接口已按码委派、不再超管专属 |
| `drive-quota-admin.tsx` | 资料库配额：查看需 `admin.drive.read`、编辑/重算需 `admin.drive.write`；全局默认配额与单用户配额统一使用 `StorageSizeInput`（数字 + 单位，提交字节整数）；无查看码显示无权限提示且不请求，无写码只读展示并隐藏写入口 |
| `drive-quota-admin.test.tsx` | 权限门控断言：仅有页面码时不请求配额数据、只读模式隐藏写入口、读写码齐备时提交单用户配额/默认配额与重算 |
| `desktop-release-manager.test.tsx` | 桌面版本管理权限门控断言：无读码不请求并提示、只读隐藏上传/删除入口 |
| `admin-section-layout.tsx` | 管理端子页面统一布局；桌面端左侧竖排标签（文字左对齐，超长标签以省略号收尾并悬停显示全称），移动端标签置顶横排、按钮宽度随文字、内容溢出时两侧出现左右滚动按钮；标签切换时右侧内容区（标题 + 内容）随 `key` 重挂载并播放与树切换一致的入场过渡（动效关闭时瞬时切换） |
| `admin-nav-tree.test.tsx` | 树形导航断言：大类顺序渲染、页面码与资料库开关过滤、单成员大类直接切换、多成员大类仅展开 |
| `admin-section-layout.test.tsx` | 布局断言：动效开启时切换标签播放一次入场过渡，关闭时零动画 |
| `csv-import-dialog.test.tsx` | 导入弹窗断言：合法行校验后逐行执行，空数据给出提示并禁用导入 |
| `model-provider.test.tsx` | 模型供应商断言：读取码门控、统计条/健康状态展示、官方与个人模型视图、编辑回填与 Gemini 协议预设 |
| `permission-gate.test.tsx` | 权限闸门断言：有权限渲染子节点，无权限渲染替代内容或空 |
| `system-management-panel.test.tsx` | 面板容器断言：动效开/关下 `?tab=` 切换与内容区入场过渡 |
| `user-organization-panel.test.tsx` | 组织分区断言：缺少 `admin.organizations.read` 不请求列表并提示无权限、平台管理员只读、超管完整入口、新建组织属主仅普通用户、成员所有权转移、超管成员弹窗模糊搜索、普通用户身份的组织所有者仅可按完整用户名或手机号精确搜索并选中后添加成员 |
| `user-permission-panel.test.tsx` | 权限分区断言：读取码门控、按作用面与分类展示、平台/组织角色分配保存与作用域权限过滤 |
| `user-plan-panel.test.tsx` | 计划分区断言：卡片展示名称/描述/默认标记/类别/权益摘要、点击打开编辑弹窗并提交名称/描述/档位排序/类别/权益（含存储容量单位换算）、编辑弹窗添加与删除权益条目、关闭重开后按计划重置表单与新建空表单、分配订阅空关键词不请求且清空后隐藏旧结果、类别筛选、credits 权益字段展示、新建计划权益提交、删除确认与接口调用 |
| `user-role-panel.test.tsx` | 角色分区断言：读取码门控、组织角色权限目录 `admin.permissions.org.read` 门控、权限码全量提交、平台/组织角色权限矩阵作用域过滤、组织内置角色权限可配置且名称只读 |

## 动效与交互

- 列表分页统一使用 `@/components/ui/data-pagination` 的 `DataPagination`（总条数、每页条数切换、上一页/下一页与页码跳转），覆盖技能管理、技能审核、资产总览、用户管理、组织管理、服务使用情况、MCP/A2A 管理、内容治理、资料库配额、桌面端发布历史、模型目录（官方/个人）与用量报表；切换每页条数或筛选条件时回到第 1 页，数据均来自后台分页接口。分页固定在内容区底部：页面根容器占满内容区高度（`h-full` 或 `flex-1`）且为 `flex min-h-0 flex-col`，只有列表区域内部滚动（`min-h-0 flex-1 overflow-y-auto`），`DataPagination` 作为尾部 `shrink-0` 兄弟节点不随列表滚动。
- 切换动效统一走 `playContentEnter`（与前台路由 `template.tsx` 的 `motion-route` 同一组入场关键帧与时长 token）：`?tab=` 主视图切换、`AdminSectionLayout` 内部标签切换、内容治理记忆/技能分区、内容审核状态、服务使用情况 MCP/A2A、角色选中详情与 Bot 选中详情均在切换时播放入场过渡；动效关闭时瞬时切换。
- 整页切换对齐前台路由：左侧外层视图切换时仅渲染当前视图，`PageHeader` 保持稳定，内容区随 `view` 重挂载并直接使用 `.motion-route` CSS 入场（与前台 `template.tsx` 一致，不在 `useEffect` 中补启动动画，避免首帧先显示再归零的闪动）；内层 `AdminSectionLayout` 标签切换时标题与内容随 `value` 重挂载；`ServiceManagement` 与 `GeneralConfig` 不再用 `hidden` 保活旧标签内容。
- 列表动效统一走 `useMotion()` 开关：开启时容器/空态追加 `motion-fade-up`，列表项追加 `motion-list-item` 并按 `--motion-index`（封顶 7）设置逐项延迟；关闭时零动画，与全局 `[data-motion="off"]` 兜底一致。
- 覆盖的列表组件包括用户管理（用户表、待注销、会话/文件/删除处置列表）、组织用户、角色/权限/组织/计划面板、技能管理与审核、内容治理、模型目录与用量、MCP/A2A/服务使用/健康、工具包、资产总览、孤儿资产、第三方登录、桌面版本、用户选择器与详情弹窗、会话回放、CSV 导入、资料库配额及品牌/侧边栏配置列表。

## 依赖边界

- 数据全部经 `@/lib/api`（`adminApi` / `configApi` / `modelApi` / `systemSettingsApi`），不直接拼请求。
- 模型目录相关数据与操作走 `modelApi`（`/app-config/models*`），密钥只写不读。
- 用户可见文案全部来自 `@/i18n`，禁止硬编码中文或英文。
- 表单下拉统一使用 `@/components/ui/select`（圆角弹层、选中项圆角高亮），不再使用原生 `<select>`。
- 仅管理员/超管可见的视图由容器与接口双层校验：页面准入只依赖 `can(page.admin.*)` 与功能开关；页面内容按模块读码加载、按钮按模块写码显隐，无读码显示无权限提示且不请求；前端隐藏不作为权限边界。`SUPER_ADMIN_ONLY_ROUTES` 对应的超管专属入口（如服务所有权转移）保留身份判断，避免展示必然 403 的操作；MCP / A2A 服务配置与资产总览 / 孤儿资产已按模块码委派。
- 刷新按钮统一走 `@/hooks/use-refresh` + `@/components/ui/refreshable-content`：动效开启时内容区展示毛玻璃遮罩与居中加载圈，动效关闭时直接刷新且不渲染任何刷新视觉反馈。

## 验证方式

```bash
# 在 ui/ 下
pnpm exec tsc --noEmit
pnpm lint:i18n
pnpm test
```
