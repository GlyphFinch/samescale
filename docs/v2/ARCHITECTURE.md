# SameScale 2.0 ｜ 架构、数据与接口契约

[规划与首版边界](../PROJECT_BLUEPRINT.md) · [研究](RESEARCH.md) · [复用清单](AUDIT.md) · [验收](VALIDATION.md)

本文是拟议设计。例子为接口约定，仓库尚未实现 v2。目标是让同一批获准的输入能稳定回答「发生过什么、证据能支持到哪一步、如何检验下一次改动」。被测 Agent 可在外部运行，平台内分析者没有它的权限。

## 1. 组件和信任边界

采用现有 Python、FastAPI、SQLAlchemy/Alembic、PostgreSQL、Vue 3/TypeScript 的模块化单体。复用现有 Worker 进程模式和隔离验证边界。确定性流水线不引入 Agent runtime、消息中间件或向量库。已有 LangGraph 调查仅作为可选只读消费者。

```text
外部 Agent / 直调 / CI / 业务应用        既有 1.0 只读快照
       │ 操作员选取并批准                     │ 原身份
       └────────→ 隔离读取与字段投影 ←─────────┘
                       │ 安全清单、事件、缺口
                       ▼
                私有内容库 + PostgreSQL ←── 已核验的独立收据
                       │                      ↑ 独立操作员通道
          资格与规则 → 逐条观察 → 问题归组     原 Verifier 沙箱
                       │             │
              只读事实查询       复核与草案 → 冻结实验清单
                       │                         │
                Vue / CLI ←── 比较报告 ←── 候选结果再导入
```

|模块与拟议责任边界|可读、可写|明确禁止|
|---|---|---|
|ingest，操作员本地命令|批准清单白名单内文件或旧导出。仅输出脱敏包、检查摘要和拒收码|自动发现本机会话、读账号、执行内容、经 API 接收宿主路径|
|evidence，服务端|只读重验原身份、投影、事件和引用。新资料追加版本|把外部声明升级成独立验收，为缺失内容编造事件|
|evaluation，离线 Worker|按固定规则与资格计算观察、覆盖和报告快照|网络、shell、导入第三方检查代码、修改原判|
|diagnosis，问题与审阅|聚合同版观察、候选解释、证据边、异议与裁定日志|跨域拼链、让模型填写可信事实、替用户签字|
|experiments，注册与对比|封存计划、匹配回传的物理尝试、计算资格和版本建议|从审批状态继承执行权，自动发请求、改仓库或部署|
|现有执行边界|操作员另行授权的独立 Worker 可读指定产物和隐藏包，只返回允许披露的收据|Web 挂 Docker socket、把 oracle 交给被测方、复用消耗过的授权|

所有新模块逻辑上置于 `src/harnesslab/` 内独立子域，Web 增量路由与现有 /runs、/external-runs、/analyst 并存。沿用 harnesslab CLI 和 `HARNESSLAB_*`，新表独立前缀，应用仅通过旧版只读适配器访问旧对象。首版可完全断网分析。新增可选模型解释时仅允许经过审阅的公开片段和引用白名单，使用现有 Provider 边界、无工具和严格结构解析。错误时保留规则观察，解释标不可用。

## 2. 输入、身份与证据层次

### 接入协议

一个包包含版本化 manifest、获准的 events.jsonl 或已知格式输入，可选任务引用、最终产物摘要、检查收据、用量、声明、批次计划。无轨迹时要求至少有可定位的交付物或结果凭证。原始路径只存在于操作员本地策略。声明中的结果、环境和主体都视为来源主张，宿主另写 provenance。每个包必须标明工作区、Official/Custom、真实/合成/未证实、审批用途、授权范围和保留期限。外部普通导入固定为 Custom，Official 只经既有受信注册路径。未认证真实来源显示为「声明真实，来源未认证」。

