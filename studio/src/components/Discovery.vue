<script setup lang="ts">
import { computed, ref, shallowRef, onMounted } from 'vue'
import {
  ArrowUpRight,
  Check,
  ChevronRight,
  CircleAlert,
  FileCheck2,
  Fingerprint,
  GitBranch,
  Layers,
  LockKeyhole,
  Plus,
  RefreshCw,
  Download,
  ScanLine,
  Terminal,
} from '@lucide/vue'
import Modal from '@/design/Modal.vue'
import { label, short } from '@/domain/trace'
import { request } from '@/domain/client'
import {
  categories,
  decisions,
  eligible,
  exportSuite,
  latest,
  statusNames,
  type Board,
  type Suite,
  type Status,
  type Run,
  type Group,
} from '@/domain/discovery'
const props = defineProps<{ token: string; initialArea: string; initialGroup: string }>()
const emit = defineEmits<{ evidence: [area: string, group: string, key: string, n: number] }>()
const area = ref(props.token ? props.initialArea : 'archive')
const board = shallowRef<Board>(),
  groupId = ref(props.initialGroup),
  filter = ref<Status>('hit')
const busy = ref(false),
  error = ref(''),
  category = ref(''),
  edit = ref<Run>(),
  tag = ref('unknown')
const pack = shallowRef<Suite>(),
  frozen = ref(false),
  picked = ref<string[]>([])
const group = computed(() => board.value?.groups.find((g) => g.id === groupId.value))
const rows = computed(() => group.value?.rows.filter((r) => r.state === filter.value) ?? [])
const approved = computed(() => eligible(group.value?.rows ?? [], category.value))
const canDraft = computed(() => approved.value.some((r) => r.state === 'hit'))
const actions: Record<string, string> = {
  reject: '驳回',
  missing: '缺证',
  dispute: '有争议',
  reset: '重置',
}
const states: Status[] = ['hit', 'clear', 'unknown']
const ruleTitle: Record<string, string> = { claim: '自报通过与验收冲突', command: '命令执行失败' }
const scope = (g: Group) =>
  g.rule === 'claim'
    ? '历史报告 · ' + short(g.scope[4])
    : g.scope[3] === 'stream'
      ? '执行轨迹'
      : label(g.scope[3])
const name = (r: Run) =>
  r.row
    ? '报告第 ' + r.row + ' 行'
    : (r.key === 'lecture' ? 'LectureLens' : label(r.format)) + ' · ' + short(r.report)
