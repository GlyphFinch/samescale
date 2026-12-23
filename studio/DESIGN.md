---
version: alpha
name: SameScale Studio
colors:
  scope: "#192238"
  ruler: "#b0bed7"
  paper: "#ffffff"
  sidebar: "#f5f7fb"
  surface: "#f8f9fc"
  hover: "#eef1f6"
  line: "#e1e5ec"
  subtle: "#eff1f5"
  ink: "#181d2a"
  text: "#40495c"
  muted: "#58657b"
  primary: "#3557cc"
  selected: "#e9eeff"
  command: "#395fc8"
  message: "#8051b8"
  danger: "#c13933"
  warn: "#995909"
  edit: "#087d6a"
  coral: "#e05b4b"
  jade: "#20a68b"
  focus: "#4263d5"
typography:
  title:
    fontFamily: Inter Variable
    fontSize: 25px
    fontWeight: 680
    lineHeight: 1.3
  body:
    fontFamily: Noto Sans SC Variable
    fontSize: 13.5px
    fontWeight: 450
    lineHeight: 1.55
  code:
    fontFamily: IBM Plex Mono
    fontSize: 12px
    fontWeight: 500
spacing:
  unit: 4px
  gutter: 30px
---

# SameScale Studio 设计系统

## 从一次失败开始

徽记沿用两片错开的钴蓝半圆。读图时同一个蓝色位置标记贯穿四条轨道，映射到行号、选中行和证据引用。保留白纸般的工作面，工具与案例放在独立的浅灰侧栏。首屏直接打开第一条有证据的异常，其次是候选声明或有配对的记录。时间未知时只表达顺序。无法确定顺序时撤去整张活动图。

## 色彩与文字

浅色基准在页首，深色覆盖和状态选择器见 [system.css](src/design/system.css)。改动基准色时同步更新两处，Vitest 检查映射。主操作、链接和选择使用 primary。助手用 message，命令用 command，修改用 jade，失败用 coral。正文分别用 ink、text 和 muted。告警用 warn，失败文字与成功文字用 danger、edit。颜色只提供第二种线索。保留状态文字、图形和位置，成功标记限于已知对象。

中文使用本地可变字重思源黑体 Noto Sans SC，拉丁文使用 Inter，行号和摘要统一使用 IBM Plex Mono。标题自然换行。仅允许可从详情找回的信息在列表截断。摘要可选取、可换行。动词放在操作最前面，未知对象直接说明缺少的证据。

## 组件与尺度

- 侧栏宽 232，工具栏高 58。980 以下由抽屉接替侧栏。740 以下事件流与检查面板切换，首屏先展示选中事件。正文边距从 30 缩至 20 和 16。
- 按钮共用常规、outline、primary、icon、link 和 ref。高度 32，窄屏图标目标 36。次要操作使用无底色按钮。标签使用 badge，静态标签不显示指针。
- 图形条带以可见索引布置。蓝条横跨一对记录，错行表示调用交错，虚边表示开放调用。密集情况按列聚合，键盘和原始行筛选可到达每条记录。异常定位始终遍历完整来源。
- 事件流每行 42，滚动时保留列头。选择高亮同时改变左边线和序号，记录来源单列，窄屏移至详情。详情按事实、配对、解释、行动的顺序排列。整次运行诊断另设入口。
- [Modal](src/design/Modal.vue) 共用原生焦点限制、关闭和焦点归还。对话框标题标注目的，删除和保存各有明确确认。禁用动效时不执行过渡。偏好仅保存主题。
- 在 [真实画面与验收记录](../docs/qa/studio-p15-20261223/README.md) 复查窄屏、键盘、深色、稀疏来源、缺少过程与独立收据。新增图形必须提供同一事实的文字路径。

## 诊断区的交互契约

读图区在浅色和深色中都使用深蓝底。scope 是背景，ruler 是刻度。轨道用低明度蓝灰留出基线，珊瑚色斜纹标异常，白色描边标当前对象。单边双线表示该端超出窗口，空心虚线只表示未配对。对应列表同时强调当前行和已配对的另一行，以完整选色和淡底区分。对比度回归检查正文、状态字和图轴，完整无障碍审计仍需单独完成。

主栏初始请求 57% 宽度。[分隔条](src/design/SplitHandle.vue)支持拖动、左右键、Home、End、双击或回车复位。请求范围为 44% 至 66%，同时给事件和详情各保留至少 340 和 350 像素。手机切换单栏，短屏桌面在首次打开时收起活动图。首个键盘入口可跳过导航。查找结果改变时播报数量，当前选择被排除时提供回到该行的按钮。列表视图、分栏和搜索不持久化。

[交互检查](tests/browser.py)覆盖真实案例和合成边界。[令牌与几何测试](tests/trace.test.ts)要求两套主题提供相同角色，正文与默认底色的对比度至少为 4.5。扩展颜色时更新页首基准、深色值、使用部位和对应断言。

## 版本对照

[对照页](src/components/Comparison.vue)沿用深蓝范围栏，将变更因素、证据资格和结论放在同一视区。任务列表优先定位保护项退步，再选缺测或失败。原件、A、B 共用检查行，声明冲突显示在交付证据上方。跨批跟踪按臂标注检查名与变化，事件序号与收据延迟到展开时展示。右栏按质量、声明、耗时、用量、费用排列，数值右对齐。1130 像素以下先逐题后汇总，600 像素以下任务状态在名称下方。上传时显示「来源未认证 · 仅试算」，错误保留上一份可信上下文。评审意见随 JSON 导出，换批时复位。见[亮色、深色和窄屏验收](../docs/qa/samescale-p3-20261223/README.md)。