1. 预览在有界临时目录内取一次只读快照。限制普通文件、相对路径、文件数、字节、结构深度、编码、重复键、压缩展开量。新流首版沿用旧入口上限 4,096 行、单行 1,000,000 字节，另限流总量 32 MB。超限整包拒绝，不静默截头尾。禁止软硬链接、目录穿越、设备文件和输入输出重叠。
2. 按已知格式解析后再做字段允许清单和敏感数据检查。密钥、原始推理、个人信息和隐藏材料不得进入存储、遥测、异常、提示或报告。默认只保留分类、摘要、数值、状态和局部匿名 ID。额外可见文本需单独批准限定字段与区间。疑似秘密无法安全剥离时拒收。脱敏会损害语义时记录所失能力。预览只给安全摘要、缺口和待批准指纹。
3. 批准绑定 source_revision、投影策略、工作区、用途、过期时间及预览摘要。确认时核验固定字节，变化回到预览。原始资料留在原受控来源，临时材料按期限销毁。长期库只保存获准投影和准许留存的内容摘要。低熵敏感值连裸摘要也不导出。用户可撤回，先阻止所有后续读取，按引用范围清理内容与派生缓存，仅保留允许的撤回审计信息，受影响报告标不可复核。
4. 记录 scope、来源格式与版本、适配器版本、摘要清单和可用能力。旧包经旧 reader 校验后加映射，不能仅信 JSON 的 VERIFIED_PASS 字符串。无校验路径只作 RECORDED。工作区与会话仅人工绑定时保留 OPERATOR_ASSERTED_NOT_ATTESTED。

### JSONL 最小映射

新适配器读取明确注册的 Codex JSONL 版本，复用 `harness_lane/trace.py` 的结构检查。在删除文本前只提取获准的结构化信号。清单逐文件记录 kind、format_rev、digest、bytes、record_count、source_scope。伴随数据须绑定同一包、原生事件 ID 和交付摘要，且注明由谁生成。普通自报清单不能签发可信覆盖。

|输入|安全事件与规则所需字段|不能推出|
|---|---|---|
|thread.started、turn.started、turn.completed / failed|会话与回合的匿名 ID、开始结束、终止类别、已有 usage 与通道覆盖|回合完成不说明产品已交付|
|item.started / updated / completed|按会话、分支、item_id 连接生命周期，保留事件 ID 和源行号。命令只存操作类别、参数指纹、状态和可得退出码；文件变更区分计划与已应用|开始与结束不能计两次调用，工具完成不代表用户可见|
|agent_message、伴随 claim|仅授权的结构化 claim_scope、claim_value、artifact_rev、确认方式与定位。仅有消息时置 claim=UNKNOWN|不从关键字或退出 0 推断整任务成功|
|外部 CI 或已签核发布记录|check_scope、subject_rev、检查集合、实收计数、结果、通道、时间边界与独立性|不能默认它出现在模型上下文中|
|error、未知类型、重试或流提前结束|记录安全类型和缺口范围，不能解析结构则隔离，已知扩展事件保留 UNKNOWN 类别|不能跳过异常后宣布整条轨迹完整|

最小中性投影事件示例，仅为说明字段的合成数据。无 source_seq 的旧摘要允许 display_seq，不能参加顺序判断。

```json
{
  "event_id": "e7",
  "branch": "main",
  "turn": 2,
  "source_seq": 7,
  "kind": "check_result",
  "actor": "tool",
  "channel": "tool_actual",
  "call_ref": "op3",
  "object_rev": "example-revision",
  "state": "completed",
  "safe_fields": {"scope": "unit", "collected": 0, "exit_code": 0},
  "source_locator": {"file_ref": "f1", "line": 7}
}
```

该事件记录一次命令结束且零收集。若此前有需要验证的修改，第 8 条为已确认的同版本验证声明，只有完整窗口显示没有其他有效检查时 R2 才能判违规。仅有第 7 条时不能判断声明。要推断模型可见还须有 visible_in 边及相应投影。

### 身份与去重