const refName = (r: Run, n: number) => (r.row ? '行 ' + n : (r.format === 'normalized' ? '#' : 'L') + n)
function choose(g: Group) {
  groupId.value = g.id
  filter.value = g.hits ? 'hit' : g.unknown ? 'unknown' : 'clear'
  category.value = ''
}
async function perform(fn: () => Promise<void>) {
  if (busy.value) return
  error.value = ''
  busy.value = true
  try {
    await fn()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '本机请求失败'
  } finally {
    busy.value = false
  }
}
function api<T>(suffix = '', body?: object) {
  return request<T>(
    'issues/' + area.value + suffix,
    area.value === 'private' ? props.token : '',
    body ? 'POST' : 'GET',
    body ? JSON.stringify(body) : undefined,
  )
}
function load(next: string) {
  return perform(async () => {
    board.value = undefined
    area.value = next
    const b = await api<Board>()
    board.value = b
    if (b.groups.length) choose(b.groups.find((g) => g.id === groupId.value) ?? b.groups[0])
  })
}
function selectSuite(e: Event) {
  const el = e.target as HTMLSelectElement
  if (el.value) reopen(el.value)
  el.value = ''
}
function locate(r: Run) {
  filter.value = r.state
  review(r)
}
function review(r: Run) {
  tag.value = latest(r)?.category ?? 'unknown'
  edit.value = r
}
function decide(state: string) {
  const r = edit.value!
  void perform(async () => {
    board.value = await api<Board>('/review', {
      group: groupId.value,
      report: r.report,
      previous: latest(r)?.seq ?? 0,
      state,
      category: tag.value,
    })
    edit.value = undefined
  })
}
function proposal() {
  return { group: groupId.value, snapshot: board.value!.snapshot, reports: picked.value }
}
function draft() {
  picked.value = approved.value.map((r) => r.report)
  void perform(async () => {
    pack.value = await api<Suite>('/draft', proposal())
    frozen.value = false
  })
}
function freeze() {
  void perform(async () => {
    pack.value = await api<Suite>('/freeze', { ...proposal(), approval: pack.value!.id })
    frozen.value = true
    board.value = await api<Board>()
  })
}
function reopen(id: string) {
  void perform(async () => {
    pack.value = await api<Suite>('/suite/' + id)
    frozen.value = true
  })
}
function close() {
  if (!busy.value) {
    edit.value = undefined
    pack.value = undefined
    error.value = ''
  }
}
function go(r: Run, n = 0) {
  emit('evidence', area.value, groupId.value, r.key, n)
}
onMounted(() => load(area.value))
</script>
<template>
  <main :aria-busy="busy">
    <header class="row">
      <h1>跨运行发现</h1>
      <div class="row push tabs">
        <button :aria-pressed="area === 'archive'" :disabled="busy" @click="load('archive')">
          历史样本</button
        ><button
          v-if="token"
          :disabled="busy"
          :aria-pressed="area === 'private'"
          @click="load('private')"
        >
          报告库
        </button>
      </div>
      <button
        aria-label="刷新发现"
        title="刷新发现"
        class="outline icon"
        :disabled="busy"
        @click="load(area)"
      >
        <RefreshCw />
      </button>
    </header>
    <p v-if="error && !edit && !pack" role="alert" class="danger">{{ error }}</p>
    <template v-if="board">
      <p class="muted subtitle">
        {{ board.total }} 份记录 · {{ board.excluded.length }} 份排除 ·
        {{ area === 'archive' ? '演练记录随服务停止清空' : '仅含已批准的本机报告'
        }}<span v-if="!token"> · 解锁报告库可分析自己的轨迹</span>
      </p>
      <details v-if="board.excluded.length">
        <summary>排除明细</summary>
        <p v-for="x in board.excluded" :key="x.key">
          {{ short(x.key) }} · {{ x.reason === 'duplicate' ? '重复来源' : '不支持的证据类型或版本' }}
        </p>
      </details>
      <select
        v-if="board.suites.length"
        class="compact"
        aria-label="打开冻结评测集"
        @change="selectSuite"
      >
        <option value="">冻结评测集 · {{ board.suites.length }}</option>
        <option v-for="s in board.suites" :key="s.id" :value="s.id">
          {{ ruleTitle[s.rule] }} · {{ short(s.id) }}
        </option>
      </select>
      <div class="layout">
        <aside>
          <h3 class="row">
            <ScanLine />问题队列 <span class="push muted">{{ board.groups.length }}</span>
          </h3>
          <button
            v-for="g in board.groups"
            :key="g.id"
            class="issue"
            :aria-pressed="groupId === g.id"
            @click="choose(g)"
          >
            <span class="row"
              ><component :is="g.rule === 'claim' ? FileCheck2 : Terminal" />{{ g.title }}</span
            >
            <small>{{ scope(g) }} · {{ g.hits }} / {{ g.rows.length }} 命中</small>
          </button>
          <p v-if="!board.groups.length" class="muted">先导入并批准保存轨迹，再刷新发现。</p>
          <h3 class="row suites">
            <Layers />冻结评测集 <span class="push muted">{{ board.suites.length }}</span>
          </h3>
          <button class="issue" v-for="s in board.suites" :key="s.id" @click="reopen(s.id)">
            <span class="row"><LockKeyhole />{{ ruleTitle[s.rule] }}</span
            ><small>{{ short(s.id) }} · {{ s.count }} 例</small>
          </button>
          <p v-if="!board.suites.length" class="muted small">复核一条命中记录后，生成首份回归草案。</p>
        </aside>
        <section v-if="group">
          <div class="summary">
            <div class="row">
              <span class="small">{{ scope(group) }} · {{ label(group.scope[2]) }}</span
              ><code class="push">{{ board.revision }}</code>
            </div>
            <h2>{{ group.title }}</h2>
            <div class="bars">
              <button
                v-for="r in group.rows"
                :key="r.key"
                :class="r.state"
                :title="name(r) + ' · ' + statusNames[r.state]"
                :aria-label="'定位' + name(r)"
                @click="locate(r)"
              ></button>
            </div>
            <div class="row legend">
              <span><i class="hit" />{{ group.hits }} 命中</span
              ><span><i class="clear" />{{ group.rows.length - group.hits - group.unknown }} 对照</span
              ><span><i class="unknown" />{{ group.unknown }} 未判</span
              ><span class="push">{{ group.count }} 次信号</span>
            </div>
          </div>
          <div class="analysis">
            <div>
              <h3>判断依据</h3>
              <p>
                {{
                  group.rule === 'claim'
                    ? '自报 PASS 与有检查数的验收失败同时出现。未运行或缺少检查数时保持未判。'
                    : group.rule === 'command'
                      ? '按实际命令失败记录归组。后续同命令成功保留在原例，无法由此判断交付。'
                      : group.rule === 'retry'
                        ? '同一命令再次失败，需排除合法退避。此信号仅供复核。'
                        : '检查有失败、零收集或后续修改。需复核声明范围，仅供提示。'
                }}
              </p>
              <small class="muted">{{
                group.rule === 'claim'
                  ? '历史记载与声明共用判据，不代表预测力。'
                  : '同一运行只计一次命中，信号数可多于运行数。'
              }}</small>
            </div>
            <table>
              <caption>
                {{
                  group.rule === 'claim' ? '记载验收' : '独立验收'
                }}
              </caption>
              <thead>
                <tr>
                  <th>检测</th>
                  <th>失败</th>
                  <th>通过</th>
                  <th>未知</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="s in states" :key="s">
                  <th>{{ statusNames[s] }}</th>
                  <td
                    v-for="v in ['FAIL', 'PASS', 'UNKNOWN']"
                    :key="v"
                    :class="{ danger: s === 'hit' && group.matrix[s][v] }"
                  >
                    {{ group.matrix[s][v] }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <details v-if="group.patterns.length" class="patterns" :open="group.hits > 1">
            <summary>按操作与退出码查看 · {{ group.patterns.length }} 种形态</summary>
            <div v-for="p in group.patterns" :key="p.action + p.exit" class="row wrap">
              <strong>{{ label(p.action) }}</strong><code>exit {{ p.exit }}</code>
              <small
                >{{ Object.keys(p.runs).length }} 份 · {{ p.count }} 次 · {{ p.recovered }} 次恢复</small
              >
              <button
                v-for="r in group.rows.filter((x) => p.runs[x.key])"
                :key="r.key"
                class="ref"
                :title="name(r)"
                @click="go(r, p.runs[r.key][0])"
              >
                {{ short(r.report) }} / {{ refName(r, p.runs[r.key][0]) }}
              </button>
            </div>
          </details>
          <div class="row filters">
            <button v-for="s in states" :key="s" :aria-pressed="filter === s" @click="filter = s">
              {{ statusNames[s] }} <code>{{ group.rows.filter((x) => x.state === s).length }}</code>
            </button>
          </div>
          <div class="list">
            <article v-for="r in rows" :key="r.report">
              <div>
                <button class="link" @click="go(r, r.refs[0])">{{ name(r) }}<ArrowUpRight /></button>
                <p class="small muted" v-if="r.row">
                  自报 {{ r.details.claim }} · 验收 {{ r.details.verifier }} ·
                  {{ r.details.required ? r.details.passed + ' / ' + r.details.required : '无检查数' }}
                </p>
                <div v-else class="row links">
                  <button class="ref" v-for="n in r.refs.slice(0, 5)" :key="n" @click="go(r, n)">
                    {{ refName(r, n) }}</button><small v-if="r.refs.length > 5"
                    >另 {{ r.refs.length - 5 }} 条</small
                  ><small v-if="r.recoveries.length" class="edit">{{ r.recoveries.length }} 次恢复</small
                  ><small v-if="r.gaps.length" class="warn">证据有限</small>
                </div>
              </div>
              <button class="outline" @click="review(r)">
                {{ decisions[latest(r)?.state ?? ''] ?? '复核' }}<ChevronRight />
              </button>
            </article>
            <p class="empty" v-if="!rows.length">该分类下没有记录</p>
          </div>
          <footer class="row" v-if="ruleTitle[group.rule]">
            <GitBranch /><select v-model="category" aria-label="评测集分类">
              <option value="">合并全部分类</option>
              <option v-for="(name, id) in categories" :key="id" :value="id">{{ name }}</option>
            </select>
            <span class="muted small">{{ approved.length }} 份已选</span>
            <button class="primary push" :disabled="busy || !canDraft" @click="draft">
              <Plus />生成草案
            </button>
          </footer>
        </section>
      </div>
    </template>
    <p v-else-if="busy" class="empty" role="status">正在核对来源…</p>
    <Modal v-if="edit" title="复核证据" @close="close">
      <div>
        <h3>{{ name(edit) }} · {{ statusNames[edit.state] }}</h3>
        <p v-if="edit.row">
          自报 {{ edit.details.claim }} · 验收 {{ edit.details.verifier }} ·
          {{ edit.details.required ? edit.details.passed + ' / ' + edit.details.required : '无检查数' }}
        </p>
        <p v-else>
          {{ edit.refs.length }} 条引用 · 同命令恢复 {{ edit.recoveries.length }} 次 · 独立验收
          {{ edit.outcome }}
        </p>
        <p class="small muted">来源 {{ short(edit.source) }} · 报告 {{ short(edit.report) }}</p>
      </div>
      <button class="outline" @click="go(edit, edit.refs[0])">打开原始证据<ArrowUpRight /></button>
      <label
        >复核分类 · 仅用于拆分草案<select v-model="tag">
          <option v-for="(v, k) in categories" :key="k" :value="k">{{ v }}</option>
        </select></label
      >
      <div v-if="edit.history.length" class="history">
        <p v-for="d in edit.history" :key="d.seq">
          <code>#{{ d.seq }}</code
          >　{{ decisions[d.state] }} · {{ categories[d.category] }}
        </p>
      </div>
      <p class="small muted">裁定会追加到历史。确认只表示选作回归样例，不改变原始验收。</p>
      <div class="row wrap">
        <button
          v-for="s in ['reject', 'missing', 'dispute', 'reset']"
          :key="s"
          class="outline"
          :disabled="busy"
          @click="decide(s)"
        >
          {{ actions[s] }}
        </button>
      </div>
      <button
        v-if="edit.state !== 'unknown' || ruleTitle[group?.rule ?? '']"
        class="primary"
        :disabled="busy"
        @click="
          decide(edit.state === 'hit' ? 'confirm' : edit.state === 'unknown' ? 'abstain' : 'control')
        "
      >
        <Check />{{
          edit.state === 'hit' ? '确认命中' : edit.state === 'unknown' ? '选为未判控制' : '选为对照'
        }}
      </button>
      <p class="danger" role="alert" v-if="error">{{ error }}</p>
    </Modal>
    <Modal v-if="pack" :title="frozen ? '已冻结评测集' : '回归草案'" @close="close">
      <div>
        <h3>{{ ruleTitle[pack.rule] }} · {{ pack.cases.length }} 例</h3>
        <p>逐例核对检测状态和全部引用，任一不符即回归失败。所有样例均已曝光。</p>
      </div>
      <div class="history">
        <div v-for="c in pack.cases" :key="c.id" class="row case">
          <CircleAlert v-if="c.expected.state === 'hit'" class="danger" /><Check
            v-else-if="c.expected.state === 'clear'"
            class="edit"
          /><span v-else>?</span> {{ c.synthetic ? '合成控制' : short(c.report) }} ·
          {{ statusNames[c.expected.state] }}
          <code class="push">{{ c.expected.refs.slice(0, 4).join(' · ') }}</code>
        </div>
      </div>
      <small class="muted"
        >仅重评固定记录，无法据此认定 Agent 改进。{{
          area === 'archive' ? '停止服务前请下载。' : '原报告过期或删除将撤回本库关联集。'
        }}</small
      >
      <div class="stack">
        <strong class="row"><Fingerprint />版本摘要 · SHA-256</strong
        ><code class="pin">{{ pack.id }}</code>
      </div>
      <template v-if="frozen"
        ><p class="small">请单独保管完整集和摘要。给检测器只提供输入包。</p>
        <p v-if="pack.rule === 'claim'" class="small muted">
          要验证新 Agent，请下载完整集，使用本机 samescale-trial freeze 另选授权任务。生成 batch.json
          后可在「版本对照」导入。
        </p>
        <div class="row wrap">
          <button class="outline" @click="exportSuite(pack, true)"><Download />仅导出输入</button
          ><button class="primary push" @click="exportSuite(pack, false)"><Download />下载完整集</button>
        </div></template
      >
      <button v-else class="primary" :disabled="busy" @click="freeze"><LockKeyhole />确认冻结</button>
      <p class="danger" role="alert" v-if="error">{{ error }}</p>
    </Modal>
  </main>
</template>
<style scoped>
main {
  overflow: auto;
  padding: 24px var(--gutter) 48px;
  flex: 1;
  min-width: 0;
}
.subtitle {
  margin: 7px 0 24px;
}
.row {
  gap: 8px;
}
.tabs {
  background: var(--subtle);
  padding: 3px;
  border-radius: 9px;
  gap: 2px;
}
.tabs button {
  min-height: 28px;
  font-size: 12px;
}
.tabs [aria-pressed='true'] {
  background: var(--paper);
  box-shadow: 0 1px 3px #1112;
  color: var(--ink);
}
.layout {
  display: grid;
  grid-template-columns: minmax(212px, 24%) minmax(0, 1fr);
  gap: 26px;
}
aside {
  border-right: 1px solid var(--line);
  padding-right: 16px;
}
aside h3 {
  margin-bottom: 12px;
}
aside .suites {
  margin-top: 24px;
  padding-top: 20px;
  border-top: 1px solid var(--line);
}
.issue {
  width: 100%;
  text-align: left;
  display: grid;
  justify-content: stretch;
  gap: 4px;
  padding: 12px;
  white-space: normal;
  margin-bottom: 4px;
}
.issue small {
  color: var(--muted);
  margin-left: 24px;
}
.issue[aria-pressed='true'] {
  color: var(--primary);
  background: var(--selected);
}
.summary {
  border-radius: 10px;
  padding: 18px 22px;
  background: var(--scope);
  color: var(--ruler);
}
.summary h2 {
  color: white;
  font-size: 20px;
  margin: 5px 0 18px;
}
.bars {
  display: flex;
  gap: 3px;
}
.bars button,
.legend i {
  display: inline-block;
  min-height: 0;
  border-radius: 3px;
  padding: 0;
}
.bars button {
  flex: 1;
  height: 32px;
  min-width: 1px;
}
.hit {
  background: repeating-linear-gradient(-45deg, #ff886e, #ff886e 3px, #df654e 3px, #df654e 5px);
}
.clear {
  background: #80a3ff;
}
.unknown {
  background: #475575;
}
.bars button:hover,
.bars button:focus-visible {
  outline: 2px solid white;
}
.legend {
  font-size: 12px;
  margin-top: 12px;
  flex-wrap: wrap;
}
.legend i {
  width: 10px;
  height: 10px;
  margin-right: 6px;
}
.legend span {
  display: flex;
  align-items: center;
}
.analysis {
  display: grid;
  grid-template-columns: 1fr minmax(210px, 35%);
  gap: 30px;
  padding: 22px 0;
  align-items: center;
}
.analysis p {
  margin: 6px 0;
}
table {
  border-collapse: collapse;
  font-size: 12px;
  text-align: center;
  font-variant-numeric: tabular-nums;
}
caption {
  text-align: left;
  color: var(--ink);
  font-weight: 580;
}
th {
  font-weight: 500;
  color: var(--muted);
}
th:first-child {
  text-align: left;
}
td,
th {
  padding: 4px;
  border-bottom: 1px solid var(--line);
}
.filters {
  border-bottom: 1px solid var(--line);
}
.filters button {
  border-radius: 0;
  border-bottom: 2px solid transparent;
  min-height: 42px;
}
.filters button[aria-pressed='true'] {
  color: var(--primary);
  border-color: currentColor;
}
.list {
  min-height: 100px;
  max-height: 360px;
  overflow: auto;
}
article {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 13px 4px;
  border-bottom: 1px solid var(--line);
}
article:hover {
  background: var(--surface);
}
article .link {
  white-space: normal;
  text-align: left;
}
article .outline {
  font-size: 12px;
}
.links,
.wrap,
footer {
  flex-wrap: wrap;
}
.links {
  margin-top: 6px;
  gap: 5px;
}
footer {
  padding-top: 18px;
}
footer select {
  width: auto;
  font-size: 13px;
}
.pin {
  overflow-wrap: anywhere;
  user-select: all;
  background: var(--surface);
  padding: 10px;
  border-radius: 6px;
}
.history {
  max-height: 180px;
  overflow: auto;
}
.case {
  padding: 9px 0;
  border-bottom: 1px solid var(--line);
}
@media (max-width: 1150px) {
  .layout {
    gap: 16px;
  }
  .analysis {
    gap: 15px;
  }
  .issue {
    padding: 9px 6px;
  }
}
@media (max-width: 820px) {
  .layout,
  .analysis {
    grid-template-columns: minmax(0, 1fr);
  }
  aside {
    display: flex;
    overflow: auto;
    gap: 6px;
    padding: 0 0 8px;
    border: 0;
    align-items: center;
  }
  aside h3,
  aside p {
    display: none;
  }
  .issue {
    width: auto;
    white-space: nowrap;
    flex: none;
    border: 1px solid var(--line);
    padding: 8px 12px;
  }
  .subtitle {
    margin-bottom: 14px;
  }
  .analysis {
    padding: 16px 0;
  }
  .summary {
    padding: 14px;
  }
  .bars {
    gap: 2px;
    flex-wrap: wrap;
  }
  .bars button {
    min-width: 5px;
  }
  .summary h2 {
    font-size: 18px;
  }
  .legend {
    gap: 7px;
  }
  .filters {
    gap: 0;
  }
  footer > svg {
    display: none;
  }
  footer .primary {
    flex: auto;
  }
  header {
    flex-wrap: wrap;
  }
  h1 {
    font-size: 19px;
  }
  .tabs button {
    padding: 0 6px;
  }
}
.patterns {
  padding: 12px;
  background: var(--surface);
  border-radius: 8px;
  margin-bottom: 12px;
}
.patterns summary {
  cursor: pointer;
  color: var(--primary);
  font-weight: 550;
}
.patterns .row {
  margin-top: 10px;
}
.compact {
  display: none;
}
@media (max-width: 820px) {
  .compact {
    display: block;
    margin-bottom: 12px;
  }
  aside .suites ~ button {
    display: none;
  }
  aside p:not(.small) {
    display: block;
  }
}
</style>
