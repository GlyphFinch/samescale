# SameScale 1.0 审计 ｜ 哪些资产能支撑 2.0

[蓝图](../PROJECT_BLUEPRINT.md) · [研究](RESEARCH.md) · [架构](ARCHITECTURE.md) · [推演与验收](VALIDATION.md)

审计基线 `e491090b748bfab653466cf2e3fe8f03220bcc64`。文中的 1.0 指该提交，2.0 指本轮设计，和已有 [Evaluation Methodology v2](../EVAL_METHODOLOGY_V2.md)、旧 P0 阶段分别编号。旧版对外承诺仍以[公开契约](../../PUBLIC_PRODUCT_CONTRACT.md)为准。下列路径相对仓库根。测试为静态核查的断言，观察结果来自历史材料，未重新执行产品或实验。

## 一次真实运行今天能走到哪里

1. [路由](../../frontend/src/router/index.ts) 37–41、113–114 将首页引向 /runs，已存证据走 /external-runs，调查走 /analyst。旧 [PROJECT_STATUS](../PROJECT_STATUS.md) 的首页调查描述属于 9 月。私有来源须先由操作员批准，网页导入和终端验收分权。开发者能核对独立收据，不能单凭进入详情页知道同一行为是否反复、改动会损失哪些成功任务。
2. `src/harnesslab/external_evidence/service.py:309–346,460–515,623–679` 展示实际断点。先固定工作区再做只读投影，删除自由文本、原始 ID 和命令，保留 ordinal、事件类型、状态、摘要等。diagnosis 返回消息序号及失败工具，并固定根因为空。AGENT_MESSAGE 只能推出有消息，无法推导消息宣称了 PASS。code-only 分支无 Episode。当前仅有轨迹而无工作区时无法沿此入口建立记录。
3. [AnalystHomeView](../../frontend/src/views/AnalystHomeView.vue) 区分公共离线示例、冻结调查和私有会话，[AnalystView](../../frontend/src/views/AnalystView.vue) 按实验列会话、恢复、提案，[InvestigationReport](../../frontend/src/components/InvestigationReport.vue) 明示审阅不执行。`analyst/graph.py:329–337` 只接受本会话的任务、单元和引用。外部记录的 comparison_eligible 和 execution_authorized 都是字面量 false。把这些记录直接塞进实验表或把已有审批当作新执行许可会破坏契约。

**判断。** 最值得保留的是宿主如何核实证据、控制验证资格和约束声明。重建的核心是连接「一次运行中的具体观察 → 跨运行问题 → 检测器资格 → 候选版本决策」的对象关系。平台不应要求先迁入被测执行器。

## 按能力作出取舍

源码列除注明外相对 `src/harnesslab/`，测试列相对 `tests/`。继承仍需适配测试，舍弃指退出 2.0 默认路径，均不删除旧功能或修改旧证据。