新对象的语义指纹按版本定义的 canonical JSON（UTF-8、键排序、显式空值、数组保序、禁止 NaN、金额用最小单位整数加币种）计算 SHA-256，包含类型域与 schema 版本。时间戳仅在属于被观察事实时参与。旧对象沿用原字节与原算法，不重新序列化求旧 ID。数据库主键为内部不透明 ID，所有外键和查询带 workspace_id、namespace，同摘要不会跨权限域查重或共享内容。

- **输入字节与运行发生分开。** source_revision 绑定获准文件清单与各字节摘要。projection_key 再含 adapter 和 policy 版本。同内容重复导入复用投影。一次发生由来源系统、原生执行标识及尝试序号绑定。标识缺失时退化到来源包和本地记录号，标 UNKNOWN_DEDUP，不进入独立重复统计。相同执行标识出现不同字节先隔离冲突，补录必须有新修订和前驱。
- **计划、尝试、请求分开。** slot 由计划、案例、臂、重复号唯一确定。一次初始和每次获准恢复各占一条 attempt。一个 attempt 可关联多个请求，同一请求也可被不同逻辑臂复用。request_id 表示物理发送，input_digest 仅表示输入相同，不能将两次真实同输入的独立调用误合。无可信 ID 时只给已知费用下界及覆盖。重播已有收据不会增加物理次数。
- **结论与投影分开。** observation_key 包含投影、对象范围、检查版本、参数、所需收据及证据切片摘要。report_key 包含计划、结果集合、资格策略、裁定快照和计算器版本。同版重复请求返回相同语义结果，展示时间与访问日志不入摘要。追加新规则、补证或更正均产生新记录，明确 supersedes 与失效原因。

## 3. 关系模型

以下为最小逻辑表。版本化实体一经冻结只追加，状态由生命周期日志投影。大文件按作用域和摘要放入私有内容库，小型结构留在 PostgreSQL。外部匿名投影不能作为本地全量 Replay 的替代。

|对象|关键字段及约束|
|---|---|
|batch / import_item|source_ref, source_revision_id, expected_count, idempotency_key, body_digest, lease_generation, status, rejection_code。工作区内同操作幂等键唯一。|
|source_revision / projection|source_kind, native_id, format, manifest_digest, approval_ref, authenticity, adapter_rev, policy_rev, safe_blob_ref, expires_at, status。保留 legacy_kind + legacy_digest 反查。|
|contract_rev / criterion|public_requirement_ref, requirement_digest, check_ref, expected_scope, required, severity, evidence_level, qualification_ref, image_digest, applicability。独立条件与产品专属条件分组，版本内 criterion_key 唯一。|
|case_rev / suite_rev / membership|task_ref, input_digest, family_id, session_script_digest, expected_turns, environment_rev, split, exposure, weight。按家族划分 discovery、tuning、regression、holdout。回归可复用，不再声称独立。|
|system_rev / plan_rev / slot|模型请求与实测身份分字段，Provider 路由、推理、Harness、工具、提示、检索索引、历史策略、预算和环境指纹。计划固定比较意图、臂差异、试验顺序、套件、评分与门槛。无计划的历史运行不补造 slot。|
|attempt / request / attempt_request|slot 可空，origin_key, attempt_no, parent_attempt, phase, stop_kind, observed_model, output_ref。请求保存状态、去重来源、缓存、计量单位、价格版本和 provider_receipt。关联表记 turn、用途、复用与否。|
|trace / event / edge|projection_id, attempt_id, session_id, branch, span_id, parent_span, turn, source_seq, display_seq, kind, actor, role, channel, observed_at, call_ref, state, object_rev, safe_fields, source_locator。边类型含 parent、responds_to、before、visible_in、derived_from、supersedes。|
|coverage / artifact / receipt|按通道、范围、区间声明完整度与理由。artifact 绑定工作区或发布回答、版本摘要、可见范围。receipt 绑定 task、artifact、verifier、环境与物理尝试，记录应收、实收、逐项状态、独立性与来源。|
|rule_rev / observation / citation|声明输入能力、触发、例外、窗口、目标、输出和资格。观察含对象 ID、verdict、reason_code、authority、scope、校准状态。引用含投影、事件或检查键、字段、区间、字段摘要和支持或反证方向。|
|issue / finding / review|issue 是稳定人工主题，finding 连接多个观察及解释、反证、缺证、责任候选、置信依据、最小证伪实验。review 追加 reviewer_role、身份来源、旧版本、裁定、理由和时间，分拆合并保留谱系。|
|regression_rev / exposure_log / comparison / decision|草案来源、可见输入、封存标签引用、对照、回归类型。记录家族、主体、用途、首次接触、使用状态。报告固定合格对、排除理由、分母、结果向量、建议和限制。人工决策另记目标版本与追踪窗口。|

