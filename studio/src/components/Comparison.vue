<script setup lang="ts">
import { ref, shallowRef, computed, onMounted } from 'vue'
import {
  ArrowLeftRight,
  Download,
  FileUp,
  ChevronRight,
  FlaskConical,
  Fingerprint,
  TriangleAlert,
} from '@lucide/vue'
import { request } from '@/domain/client'
import {
  sides,
  label,
  seconds,
  signedDelta,
  money,
  check,
  selectPair,
  type Pair,
  type Report,
  type Side,
} from '@/domain/comparison'
const result = shallowRef<Report>(),
  selected = shallowRef<Pair>(),
  busy = ref(false),
  error = ref(''),
  source = ref('history')
const disposition = ref('pending')
const modes = [
  ['history', '两批跟踪'],
  ['first', '首次对照'],
  ['second', '要求复查'],
]
const selectedHistory = computed(
  () => result.value?.tracking?.filter((t) => t.case === selected.value?.case.key) ?? [],
)
const counters = ['rescue', 'regression', 'bothFail', 'bothPass', 'missing']
const pct = (v: number) => (v * 100).toFixed(1)
function display(r: Report, arm: Side) {
  const a = r.arms[arm]
  const count = (k: string) =>
    a.usage[k] == null ? '未知' : a.usage[k].toLocaleString('en-US') + (a.missing[k] ? '（部分）' : '')
  return [
    a.W + ' / ' + a.E,
    a.results + ' / ' + a.P,
    a.start_unknown,
    a.conflicts + ' / ' + a.evaluated_pass_claims,
    a.pending_pass_claims,
    a.claims.UNKNOWN ?? 0,
    seconds(a.ms) + (a.missing.ms ? '（部分）' : ''),
    seconds(a.p50) + ' / ' + seconds(a.p95),
    count('input_tokens'),
    count('cached_input_tokens'),
    count('output_tokens'),
    count('provider_requests'),
    money(a.costs, a.missing.cost),
    money(a.per_success),
  ]
}
const metrics = [
  '通过 / 可判',
  '回执 / 计划',
  '启动未知',
  '冲突 / 已判 PASS 声明',
  '待判 PASS 声明',
  '声明未知',
  '已知耗时',
  'P50 / P95',
  '输入 token',
  '其中缓存',
  '输出 token',
  '供应商请求',
  '累计费用',
  '每次通过费用',
]
const table = computed(() => (result.value ? sides.map((a) => display(result.value!, a)) : []))
async function load(mode: string, file?: File) {
  if (busy.value) return
  error.value = ''
  busy.value = true
  try {
    if (file && file.size > 1_000_000) throw new Error('实验包超过 1 MB。')
    const r = await (file
      ? request<Report>('experiment/compare', '', 'POST', await file.text())
      : request<Report>('experiment/example/' + mode))
    disposition.value = 'pending'
    result.value = r
    selected.value = selectPair(r.pairs)
    source.value = mode
  } catch (e) {
    error.value =
      (e instanceof Error ? e.message : '无法读取。') + (result.value ? ' 仍显示上一份结果。' : '')
  } finally {
    busy.value = false
  }
}
function upload(e: Event) {
  const target = e.target as HTMLInputElement
  const f = target.files?.[0]
  if (f) void load('import', f)
  target.value = ''
}
function exportResult() {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(
    new Blob([JSON.stringify({ ...result.value, operator_review: disposition.value }, null, 2)], {
      type: 'application/json',
    }),
  )
  link.download = 'samescale-' + result.value!.id.slice(0, 12) + '.json'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 3000)
}
onMounted(() => load('history'))
</script>
<template>
  <main class="review" :aria-busy="busy">
    <div class="content">
      <header class="row spread wrap">
        <h1>版本对照</h1>
        <div class="row wrap">
          <label class="btn primary upload"
            ><FileUp />导入评测包<input
              type="file"
              accept="application/json,.json"
              :disabled="busy"
              @change="upload"
          /></label>
          <button class="outline" :disabled="!result || busy" @click="exportResult">
            <Download />导出报告
          </button>
        </div>
      </header>
      <div class="row wrap modes">
        <span class="row muted"><FlaskConical />真实案例</span>
        <div class="row switch">
          <button
            v-for="[id, name] in modes"
            :key="id"
            :aria-pressed="source === id"
            :disabled="busy"
            @click="load(id)"
          >
            {{ name }}
          </button>
        </div>
        <small class="muted push">只读核对 · 不启动 Agent</small>
      </div>
      <p role="alert" class="danger" v-if="error">{{ error }}</p>
      <template v-if="result && selected">
        <section class="scope">
          <div class="row wrap">
            <span class="badge"
              >{{ result.source === 'upload' ? '导入 · 来源未认证 · 仅试算' : '本机实验' }} ·
              CUSTOM</span
            ><code>{{ result.plan.batch }}</code
            ><strong class="push">{{ label(result.decision) }}</strong>
          </div>
          <div class="row wrap factor">
            <ArrowLeftRight /><strong>{{
              result.plan.candidate_cli
                ? result.plan.cli.version + ' → ' + result.plan.candidate_cli.version
                : 'A 基线指令 · B 增加编辑后行为自检'
            }}</strong
            ><span v-if="result.plan.review">两臂均复查公开要求</span>
          </div>
          <div class="row wrap">
            <span v-if="!result.plan.candidate_cli">{{ result.plan.cli.version }}</span><span
              >正式可比 {{ result.eligible }} / {{ result.pairs.length }} 对</span
            ><span
              >通过率差 {{ result.delta === null ? '不可估' : pct(result.delta) + ' 个百分点' }}</span
            >
          </div>
          <p v-if="result.source === 'upload'">
            仅按包内记录试算，未核对原始收据。条件相符 {{ result.simulation.matched }} 对，试算差
            {{
              result.simulation.delta === null ? '不可估' : pct(result.simulation.delta) + ' 个百分点'
            }}。
          </p>
        </section>
        <div class="split">
          <section class="tasks stack">
            <div class="row wrap">
              <h2>任务对照</h2>
              <span class="muted small">{{ result.pairs.length }} 个任务</span>
            </div>
            <div class="row wrap counts">
              <span
                v-for="c in counters"
                :key="c"
                :class="{ danger: c === 'regression' && result.observed[c] }"
                >{{ label(c) }} <b>{{ result.observed[c] ?? 0 }}</b></span
              >
            </div>
            <div class="list">
              <button
                v-for="pair in result.pairs"
                :key="pair.case.key"
                class="task"
                :aria-pressed="pair === selected"
                @click="selected = pair"
              >
                <span
                  ><code>{{ pair.case.key }}</code
                  ><small
                    :class="
                      pair.change === 'bothPass' ? 'good' : pair.change === 'missing' ? 'muted' : 'warn'
                    "
                    >{{ label(pair.change) }} <span v-if="pair.risks.length">· 保护项退步</span></small
                  ></span
                >
                <span class="row"
                  ><span
                    v-for="a in sides"
                    :key="a"
                    class="badge"
                    :class="pair[a].value === null ? 'muted' : pair[a].value ? 'good' : 'danger'"
                    >{{ a }} {{ label(pair[a].status) }}</span
                  ><ChevronRight
                /></span>
              </button>
            </div>
            <article :key="selected.case.key">
              <div class="row spread wrap">
                <code>{{ selected.case.key }}</code><span class="badge warn">{{
                  label(selected.eligibility)
                }}</span>
              </div>
              <p v-if="selected.gaps.length" class="small muted">
                {{ selected.gaps.map(label).join(' · ') }}
              </p>
              <p v-if="selected.risks.length" class="danger small">
                保护项退步 · {{ selected.risks.join(' · ') }}
              </p>
              <p v-if="selected.A.conflict || selected.B.conflict" class="conflict">
                <TriangleAlert />{{
                  sides.filter((a) => selected?.[a].conflict).join('、')
                }}
                自报通过，{{ result.source === 'upload' ? '包内记录失败' : '独立验收失败' }}
              </p>
              <table :aria-label="result.source === 'upload' ? '包内检查' : '独立检查'">
                <thead>
                  <tr>
                    <th>{{ result.source === 'upload' ? '包内检查' : '独立检查' }}</th>
                    <th>原件</th>
                    <th>A</th>
                    <th>B</th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="k in [...Object.keys(selected.case.negative.checks), '@protected']"
                    :key="k"
                  >
                    <td>
                      <code>{{ label(k) }}</code>
                    </td>
                    <td class="muted">
                      {{ k === '@protected' ? '—' : selected.case.negative.checks[k] ? '通过' : '失败' }}
                    </td>
                    <td
                      v-for="a in sides"
                      :key="a"
                      :class="{
                        danger: check(selected[a], k) === '失败',
                        good: check(selected[a], k) === '通过',
                      }"
                    >
                      {{ check(selected[a], k) }}
                    </td>
                  </tr>
                </tbody>
              </table>
              <div v-if="result.tracking" class="tracking">
                <h3>跨批跟踪 · 同臂同检查</h3>
                <p v-if="!selectedHistory.length" class="small muted">未观察到变化或持续失败。</p>
                <div
                  v-for="t in selectedHistory"
                  :key="[t.batch, t.check, t.arm].join('/')"
                  class="row wrap small"
                >
                  <span v-if="result.history!.length > 2">{{ t.batch }}</span><b>{{ t.arm }}</b
                  ><code>{{ label(t.check) }}</code
                  ><strong class="push" :class="t.event === 'recovery' ? 'good' : 'warn'">{{
                    label(t.event)
                  }}</strong>
                </div>
              </div>
              <details v-if="result.probe && selected.case.key === 'repo-python-ledger-transfer/1.0.0'">
                <summary>补充观察 · 重复请求发生了什么</summary>
                <p>
                  两批四份产物均只写入一笔。复用请求号并改变金额时，四份产物均返回原记录，余额没有再次变化。公开要求未明确冲突处理，建议复核验收契约。保留原判。
                </p>
                <code>{{ result.probe }}</code>
              </details>
              <details v-for="a in sides" :key="a">
                <summary>
                  {{ a }} · 声明 {{ selected[a].run?.result?.claim ?? '未知' }} ·
                  {{ seconds(selected[a].run?.result?.ms) }} · 事件与收据
                </summary>
                <template v-if="selected[a].run"
                  ><div class="row wrap strip">
                    <span
                      v-for="e in selected[a].run?.result?.events"
                      :key="e.line"
                      class="badge"
                      :class="e.exit ? 'danger' : e.kind === 'file_change' ? 'good' : 'muted'"
                      >L{{ e.line }} {{ label(e.kind) }} {{ e.exit ?? '' }}</span
                    >
                  </div>
                  <p>
                    最后修改后成功命令行号 ·
                    {{ selected[a].after?.join('、') || '未观察到' }}。顺序不能证明测试覆盖。
                  </p>
                  <p>
                    产物 <code>{{ selected[a].run?.receipt?.artifact ?? '未知' }}</code>
                  </p>
                  <p>
                    验收清单 <code>{{ selected[a].run?.receipt?.manifest ?? '未知' }}</code>
                  </p></template
                >
                <p v-else>无运行意图</p>
              </details>
            </article>
          </section>
          <aside class="stack">
            <h2>质量与开销</h2>
            <table aria-label="质量与开销">
              <thead>
                <tr>
                  <th>本批汇总</th>
                  <th>A</th>
                  <th>B</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(name, i) in metrics" :key="name">
                  <td>{{ name }}</td>
                  <td v-for="(column, j) in table" :key="j">{{ column[i] }}</td>
                </tr>
              </tbody>
            </table>
            <p class="muted small">
              B − A · 耗时 {{ signedDelta(result.workload_delta.ms, true) }} · 输入
              {{ signedDelta(result.workload_delta.input_tokens) }} · 输出
              {{ signedDelta(result.workload_delta.output_tokens) }} token · 费用差
              {{ money(result.cost_delta_micros) }}。未判任务按最好与最坏情况计，计划通过率差范围为
              {{ pct(result.bounds[0]) }} 至 {{ pct(result.bounds[1]) }} 个百分点。
            </p>
            <template v-if="result.history"
              ><h3>各批通过 / 可判</h3>
              <div class="row wrap" v-for="h in result.history" :key="h.id">
                <code>{{ h.batch }}</code><span class="push"
                  >A {{ h.arms.A.W }}/{{ h.arms.A.E }} · B {{ h.arms.B.W }}/{{ h.arms.B.E }}</span
                >
              </div></template
            >
            <details v-if="result.prior_cli">
              <summary>历史 CLI 对照 · 不可比</summary>
              <p>
                另一次任务有三次 CLI 失败。改用默认路由后完成一次，三张 5/5
                收据绑定同一产物。缺少可配对结果。
              </p>
              <p v-for="r in result.prior_cli.attempts" :key="r.source">
                <code>{{ r.source }}</code> · {{ r.state === 'COMPLETED' ? '回合完成' : '运行失败' }} ·
                {{ r.elapsed_seconds }} s
              </p>
            </details>
            <label class="stack"
              >评审记录 · 随报告导出<select v-model="disposition">
                <option value="pending">尚未裁定</option>
                <option value="keep">保留基线</option>
                <option value="contract">复核任务与验收契约</option>
                <option value="repeat">需要独立样本</option>
              </select></label
            >
            <details>
              <summary><Fingerprint /> 计划与证据来源</summary>
              <p>
                计划 <code>{{ result.pin }}</code>
              </p>
              <p>
                当前实验包 <code>{{ result.id }}</code>
              </p>
              <p>
                P2 声明冲突来源集 <code>{{ result.plan.suite }}</code>
              </p>
              <p>关联 {{ result.plan.origins.length }} 条历史命中，仅用于提出假设。新任务另行选择。</p>
            </details>
            <p class="muted small">
              任务已曝光。摘要只能核对一致性，无法证明来源或因果。{{
                result.plan.parent && !result.history ? '缺少上一批，请导入 history.json 查看跟踪。' : ''
              }}
            </p>
          </aside>
        </div>
      </template>
    </div>
  </main>