|能力及位置|测试实际约束|2.0 决定与风险|
|---|---|---|
|批准、快照与身份。external_evidence/models.py:92–127，external_evidence/service.py:352–459,567–650,712 起，code_snapshots/service.py:143–179,413–466|test_external_evidence.py:203–238,285–334,406 起防脏输入、篡改和零检查重锚，test_external_evidence_generic.py:119–163 校验同意、来源未认证、覆盖与回放|继承受控目录、先固定后读和旧摘要算法。新建无需代码的入口与按字段授权的安全投影。旧标识保留原样，不能通过补写 harness 字段使历史升级。|
|轨迹。harness_lane/models.py:221–258，harness_lane/trace.py:370–408，multi_harness/trace.py:159–196,412 起，external_evidence/converters.py:40,191 起|test_multi_harness.py:460–542 将 API 重试、未知事件、已有进展耗尽预算、无完成进展超时分开|复用格式读取，重构跨源关联。原有线性事件包含不少可选字段，无法统一表示并发因果、工具实际输出和模型可见输出。产品外部输入的支持集小于内部采集器集合。|
|原生 hooks。episodes/hooks.py:66–113,156–210，episodes/verified_hooks.py:37,238 起|test_native_hooks.py:222–236 拒绝混合会话和残缺凭证，test_verified_hook_synthetic.py:192–250,403–450 区分独立成功、篡改和错绑|保留配对与最小披露。normalized 按 call 键排序后排入 pre/post，ordinal 是规范顺序。不能用它认定最后一次修改与测试的先后，需单独的时序能力。|
|任务准入与验收。local_plans/tasks.py:216–289，external_evidence/verification.py:30–91，local_execution/sandbox.py:13–52|test_custom_task_qualification.py:89–130,206 起覆盖资格、暴露、错源。test_external_evidence_docker.py:68–142 合成工作区通过、失败、超时和复读|继承基线失败、参考通过、镜像 ID、存储隔离、锁、独占已启动标记、回读收据。增加要求映射、正解多样性和单点反例。验收只约束指定产物。|
|生命周期与统计。experiment/lifecycle.py:170–295，experiment/queue.py:306–435，experiment/statistics.py:358–466|test_experiment_lifecycle.py:140–213 保留初次尝试、拒从能力失败恢复。test_experiment_statistics.py:220 起检验确定性配对|复用逻辑槽与物理尝试、租约及统计函数的语义。summarize_pair 的 binary 包含部分可比，时延仅取可比且有值的对，必须显示各自分母。新加外部请求多对多复用账和会话聚类。舍弃每批默认完整矩阵，按决策和样本功效规划。|
|可比性。comparability/engine.py:118–181,409–412|test_comparability.py:271–316 对缺 observed model 给 partial，错配阻断，轨迹覆盖不同可 partial。test_experiment_plan.py:94 起约束单因素|继承按比较意图逐字段判定。无 blocking 可进入部分描述，正式比较另算。新加材料、历史策略、判据和顺序效应，禁止部分可比驱动因果声明。|
|实验诊断。diagnosis/service.py:84–125,220–280,417–424|test_diagnosis.py:167–234 覆盖稳定分组、受控关联和合成隔离|首个匹配条件返回单类，trace_pattern 统计类型和失败数，cluster 键含任务与 cell 分层。适合稳定复核，无法表达先失败后恢复或跨任务相同机制。保留为历史特征，另建多标签时序发现。|
|辅助诊断。failure_diagnosis/service.py:70–114，见[边界](../FAILURE_DIAGNOSIS.md)|test_failure_diagnosis.py:158–180,240–280 约束回退、无工具、引用及回放|复用结构验证与只读后端边界。现有验证保证至少一条检查引用，不能判断解释语义。fallback 汇总检查文字却引用首条，存在命中后项、首项不支持的风险。新设计要求逐断言绑定，规则也要受检。|
|Judge、调查与报告。judgelab/calibration.py:24–43，analyst/graph.py:63,329 起，analyst/sessions.py:74–86,239 起|test_judge_contracts.py:115,189,356,559 覆盖隐藏答案隔离、恶意内容、严格输出与 L0 权威。test_analyst_contracts.py:174–247,319 起拒绝虚假引用与冲突事实|保留事实校验、会话日志和提案审阅。先用确定性计算生成事实。可选调查只读，移出必经路径。舍弃以聊天会话、一次模型置信度或历史演示作为问题身份。|

## 历史证据能校验哪些设计

### V6 与 K-B4，配对有效性先于显著性

- [分析数据](../../release/core-real-matrix-v6-analysis-dataset.jsonl) 的 SHA-256 为 `d07f6c96e3bd7882137355cb8b5d2d5682e3d51bffcedce6292375d4a54bbd1d`。按 slot_id 去重仍有 630 个，18 题 × 5 重复 × 7 配置。effective_outcome 重新统计得到 403 能力通过、196 能力失败、29 基础设施、2 取消，79 行 recovery_attempted 为真。恢复没有增加 79 个独立样本。
- [原统计](../../release/core-real-matrix-v6-final-analysis.md)和[归因报告](../../release/kb4-final-attribution-report.md) §2–6，直调 GPT 有效 83/86，Codex medium 65/86，计划分母却各为 90。两边有效数相同仍只有 82 对完整，17 退、1 进，按题等权差 −19.35 个百分点。82 对全为部分可比，模型实路由、Provider 配置和轨迹覆盖有限。medium/high 的 83 对仅 42 对可比，34 个不一致中仅 2 个可比，无题满足当时五次可比要求。原区间与小 p 值不弥补这些缺陷。核查 95 个成员仍有 17 个工作区树、9 个验证树不匹配。
- [三例](../../release/badcases.json) slots 0–2 为两个签名，详见归因报告 §7–8。Java 未修改，另两例 Python 同现空键检查失败，一例有编辑与命令，一例仅有交付和验证证据。三条 root_cause 均为空。后两者跨系统出现，优先审查公开要求和判据边界。V6 的超时也跨层，原报告区分有进展的预算耗尽和基础设施超时。不存在由延时聚集直接推出「加时就能修好」的依据。
- [J4](../../release/core-real-judge-v7-j4-report.json) cells[0] 的 l0_case_count 为 13、分歧和覆盖改判均为 0，limitations 明确小型受控套件。不能认证新领域语义。另见[真实 Analyst 更正](../evidence/REAL_AGENT_SMOKE_20260909_CORRECTION.md)，报告曾把有效决策上限 4 显成 8，实际 4/4、工具 9/12。保存有效配置和更正事件，旧报告不重渲染覆盖。