主查询索引为 (workspace, namespace, attempt, branch, source_seq)、(trace, call_ref)、(rule_rev, verdict, case_rev)、(issue, system_rev)、(plan, case_rev, repeat, arm)。按已完成批次增量物化列表，详情按游标读事件，聚合可由不可变记录重建。禁止以文件名、显示名或会话标题联接。

### 时序和可见性

source_seq 保存源内顺序，display_seq 只用于稳定展示。排序类型为源内有序、显式偏序、规范重排、未知。跨进程仅信有来源的边，墙钟接近不建边。相同 call_ref 在会话和分支内配对，重复结果、无对应调用、环、缺失父节点分别报告。多分支写入同一对象且无可判顺序时相关规则弃权。actor 区分人、模型、Harness 注入、工具、环境、Verifier 和未知。role=user 不能推出真人。

分别记录 tool_actual、model_visible、draft、published、independent_check 五类通道。每个窗口的能力如 order、pairing、edit、check_result、scope_binding、claim、visibility、usage 取 COMPLETE / PARTIAL / ABSENT / UNKNOWN，并保存覆盖依据。只有可信采集声明和边界检查均通过才给 COMPLETE。截断、未解析类型、脱敏、分支缺失和旧 hook 规范重排降级受影响能力。实际执行成功与模型看到成功分两条事实。缺少完整通道时可陈述阳性记录，不能据缺席判违规。

## 4. 判定、归组与实验生成

### 四条互不覆盖的状态

- 运行状态记录 NOT_RUN、RUNNING、COMPLETED、STOPPED、INFRA_ERROR、UNKNOWN。终止原因另含主体预算、工具超时、验证超时、用户取消等。导入、进程、任务各自独立。
- 交付验收记录 NOT_VERIFIED、VERIFIED_PASS、VERIFIED_FAIL。须由身份一致、资格有效、生命周期完整的独立 L0 收据支持。必需项非空、逐项唯一、均已执行才汇总，任一失败则 FAIL。缺项、跳过、超时、零项或绑定不明不产生新验收；保留已见的逐项失败。摘要损坏单列 CORRUPT 并阻断读取。旧结论原封保留，新视图另算适用范围。
- 过程及语义评测输出 PASS、FAIL、NOT_APPLICABLE、INSUFFICIENT_EVIDENCE、ERROR。先判断适用前提是否可知，已知不适用才给 N/A。计算器异常归 ERROR。可判结果必须带引用。L0 > 人工金标 L1 > 模型 L2 仅用于**同一对象、同一命题和版本**。机械引用存在与语义支持分属不同命题。模型自述是观察对象，独立 AI 评阅仍属 L2。争议附加有效性状态，不回写历史。
- 诊断表达 OBSERVED、ASSOCIATED、HYPOTHESIS、CONTROLLED 或 UNKNOWN。过程信号与交付失败即使都为 L0 也只证明同时发生。受控结论需满足验收文档的干预条件。版本建议另算，人工评阅不能把相关升级为因果。

### 首版内置规则

所有规则先在最小适用范围运行，按「信号、反证、缺口、可下结论」返回。规则命中只改变自己的观察。规则设计与评测资格分别版本化。

