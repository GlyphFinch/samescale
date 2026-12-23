# SameScale Studio · 从原始事件到可以检查的判断

研究范围为官方文档、产品公开画面和本地只读浅克隆。未登录商业工作区，未运行参考应用，也没有将它们的画面、源码或客户记录放入产品。以下是对交互路径和代码机制的判断，不代表对三种产品的实测排名。

## 三种阅读路径

|界面观察|在 SameScale 采用的选择|边界|
|---|---|---|
|[Linear 的界面重构](https://linear.app/now/how-we-redesigned-the-linear-ui)把侧栏和标题作为连续的定位区域，降低导航噪声。[Peek](https://linear.app/changelog/2019-09-23-improved-peek)让人短暂查看详情，[显示选项](https://linear.app/docs/display-options)把列表偏好与任务内容分开。|固定工作区、面包屑和正文基线。通过键盘在事件间移动，右侧详情跟随。按 Ctrl 或 ⌘ 加 K 查找案例和操作。|失败和验收需要同时看上下文，关键详情持续可见。临时预览不写入网址或最近访问。|
|[Langfuse 的轨迹视图](https://langfuse.com/changelog/2025-03-19-new-trace-view)让树、时间轴、搜索和单个观察的详情围绕同一选择切换。|活动条、原始序号、列表、证据跳转共用一个选择。独立的模型返回和实际操作分别显示。|不能从文件顺序估算持续时间。活动条表示可见记录跨度。已重新排序的 Hook 只有调用配对。|
|[Braintrust 的日志列表](https://www.braintrust.dev/docs/observe/view-logs)和[轨迹详情](https://docs.braintrust.dev/observe/examine-traces)分别处理定位记录和检查局部证据。键盘选行、右侧检查与评分关联起来。|事件详情就近解释失败与恢复，运行诊断集中列示声明、修改后验证和重复操作，引用可反向打开事件。|只有一份记录时，分母、命题和证据类型比平均分更有用。历史报告显示原始自报和记载的检查结果。|

## 源码摘记与取舍

以下链接固定本次调查的 Git 版本。研究版本和 npm 安装版本分别记录，后者以 [package-lock](../../studio/package-lock.json) 为准。

|项目与代码位置|实现机制|在 Studio 中的决定|
|---|---|---|
|nuxt/ui · [DashboardGroup.vue](https://github.com/nuxt/ui/blob/657f8f26497416f3fdaa5819e0bfb93ef3d93c76/src/runtime/components/DashboardGroup.vue#L47-L52) / [DashboardPanel.vue](https://github.com/nuxt/ui/blob/657f8f26497416f3fdaa5819e0bfb93ef3d93c76/src/runtime/components/DashboardPanel.vue#L33-L80) / [CommandPalette.vue](https://github.com/nuxt/ui/blob/657f8f26497416f3fdaa5819e0bfb93ef3d93c76/src/runtime/components/CommandPalette.vue#L270-L317)|Group 共享折叠状态，Panel 使用稳定 ID、宽度和插槽，搜索可单独虚拟化。|工作区拥有导航，阅读器只拥有当前选择。短命令列表使用简单过滤，虚拟化留给长事件流。|
|nuxt-ui-templates/dashboard-vue · [default.vue](https://github.com/nuxt-ui-templates/dashboard-vue/blob/623448045f9ca013822c96147c4c80dabe7ffbc9/src/layouts/default.vue) / [useDashboard.ts](https://github.com/nuxt-ui-templates/dashboard-vue/blob/623448045f9ca013822c96147c4c80dabe7ffbc9/src/composables/useDashboard.ts#L12-L100)|视口高外壳、路由内容区、移动抽屉与快捷键分别控制。|保留稳定的阅读面和键盘入口，取消通用仪表盘、账户和与任务无关的导航层级。|
|unovue/shadcn-vue · [DialogContent.vue](https://github.com/unovue/shadcn-vue/blob/834601f3d2dc8ac892d6a6966e00f1711051c706/apps/v4/registry/new-york-v4/ui/dialog/DialogContent.vue#L19-L43)|组合覆盖层、关闭控件和插槽，转交受控属性和事件。|统一 Modal 对外只提供标题、正文、关闭信号和抽屉形态。|
|unovue/reka-ui · [DialogContentImpl.vue](https://github.com/unovue/reka-ui/blob/6348af090853282bd4303572b8aee15a358404ce/packages/core/src/Dialog/DialogContentImpl.vue#L66-L98) / [DialogContentModal.vue](https://github.com/unovue/reka-ui/blob/6348af090853282bd4303572b8aee15a358404ce/packages/core/src/Dialog/DialogContentModal.vue#L23-L60)|FocusScope、DismissableLayer 隔离焦点，关闭时恢复入口。|使用原生 showModal 处理背景和 Esc，组件卸载前 close，浏览器验证焦点归还。|
|evilmartians/agent-prism · [TraceViewer.tsx](https://github.com/evilmartians/agent-prism/blob/4fd371b5e4f25acd04278e94a0d4b21e543eb42c/packages/ui/src/components/TraceViewer/TraceViewer.tsx#L49-L100) / [TraceViewerDesktopLayout.tsx](https://github.com/evilmartians/agent-prism/blob/4fd371b5e4f25acd04278e94a0d4b21e543eb42c/packages/ui/src/components/TraceViewer/TraceViewerDesktopLayout.tsx#L45-L98) / [get-timeline-data.ts](https://github.com/evilmartians/agent-prism/blob/4fd371b5e4f25acd04278e94a0d4b21e543eb42c/packages/data/src/common/get-timeline-data.ts)|分离轨迹、选中跨度、过滤、展开集合。时间线把有时钟的时间和持续长度转换为百分比。|按事件位置归一化。优先选中异常，源记录没有可靠父子关系时只连接确证的配对。|
|logaretm/teley · [TraceWaterfall.vue](https://github.com/logaretm/teley/blob/e76067485f66d9ded99788234fde757ee3cabe70/web/app/components/TraceWaterfall.vue#L294-L369)|递归跨度、有限宽度、动态标签测量与内外摆放。|将标签放在固定左列，离散条带允许交错。短跨度可放大，重叠或聚合时由原始列表处理精确选择。|
|TanStack/table · [createFilteredRowModel.ts](https://github.com/TanStack/table/blob/32ff83bb6abdad2cc5d7b91ab3ea7bfefcaadbb6/packages/table-core/src/features/column-filtering/createFilteredRowModel.ts#L60-L91)|从原始行派生、缓存筛选结果。|单一有序事件流用 computed 派生筛选，行键使用源行号。保留原始次序，避免排序改变阅读语义。|
|TanStack/virtual · [index.ts](https://github.com/TanStack/virtual/blob/8fdfad5ea9277a2fde2627e2b165068e69a27f6f/packages/vue-virtual/src/index.ts#L29-L90) / [index.ts](https://github.com/TanStack/virtual/blob/8fdfad5ea9277a2fde2627e2b165068e69a27f6f/packages/virtual-core/src/index.ts#L116-L146)|Vue 层使用浅引用与订阅同步虚拟范围，核心根据可见区和 overscan 提供索引。|直接采用 Vue Virtual。固定 42 像素行高，预绘 6 行，跨筛选跳转先恢复目标再按索引滚动。|
|pbakaus/impeccable · [mode-operate.md](https://github.com/pbakaus/impeccable/blob/ffe5389fa7e3e17b82239604f6837ea1b15e47d6/.agents/skills/impeccable/reference/mode-operate.md) / [audit.md](https://github.com/pbakaus/impeccable/blob/ffe5389fa7e3e17b82239604f6837ea1b15e47d6/.agents/skills/impeccable/reference/audit.md) / [polish.md](https://github.com/pbakaus/impeccable/blob/ffe5389fa7e3e17b82239604f6837ea1b15e47d6/.agents/skills/impeccable/reference/polish.md)|操作型界面强调密度、辨识度与重复工作的人体工学，检查覆盖任务全程。|以打开案例、定位、复核、导入、锁定、重开为审查单位。同视口复拍，检查手机和深色。|
|google-labs-code/design.md · [spec.md](https://github.com/google-labs-code/design.md/blob/326ec860e51fce0241ce4d750df0fe880a374759/docs/spec.md) / [lint.ts](https://github.com/google-labs-code/design.md/blob/326ec860e51fce0241ce4d750df0fe880a374759/packages/cli/src/linter/lint.ts)|文档同时表达机器可读的设计值与人的决策依据。命令行工具分离解析、解析引用和规则检查。|采用 alpha 前置区的颜色、字级和间距，测试逐项核对浅色令牌。仅使用所需子集，未声称通过上游完整 lint。|
|vercel-labs/web-interface-guidelines · [command.md](https://github.com/vercel-labs/web-interface-guidelines/blob/434b7f91364665f2f733b310ec54809bf8f37937/command.md)|[Vercel 界面准则](https://vercel.com/design/guidelines)列出键盘、焦点、目标大小和 URL 状态等检查点。|图标按钮具有可访问名称。历史选择可刷新复现。私有记录只留在当前页面。密集图形提供另一条键盘选择路径。|

## 回到 P0 与 P1

对照[蓝图](../PROJECT_BLUEPRINT.md)、[研究](RESEARCH.md)、[历史审计](AUDIT.md)、[架构提案](ARCHITECTURE.md)、[验证设计](VALIDATION.md)和 [P1 记录](../qa/trace-p1-20261223/README.md)，把首个用户问题收窄到“这次运行在哪一步失败，后面的证据支持什么结论”。一条轨迹足以开始。多运行比较、因果归因、跨包对账需要额外数据和边界。

在 P1 的 1440 × 960 字幕案例中，预览配置、保留信息和摘要占据大部分首屏，事件列表从第一行开始。第 46 条异常和它的配对需要再次定位。P1.5 首屏把这对记录、退出码、判断范围放在相邻区域。手机只展开一个主视图。移动端切到列表后仍定位同一事件。长会话的物理行号可能不连续，图形使用可见索引计算位置，引用保留原始行号。

[设计系统](../../studio/DESIGN.md)把选择方式、颜色含义与响应规则写成可检查约定。[验收记录](../qa/studio-reader-20261223/README.md)说明实际结果。首屏可见行数可以直接核对，查错速度和学习成本仍需要真实用户验证。

## 用交错调用检验选择

第二轮对照固定源码发现，Teley 在统一几何函数中裁切跨度，Agent Prism 将时间转换和选择分开。原 Studio 放大时先截取 24 项再查配对，窗口两侧的调用会消失。现以全部事件确立端点，只在绘制时求交集。用真实字幕任务的 44 → 47、45 → 46 检查交错，再用 50 项控制把端点同时移出窗口。异常条只标结果，防止把起点到结果之间的所有事件染成失败。

Nuxt 的面板把宽度、拖动和复位留在边界组件。Studio 以相同方式把分栏从阅读器拆开，保留键盘调整与双击复位，避免把报告和布局偏好一起保存。参考 TanStack 的派生行模型，先按规则引用和操作生成关键行，再叠加类型和搜索。合成列表只验证长列表定位。真实修复案例用全量和关键视图分别核对 21 条与 4 条，不以过滤后的条数充当原始分母。