### 三种不可互代的真实输入

|证据|可确认|不支持与产品含义|
|---|---|---|
|[字幕开发任务](../evidence/l1-a-candidate-real-20260921/README.md)、[规范事件](../evidence/l1-a-candidate-real-20260921/normalized-trace.json)、[补充审计](../evidence/l1-a-candidate-closeout-20260921/README.md)|单次 600 秒边界，记录 601.037 秒，保存 5 文件。56 个事件中 41 个命令类、10 个文件类，末项仍 in_progress。Verifier NOT_RUN，任务 NOT_VERIFIED|条目数量不等于独立命令数。CLI 退出 0 只代表记录落盘，不能推断供应商故障、实际花费或任务失败。此处 LectureLens 是被修改的仓库，区别于教学 Agent 对照。|
|[Codex 原生捕获](../evidence/real-codex-native-hook-20261007/receipt.json)及[规范事件](../evidence/real-codex-native-hook-20261007/frozen/attempt-1/normalized.json)|12 事件，首尾加五组调用，原 Episode 未验证，另附 CUSTOM L0 5/5 PASS，comparison_eligible=false|没有退出码和模型可见内容，不能还原输入或把两次离线 Replay 计作新运行。成功案例也应进观测覆盖清单。|
|[MiniShop 公开投影](../evidence/minishop-first-real-20261017/public-result.json)、[复核](../qa/minishop-first-real-review-20261018.md)、[新版资格](../qa/minishop-verifier-1.2.0-20261018.md)|旧 1.1.2 一次 24/26，C05、C13 失败。C05 强制 2xx 过窄，C13 布尔转换有静态支持，实际响应和写入未记录|不能从断言失败认定两个产品缺陷。1.2.0 的合成双合法路径和变异控制只证明新资格，绝不把旧分改为 25/26。|

### 外部 Coding Agent 批次与评测器的反例

- [逐题 JSON](../evidence/swe-full-20261014/report.json) rows 与 [CSV](../evidence/swe-full-20261014/results.csv) 和[摘要](../evidence/swe-full-20261014/effective-run-summary.json)记录固定 30，环境失败 5 题 Agent 物理次数为 0。有效 25 自报均 PASS，其中 23 独立通过、2 不符，SWE 18/20，HumanEval 5/5。计划交付通过 23/30 和有效通过 23/25 要并排。保留试跑与新增行按任务唯一计数。属于外部 Codex CLI，未证明产品内真实运行已开放。
- [案例说明](../evidence/swe-full-20261014/README.md) 73–85 行、[离线核对](../evidence/swe-full-20261014/offline-review.json)、[归档索引](../evidence/swe-full-20261014/archive-receipt.json) 支持按行追溯。Git 外私有 diff、日志、原收据没有在此重开。Sphinx 12/14 与 SymPy 1/2 的具体症状来自已归档说明。[辅助诊断记录](../FAILURE_DIAGNOSIS.md) 115–137 行的四次历史调用包括两次解析降级。后续解释指出 Sphinx 症状，漏掉 SymPy 的 Unicode 数字范围。两例不足以估计诊断准确率。
- [变异方法](../VERIFIER_CANARY.md)与[里程碑](../../CURRENT_MILESTONE.md)中 2026-10-16 SWE Verifier sufficiency Canary 段记录，18 个原通过项各注入一处，15 检出、2 漏检、1 超时。Astropy8872 与 Pytest8399 的定向探针提供额外反例，后者范围比原问题更宽。原始变异产物在 Git 外。这给出针对选定错误类型的风险，不能解释为全量覆盖率。

**边界结论。** 历史记录可以验证数据模型会不会丢失未知、否定和异议。它们已公开、被阅读且有的只剩摘要，不可作新检测器独立盲测集。1.0 既无充分证据支持默认自动归因，也没有证明用户愿意为接入完整轨迹支付额外成本。两点都应单独验证。
