# SameScale 2.0 P2 · 跨运行发现与回归集冻结验收

实现提交：`39424ebb436ed2f2725966e061d5b0648d5ff495` · 研究协议：[`P2_RESEARCH.md`](../../v2/P2_RESEARCH.md) · 使用指南：[`P2.md`](../../v2/P2.md)

本记录覆盖 P2 已提交实现和浏览器输出。最终文档提交仅增加本 QA 包、入口说明与根目录离线 CLI 启动器，不改变 P2 实现。截图是主会话在 Chromium 156 中保存的实际 UI。完整可复核套件与答案分离输入附在本目录。原始凭据或原始轨迹没有复制进仓库。

## 实际交互与视觉检查

- `discovery.png` 展示跨运行问题列表和频次/证据概览。
- `private.png` 展示人工裁定与冻结套件流程。
- `frozen.png` 展示冻结集详情。
- `mobile.png` 展示窄屏排版。
- 主会话浏览器流程使用已获准的真实受控 exec 轨迹，同时检查内置真实历史样例。覆盖完整证据跳转、确认/弃权、分类、拆分/合并草案、冻结、两类导出、重新打开、来源删除/裁定撤回、私有批准与锁定。确认没有外部页面请求。
- 视口实测为 320、390、768、1024 和 1280 CSS px。浏览器输出确认 archive、evidence、rejection、split、merge、freeze、export、reopen、responsive 以及 private approval/freeze/lock 流程通过。

![问题发现列表](discovery.png)

![私有裁定和冻结流程](private.png)

![窄屏 Studio](mobile.png)

![冻结套件视图](frozen.png)

P2 新增操作没有自然存在的旧版同屏画面。视觉重构前后的 Studio 真实对照可查看 [P1.5 桌面比较](../studio-p15-20261223/compare-1440.png) 和 [P1.5 手机比较](../studio-p15-20261223/compare-390.png)。P2 截图记录在既有 Studio 设计系统上的新流程，不将新功能伪装成旧版截图比较。

## 样本与诊断核算

| 证据 | 实际观察 | 允许的结论 |
| --- | --- | --- |
| SWE 混合报告 | 30 行：2 条自报 PASS 且正数检查实际 FAIL；20 条有检查且明确 PASS；8 条未判，其中 5 条 `NOT_RUN`、3 条虽声明 PASS 但缺检查数 | 2/20/8 是这份历史报告的核算分母；8 条不能当作对照 |
| LectureLens 字幕 | 56 个事件；明确失败引用为 `[46, 47, 49, 51]` | 一个运行中的四处可定位失败证据，不是四个独立运行 |
| 获准受控 exec | 21 条事件：L6 失败、L14 修改、L18 相同命令恢复、L20 声明候选 | 失败和随后恢复都保留；恢复不抹掉失败，也不证明任务交付 |
| 原生 Hook | 历史收据 5/5；Episode 未验证，没有明确失败记录 | 不能升级成 Episode 通过或确定对照 |

跨项目出现的相似行/动作只能作为症状类比。两条真实运行没有证明共同根因。样本都已在 P0/P1 研究或实现期间曝光，冻结包 `exposed=true`、`fresh=0`、`execution_authorized=false`、`comparison_eligible=false`。没有专家双标，没有盲测，也没有新增 Agent、模型或 Verifier 运行。

## 检查结果

固定 P2 实现提交上的记录如下。

| 检查 | 结果 |
| --- | --- |
| 定向 Studio/P2 Python | 25 passed，1 个 FastAPI TestClient 依赖弃用警告 |
| Studio Vitest | 24 passed |
| 文档与 CI 路由契约 | 13 passed |
| TypeScript 类型检查 | 通过 |
| Studio 生产构建 | 通过 |
| 主会话 P2 Chromium 156 | 真实受控 exec、私有工作流与上述宽度通过 |
| P1.5 Chromium 156 回归 | 通过 |
| CLI 固定样例自检 | 4/4 精确状态/引用匹配；错误输入返回 `INVALID`、退出码 2 |
| 独立审查者对 P2 固定提交的 Python/Studio、类型与构建核验 | 通过其实际运行的检查 |
| 独立审查者 P2 浏览器 | **NOT_RUN**。独立容器没有 Chromium，且未把主会话浏览器日志称为独立复跑 |

CLI 的 4/4 是用完整套件中的预期答案构造候选输出，再检查自身协议和摘要的一致性。这是线路冒烟检查，不是独立评估，也不能作为发现准确率。独立审查摘要见 `/tmp/ss-p2-independent-01/acceptance.json`，其摘要 SHA-256 为 `9927f1d9213f3444ed6e7722b9cca432c5feb2023fad5f30ac2dbeddc25eca90`。该审查核对归组、分母、引用、裁定并发序号、摘要绑定、撤回和答案分离。

## 冻结材料与复现

- [`suite.json`](suite.json) 是**含预期答案**的完整保管者文件，含 4 条样例。它只能在隔离的评测开发/保管者场景访问，不能交给被测检测器。
- [`inputs.json`](inputs.json) 是检测器输入投影，不含预期状态和引用。
- [`manifest.sha256`](manifest.sha256) 对套件、输入与截图逐文件固定 SHA-256。运行 `sha256sum -c manifest.sha256` 可检查工作目录内容。

在仓库根目录离线复核完整套件的固定答案完整性（不代表检测器评估）可运行：

```bash
./samescale-eval docs/qa/samescale-p2-20261223/suite.json \
  --pin ecf219db7127123476742d4577c55afa37f1761860fd9aac17a136e5f1895d5a
```

检测器候选文件应以该套件 ID 填 `suite`，并在 `results` 对象里为四个 case ID 各给出 `state` 和 `refs`。CLI 独立重算输入并要求完整覆盖与精确引用。测试输入导出方式可用 `--inputs`，导出不含答案。由于本套件已曝光，用它比较未来规则版本仍不等于留出评估。

## 未覆盖项

- 仅两个真实运行，不足以验证跨项目分类质量、共同根因或一般化表现。
- 没有独立领域专家标注和一致性测量，人工裁定质量未经双盲评审。
- 当前离线评测仅覆盖 `claim` 固定套件的自洽性。没有为有限的 `command` 症状规则另造一套真实、有对照的评测集。
- 没有执行 Agent、模型、持续集成或产品部署；没有给 SameScale 或 Agent 输出提升率。
- 独立审查者浏览器未运行。主会话的浏览器记录与截图不是独立验收证据。
- 全仓回归、远端 CI、不同操作系统及生产数据库迁移不在本次检查范围。

费用/外部调用按工作记录标记为 `UNKNOWN`，本记录不把其写成可审计的零费用结论。