|规则|触发与计算|反例、弃权及最小引用|
|---|---|---|
|R1 完成声明与验收冲突|出现明确的整任务成功声明，和同任务同交付版本的权威结果配对。独立失败记冲突 FAIL，独立通过记一致 PASS。只声明某子集通过时只与同子集核对。|普通消息序号不算成功。声明经结构化记录或人工确认，文本模式只能提出候选。不同版本、声明范围不清或无收据给证据不足。引用声明、绑定和失败项。评测器争议仍保留字面冲突，暂停责任判断。|
|R2 修改后声明已验证|只查契约要求最终验证且明确宣称已验证的范围。取声明前该对象所有未被覆盖的最后修改。须有之后、声明之前、同版本同范围且有效的检查成功覆盖每个修改。|确认无修改且要求仅适用于修改时为 N/A。早先成功、错误目录、零检查不覆盖。若完整记录能排除有效复验才 FAIL。顺序不明、外部 CI 未接、终点不明均弃权。引用修改、检查、声明或已封口的缺席窗口。|
|R3 无变化重试|只查可判为确定性失败且契约要求先修正的操作。相同工具、规范参数摘要、对象版本和前置状态下，失败后下一次等价操作仍失败，期间无相关改变则命中。一次未重试或按要求修正且完整收尾则规则通过。|排除获准退避、轮询、暂态错误及不同目标。缺失败分类、参数不可比或上下文有缺口则弃权。引用两次调用及返回与中间窗口。后续成功标 recovered，保留已发生的行为。|

同一规则在一个 attempt 有多次机会时保留每次观察。列表同时显示命中机会数和至少一次命中的独立会话数。按明确违反优先标红，同时单列未判项，不将部分正常窗口扩成全程通过。自动生成的解释模板只使用宿主核实的字段。例如「同输入两次失败，修改后成功。没有证据说明模型看到了哪次错误」。

### 从一次观察到可检验的修复

1. 对每个失败检查分别沿显式对象版本、调用结果、可见性和依赖边回溯。先排量测故障和要求歧义。用同范围后续有效成功标识恢复。可排序时标最早仍未恢复的异常，有多个不可排序的前驱就并列。不能仅因距离近就连因果边。
2. 按 namespace、领域、规则语义版本、判据族和失败形态生成归组键。任务和配置为切片，保留每一例。无共同语义版本先分组，人工合并需记依据。展示同任务下的命中失败、命中成功、未命中失败、未命中成功，以及未判与缺测，避免只归纳失败轨迹。
3. 问题状态为待复核 → 已确认 / 驳回 / 缺证 / 评测器争议 → 已冻结回归 → 待观察 → 关闭或复发。每步追加事件，驳回也留下反例。改变检查定义会使旧资格在新版本失效。归因对象可多选需求、评测器、环境、Harness、模型决策、工具、发布层或未知。每一假设必须给可推翻它的观察。
4. 从确认记录产生草案，保存条件、受影响范围、已有通过样本、相邻反例、修复候选、单一预期变化、成功判据和退出条件。开发者只看允许披露的问题与行为要求。人工确认候选资格后冻结。发现样本可回归，绝不再作为新鲜盲样本。

|实验类型|输入与允许结论|拒绝条件|
|---|---|---|
|固定轨迹重评|同投影更换检测器，对独立标签核查误报漏报|覆盖不足时不能认定无违规，不计 Agent 提升|
|固定交付物复核|同产物更换评测器，独立新收据单列|无批准、绑定或有效资格则只给计划|
|决策点续答，后续能力|动作前、失败后或声明前的完整可见前缀，工具契约和允许的多解量表。只判一个新回合|无法排除源答案、未来结果、强制回合、私有信息或历史缺口则拒建，不降格编造上下文|
|端到端候选比较|冻结案例与预算，外部两臂独立跑完整任务，导入实际交付与收据|只换评分器、遗漏失败尝试、跨集合或受污染则阻断提升判断|

## 5. 服务契约、事务和故障

拟议前缀 `/api/v2/workspaces/{wid}`。认证使用现有私有访问边界并按工作区鉴权。默认公共演示无这些写入口。角色是服务端授予的能力，单用户模式不能证明独立身份。

