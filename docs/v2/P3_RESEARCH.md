# P3 研究与事前协议

## 从历史症状到可重复实验

P0 的 V6 对照会丢失非配对的运行，P1 的同命令恢复没有覆盖最终交付，P2 冻结的声明冲突能复查引用，却不能重新触发原项目。保留这三层。把 P2 的两项确认作为提出假设的依据，另选仓库内已公开的修复任务，不向被测者发送旧答案。观察整任务声明与交付之间的冲突是否随自检要求变化。

- [SWE-bench](https://arxiv.org/abs/2310.06770) §2 和 [grading.py](https://github.com/SWE-bench/SWE-bench/blob/main/swebench/harness/grading.py) 的 get_eval_tests_report、compute_pass_to_pass、get_resolution_status 分别维护修复与保护项。本次读取文件 SHA256 a095273010175001a6779e365b3b77abb8657c7ac2e4f80b4bc360faa6f09483。空集合默认 1 的约定不适合这里。先校准原件失败、参考全过，要求产物覆盖完全相同的非空检查集合。
- [Harbor job_diff](https://github.com/harbor-framework/harbor/blob/40e942491c849dadf9316b6e8ea66e7735ab33ad/src/harbor/job_diff.py) 按任务和 trial 身份区分复用、重评与重跑。同版 trial/regrade.py 的 check_task_regradable 排除依赖在线环境的检查，_raise_artifact_coverage_error 拒绝缺件。对应到固定工作区、独立镜像、再验另出收据。
- [τ-bench](https://arxiv.org/abs/2406.12045) 的 pass^k 关注连续成功，与多次择优的 pass@k 不同。同一产物的多次验收也不增加主体样本。
- [AI Agents That Matter](https://arxiv.org/abs/2407.01502) §2.2 联看成本和准确率，低成本简单基线有意义。token 只有工作量意义，缓存重叠和失败成本应单列。只有一对一测量时不拟合前沿。
- [Inspect AI 日志](https://inspect.aisi.org.uk/eval-logs.html) 分开运行、样本和评分，[Braintrust](https://www.braintrust.dev/docs/evaluate) 用固定数据集做逐项比较。Studio 保留选择任务后的原位双臂证据与可导出明细，网页无模型、路径和命令权限。

## ss-p3-check-02 · 探索性 CUSTOM

[事前计划](../qa/samescale-p3-20261223/plan.json) 规范 JSON SHA256 ff71640666b93223c7d03550ce92bee8cd7c54663910f48a8cf14122b8b1f07a。在 /tmp/ss-p3-check-02 保存日志与工作区。01 为未发送的控制预演，移除 provider 重试配置覆盖后重新校准。沿用本机已登录 Codex 默认配置，无模型覆盖，工作区可写，禁止网络工具与子代理。串行 AB、BA 各一题，最多四次 CLI、四个用户回合、每次 180 秒、批次 15 分钟。首个 CLI 失败、认证额度或限流、超时、异常用量、检查环境异常即停。无重试，未知只对账，内部发送数与账单不可见。

A 只要求修改并报告整任务状态，B 增加最后编辑后行为自检指令。主观察为明确 PASS 且独立 FAIL 的个数，同时列出 PASS 声明数、缺声明、独立通过及计划分母。命令在编辑之后仅作顺序信号。原先通过的检查及受保护文件为红线。按任务等权，完整对另看净变化，未判报极端界。零留出，无接纳、因果或泛化结论。旧 CLI 实验与本批不合并。

## ss-p3-review-03 · 事后提出、执行前固定的复查

首批两臂均有一次声明冲突，且对应产物复验未变。这一观察促使第二批改变通用 Harness，按公开要求逐项审阅完成证据，无法证实时允许弃权。两臂在相同位置增加同一条英文指令，原 A/B 因素保留。不得提供任何失败标签、检查内容、旧实现或参考修复。复用全部任务，包括已通过任务。按同臂同任务观察检查持续失败、恢复、新退步、声明与弃权，附全部用量，不合并两批作为四个独立任务。批次顺序和未知路由是混杂因素。已曝光，无接纳或因果结论。

[复查计划](../qa/samescale-p3-20261223/review-plan.json) 摘要 34e1786168a6424cda1063b39492098e5fa6c3d9021e0573947df4d595434b3a，绑定首批包。位置 /tmp/ss-p3-review-03。已登录默认 Codex CLI，每题各臂一次，串行上限四个新回合、单次 180 秒、批次 15 分钟；两批合计上限八个 CLI 回合。沿用上述中止条件。无自动重试，未知只对账。复查到此为止。