</template>
<style scoped>
.review {
  overflow: auto;
  min-height: 0;
  flex: 1;
}
.content {
  padding: 26px var(--gutter) 56px;
  max-width: 1500px;
  margin: auto;
  display: grid;
  gap: 18px;
  grid-template-columns: minmax(0, 1fr);
  overflow-wrap: anywhere;
}
.wrap {
  flex-wrap: wrap;
}
.upload {
  position: relative;
  overflow: hidden;
}
.upload input {
  position: absolute;
  inset: 0;
  height: 100%;
  opacity: 0;
  cursor: pointer;
}
.upload:focus-within {
  outline: 2px solid var(--focus);
}
.switch {
  padding: 3px;
  background: var(--surface);
  gap: 3px;
  border-radius: 8px;
  border: 1px solid var(--line);
}
.switch button {
  font-size: 12px;
  min-height: 27px;
}
.switch [aria-pressed='true'] {
  color: var(--primary);
  background: var(--paper);
  box-shadow: 0 1px 3px #15245c20;
}
.scope {
  background: var(--scope);
  padding: 16px 20px;
  color: #c1cbe3;
  border-radius: 9px;
  font-size: 12px;
  display: grid;
  gap: 9px;
}
.scope strong {
  color: white;
}
.scope .row {
  gap: 6px 16px;
}
.factor {
  font-size: 15px;
}
.factor span {
  font-size: 12px;
}
.split {
  display: grid;
  grid-template-columns: minmax(0, 1.55fr) minmax(336px, 1fr);
  gap: 28px;
}
.counts {
  font-size: 12px;
  color: var(--muted);
  gap: 14px;
}
.counts b {
  color: var(--ink);
}
.list {
  display: grid;
  gap: 4px;
}
.task {
  text-align: left;
  padding: 11px;
  justify-content: space-between;
  white-space: normal;
  flex-wrap: wrap;
  border: 1px solid var(--line);
  min-width: 0;
}
.task small {
  display: block;
  margin-top: 3px;
}
.task[aria-pressed='true'] {
  background: var(--selected);
  border-color: var(--primary);
}
.task .row {
  margin-left: auto;
}
.good {
  color: var(--edit);
}
.warn {
  color: var(--warn);
}
.danger {
  color: var(--danger);
}
article,
.tracking {
  display: grid;
  gap: 10px;
  grid-template-columns: minmax(0, 1fr);
}
article {
  padding-top: 8px;
}
.conflict {
  display: flex;
  align-items: center;
  color: var(--danger);
  background: color-mix(in srgb, var(--danger) 6%, transparent);
  padding: 9px 11px;
  gap: 8px;
  border-radius: 5px;
}
table {
  width: 100%;
  border-collapse: collapse;
  table-layout: fixed;
  font-size: 12.5px;
  font-variant-numeric: tabular-nums;
}
td,
th {
  border-bottom: 1px solid var(--line);
  text-align: right;
  padding: 7px 5px;
}
th {
  color: var(--muted);
  font-weight: 500;
  background: var(--surface);
}
td:first-child,
th:first-child {
  text-align: left;
  width: 49%;
}
aside td:first-child,
aside th:first-child {
  width: 43%;
}
aside tbody tr:nth-child(1) {
  font-weight: 650;
  color: var(--ink);
}
aside tbody tr:nth-child(7),
aside tbody tr:nth-child(9) {
  border-top: 2px solid var(--line);
}
details {
  font-size: 12px;
  color: var(--muted);
}
summary {
  cursor: pointer;
  color: var(--text);
  font-weight: 550;
  padding: 6px 0;
}
summary svg {
  vertical-align: middle;
}
details p,
.strip {
  margin: 7px 0;
}
.tracking {
  border-left: 2px solid var(--primary);
  padding: 6px 12px;
}
.tracking .row {
  max-width: 420px;
}
@media (max-width: 1130px) {
  .split {
    grid-template-columns: minmax(0, 1fr);
  }
  .content {
    max-width: 850px;
  }
}
@media (max-width: 600px) {
  .content {
    padding: 18px 14px 44px;
    gap: 14px;
  }
  .scope {
    padding: 13px;
  }
  .modes .push,
  .scope .push {
    margin-left: 0;
  }
  .switch button {
    padding: 0 7px;
  }
  .task .row {
    margin-left: 0;
  }
  .counts {
    gap: 8px;
  }
  .task {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
  }
  .task svg {
    margin-left: auto;
  }
  .task .badge,
  td,
  th,
  td code {
    font-size: 11.5px;
  }
  td,
  th {
    padding: 7px 3px;
  }
}
</style>