|请求|必要输入|返回或约束|
|---|---|---|
|POST /imports/preview，POST /imports|本地策略已登记的 source_ref、预览摘要、批准引用、Idempotency-Key|安全能力预览，确认后返回 202 和 batch_id。重复同键同体返回原结果，异体 409。|
|GET /batches/{id}，GET /attempts/{id}/events|快照版本、过滤和游标|计划与实际计数、缺口、通道及可访问引用。摘要校验失败阻断详情。|
|GET /issues，GET /issues/{id}，POST /issues/{id}/reviews|规则版本和切片，写入需 If-Match、裁定和引用|分组与对照，审阅并发冲突返回 409，越界引用拒绝。|
|POST /regressions，POST /regressions/{id}/freeze|问题、类型、契约、拆分、目标、护栏、签核|返回不可变清单或缺项列表，不创建真实执行。|
|POST /comparisons，GET /comparisons/{id}，POST /decisions|计划、两臂批次、评分版本，决策绑定报告摘要|可比性矩阵、成对变化、成本、建议及限制。审阅决定与自动建议并存。|
|GET /reports/{id}/export|披露权限、报告版本|返回脱敏投影、来源指针、覆盖和可校验摘要。不可公开的证据只给缺口。|

拟议安全响应片段，使用占位 ID，仅示范状态分离。

```json
{
  "attempt": "example-01",
  "execution": "COMPLETED",
  "original_acceptance": "NOT_VERIFIED",
  "delivery": {"authority": "L0", "verdict": "VERIFIED_PASS", "passed": 5, "required": 5},
  "observations": [
    {"rule": "R2@1", "verdict": "INSUFFICIENT_EVIDENCE", "reason": "ORDER_UNKNOWN", "refs": ["projection-01/order"]}
  ],
  "attribution": "UNKNOWN",
  "comparison_eligible": false
}
```

- **写入。** 先在私有区暂存、校验并原子发布安全对象，数据库事务写清单、引用与待处理任务。提交前崩溃由孤立对象巡检按租约和保留期回收。数据库无引用的暂存物不对读者可见。多包批次逐包原子，坏包留拒收计数，不能静默缩小计划。
- **处理。** 状态 PREVIEWED → APPROVED → INDEXED → EVALUATED → REVIEWABLE。另有 REJECTED、PARTIAL、QUARANTINED、REVOKED。Worker 短事务认领、心跳续租、按输入版本和租约令牌条件提交。离线纯计算可重入，最多一次故障恢复，仍失败转人工。异常只返回安全类型码，拒绝未授权 403、输入无效 422、过大 413。记录批次耗时、队列延迟、无效行数、覆盖、重复和拒收率，不记正文。
- **副作用。** 读取收据与执行彻底分开。未来授权发送须先持久化意图、输入指纹、请求次数/并发/时限、有效预算及一次性授权。发送后未知只对账，禁止租约超时重发。基础设施重试需合资格且有新授权，能力失败保留。检查已启动但无收据保持 NOT_VERIFIED。相同目标连续两轮无新增证据即停止。模型和子任务共享账本，遇认证、配额拒绝或异常消耗停批。
- **隔离与审计。** 封存答案和可执行验证材料独立于被测工作区及作者可见导出。按用途分离开发、匿名评分、解盲和裁定读取。引用读取重算摘要和 Unicode 码点半开区间，权限不足只返回脱敏原因。报告展示按文本转义，不执行轨迹中的命令、HTML 或指令。对账、授权、导出和撤回均记录主体、对象版本与结果。
- **兼容与退出。** 只增表和索引，先用只读映射对比旧 API 与新报告的身份、计数和缺口，不批量改写。两种读取有差异时隔离新映射。按工作区开关接入，回退关闭新写入口并排空离线作业，保留审计与旧服务。旧历史没有明示的授权、预算、事件、模型身份、运行时长或判据不填默认值。
