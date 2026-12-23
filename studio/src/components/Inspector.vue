<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  CircleX,
  FilePenLine,
  Terminal,
  MessageSquare,
  Box,
  ArrowRight,
  ShieldCheck,
  ScanSearch,
  MoveRight,
  ListTree,
  ChevronRight,
  CornerDownRight,
  CircleHelp,
  Search,
} from '@lucide/vue'
import {
  type TraceData,
  commandId,
  type Observation,
  eventLabel,
  classify,
  label,
  stateLabel,
  lineLabel,
  isMessage,
  isFailure,
  refs,
} from '@/domain/trace'
const props = defineProps<{ report: TraceData; line: number }>()
const emit = defineEmits<{ select: [n: number]; source: []; related: [op: number] }>()
const details = ref<HTMLElement>()
const index = computed(() => new Map(props.report.events.map((e) => [e.line, e])))
const event = computed(() => index.value.get(props.line))
const pair = computed(() => index.value.get(event.value?.pair ?? 0))
function chainState(n: number) {
  const e = index.value.get(n)
  return e?.kind === 'edit' ? '修改' : e ? stateLabel(e) : ''
}
const tab = ref(props.line ? 'event' : 'diagnosis')
const linked = computed(() =>
  props.report.observations.filter(
    (o) => refs(o).includes(props.line) || (pair.value && refs(o).includes(pair.value.line)),
  ),
)
const failures = computed(() =>
  props.report.order === 'source' ? props.report.events.filter(isFailure) : [],
)
const nearby = computed(() => {
  const pos = failures.value.findIndex((e) => e.line >= props.line)
  const start = Math.max(
    0,
    Math.min((pos < 0 ? failures.value.length : pos) - 2, failures.value.length - 5),
  )
  return failures.value.slice(start, start + 5)
})
const limit = ref(16)
const rules = computed(() => props.report.observations.slice(0, limit.value))
const detailRef = (n: number) => lineLabel(props.report, n)
const verdict = (o: Observation) => (o.recovered ? '命令已恢复' : label(o.verdict))
const recovery = computed(() => linked.value.find((o) => o.rule === 'R3' && o.recovered))
const outcome = computed(() =>
  event.value?.state === 'started' && pair.value ? pair.value : event.value,
)
const reason = computed(() => {
  const e = outcome.value
  if (!e) return ''
  if (e.state === 'started' && !e.pair) return '没有找到这次调用的结果，无法判断执行状态。'
  if (e.channel === 'returned')
    return '这是模型收到的返回记录。单独的返回记录无法证明工具的实际执行结果。'
  if (e.hint) return '输出中识别到「' + label(e.hint) + '」线索，仍需在本机核对原始输出。'
  if (
    e.kind === 'command' &&
    e.state === 'failed' &&
    linked.value.some((o) => o.reason === 'recovery_unknown') &&
    !recovery.value
  )
    return '未确认同一命令后续成功。其他命令的成功无法证明这次失败已恢复。'
  if (e.kind === 'command' && e.state === 'ok')
    return '命令执行成功。核对测试范围和收集数后，再判断是否满足交付要求。'
  if (e.kind === 'edit') return '修改记录只说明文件操作，需结合后续检查判断交付状态。'
  if (e.claim) return '识别到声明候选，请核对声明范围、版本与独立验收凭据。'
  return ''
})
function inspect() {
  tab.value = props.line ? 'event' : 'diagnosis'
  if (details.value) details.value.scrollTop = 0
}
watch(tab, () => {
  if (details.value) details.value.scrollTop = 0
})
defineExpose({ inspect })
</script>
<template>
  <section class="inspector">
    <div class="tabs row">
      <button v-if="event" :aria-pressed="tab === 'event'" @click="tab = 'event'">
        <ListTree />事件详情
      </button>
      <button :aria-pressed="tab === 'diagnosis'" @click="tab = 'diagnosis'">
        <ScanSearch />运行诊断
      </button>
      <button class="icon push" aria-label="证据来源" title="证据来源" @click="emit('source')">
        <CircleHelp />
      </button>
    </div>
    <div ref="details" class="body">
      <template v-if="event && tab === 'event'">
        <div class="title row">
          <span class="tile" :class="classify(event)"
            ><component
              :is="
                isFailure(event)
                  ? CircleX
                  : event.kind === 'edit'
                    ? FilePenLine
                    : isMessage(event)
                      ? MessageSquare
                      : event.kind === 'command'
                        ? Terminal
                        : Box
              "
          /></span>
          <div>
            <h2>
              {{ eventLabel(event) }}<span v-if="isFailure(event)"> · {{ stateLabel(event) }}</span>
            </h2>
            <span class="muted small"
              >{{ event.channel === 'hook' ? 'Hook' : label(event.channel) }} ·
              {{ event.turn ? '回合 ' + event.turn : '无回合编号' }}</span
            >
          </div>
          <code class="push muted">{{ detailRef(event.line) }}</code>
        </div>
        <dl>
          <dt>事件状态</dt>
          <dd :class="classify(event)">{{ stateLabel(event) }}</dd>
          <template v-if="event.exit !== undefined"
            ><dt>退出码</dt>
            <dd>
              <code :class="event.exit ? 'danger' : ''">{{ event.exit }}</code>
            </dd></template
          >
          <template v-if="event.op"
            ><dt>命令标识</dt>
            <dd>
              <button class="related" @click="emit('related', event.op)" title="查看同一命令的所有记录">
                <code>{{ commandId(event.op) }}</code><Search />
              </button></dd
          ></template>
          <template v-if="event.hint"
            ><dt>输出线索</dt>
            <dd>{{ label(event.hint) }}</dd></template
          >
          <template v-if="event.claim"
            ><dt>声明识别</dt>
            <dd>{{ label(event.claim) }}</dd></template
          >
          <template v-if="event.files !== undefined"
            ><dt>涉及文件</dt>
            <dd>{{ event.files }}</dd></template
          >
          <template v-for="(value, name) in event.tokens" :key="name"
            ><dt>{{ label(String(name)) }}</dt>
            <dd>{{ value }}</dd></template
          >
          <template v-if="pair"
            ><dt>调用配对</dt>
            <dd class="row">
              <button class="ref" @click="emit('select', pair.line)">
                <CornerDownRight />{{ detailRef(pair.line) }} · {{ stateLabel(pair) }}
              </button>
            </dd></template
          >
        </dl>
        <div class="explain" v-if="reason || linked.length">
          <h3 class="row">
            <ScanSearch />{{ linked.some((o) => o.rule === 'R3') ? '失败与恢复' : '证据解读' }}
          </h3>
          <p v-if="reason">{{ reason }}</p>
          <template v-for="o in linked.slice(0, 5)" :key="o.rule + o.refs">
            <div class="chain row" v-if="refs(o).length > 1">
              <template v-for="(n, i) in refs(o)" :key="n">
                <MoveRight v-if="i" class="muted" />
                <button class="ref" :class="{ current: n === line }" @click="emit('select', n)">
                  {{ detailRef(n) }}<span>{{ chainState(n) }}</span>
                </button>
              </template>
            </div>
            <p v-if="!reason || outcome?.hint || o.reason !== 'recovery_unknown'">
              <strong v-if="o.recovered" class="edit">命令已恢复 · </strong
              >{{ o.recovered ? '同一命令重试成功，修复原因仍需核对。' : label(o.reason) }}
            </p>
          </template>
        </div>
        <section v-if="failures.length > 1" class="failures" aria-label="异常定位">
          <h3 class="row">
            异常定位
            <small class="muted push"
              >{{ failures.length > 5 ? '附近 5 处 · ' : '' }}共 {{ failures.length }} 处</small
            >
          </h3>
          <button
            v-for="f in nearby"
            :key="f.line"
            :aria-current="line === f.line ? 'true' : undefined"
            @click="emit('select', f.line)"
          >
            <CircleX class="danger" /><code>{{ detailRef(f.line) }}</code>
            <span class="cut">{{ f.hint ? label(f.hint) : eventLabel(f) }}</span>
            <code class="push" v-if="f.exit !== undefined">exit {{ f.exit }}</code>
            <small v-else class="push">{{ stateLabel(f) }}</small><ChevronRight />
          </button>
        </section>
        <button class="link" @click="tab = 'diagnosis'">查看运行诊断 <ArrowRight /></button>
      </template>
      <template v-else>
        <div class="title row">
          <ShieldCheck />
          <h2>交付验收</h2>
          <span
            class="badge push"
            :class="
              report.delivery.verdict === 'VERIFIED_PASS'
                ? 'edit'
                : report.delivery.verdict === 'VERIFIED_FAIL'
                  ? 'danger'
                  : 'muted'
            "
            >{{ label(report.delivery.verdict) }}</span
          >
        </div>
        <dl>
          <dt>原始结论</dt>
          <dd>{{ label(report.original) }}</dd>
          <dt>独立收据</dt>
          <dd>
            {{
              report.delivery.receipt
                ? report.delivery.passed + ' / ' + report.delivery.required + ' 项通过'
                : '没有绑定收据'
            }}
          </dd>
          <template v-if="report.delivery.failed?.length"
            ><dt>失败项</dt>
            <dd>{{ report.delivery.failed.join('、') }}</dd></template
          >
          <template v-if="report.events.length"
            ><dt>调用配对</dt>
            <dd>{{ report.summary.paired }} / {{ report.summary.starts }}</dd>
            <dt v-if="report.order === 'source'">命令恢复</dt>
            <dd v-if="report.order === 'source'">{{ report.summary.recovered }} 次</dd>
          </template>
          <dt>证据缺口</dt>
          <dd>{{ report.gaps.map(label).join('、') || '未识别到结构缺口' }}</dd>
        </dl>
        <div class="rule" v-for="(o, i) in rules" :key="i">
          <div class="row">
            <code class="muted">{{ o.rule }}</code>
            <h3>{{ label(o.rule) }}</h3>
            <small
              class="push"
              :class="
                o.verdict === 'FAIL' || o.verdict === 'ERROR'
                  ? 'danger'
                  : o.recovered || o.verdict === 'PASS'
                    ? 'edit'
                    : 'muted'
              "
              >{{ verdict(o) }}</small
            >
          </div>
          <p>{{ label(o.reason) }}</p>
          <p v-if="o.collected !== undefined">通过 {{ o.passed }} / 收集 {{ o.collected }}</p>
          <div v-if="refs(o).length" class="row chain">
            <button
              class="ref"
              :class="{ current: n === line }"
              v-for="n in refs(o)"
              :key="n"
              @click="emit('select', n)"
            >
              {{ detailRef(n) }}<ChevronRight />
            </button>
          </div>
        </div>
        <button v-if="limit < report.observations.length" class="outline" @click="limit += 32">
          更多判断
        </button>
        <button class="link" @click="emit('source')">核对证据来源 <ArrowRight /></button>
      </template>
    </div>
  </section>
</template>
<style scoped>
.inspector {
  display: flex;
  flex-direction: column;
  min-height: 0;
  border-left: 1px solid var(--line);
  min-width: 0;
}
.tabs {
  border-bottom: 1px solid var(--line);
  gap: 20px;
  padding: 0 20px 0 24px;
  height: 56px;
  flex: none;
}
.tabs button:not(.icon) {
  padding: 0;
  height: 100%;
  border-radius: 0;
  color: var(--muted);
  background: transparent;
}
.tabs button[aria-pressed='true'] {
  color: var(--primary);
  box-shadow: inset 0 -2px var(--primary);
  font-weight: 600;
}
.body {
  padding: 18px 24px 26px;
  overflow: auto;
  overflow-wrap: anywhere;
}
.title {
  gap: 11px;
  margin-bottom: 14px;
}
.tile {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  background: color-mix(in srgb, currentColor 9%, transparent);
  border-radius: 9px;
}
.tile svg,
.title > svg {
  width: 21px;
  height: 21px;
}
.title h2 {
  font-size: 16px;
  margin-bottom: 1px;
}
.title code {
  font-size: 13px;
}
dl {
  display: grid;
  grid-template-columns: minmax(90px, 31%) 1fr;
  row-gap: 6px;
  align-items: center;
  font-size: 13px;
  padding-bottom: 12px;
}
dt {
  color: var(--muted);
}
dd {
  font-weight: 510;
}
.related {
  padding: 0 6px 0 0;
  min-height: 26px;
  gap: 4px;
  color: var(--primary);
}
.related svg {
  width: 13px;
}
dd code {
  padding: 1px 6px;
  background: var(--hover);
  border-radius: 4px;
}
.explain {
  background: var(--surface);
  padding: 12px 15px;
  border-radius: 8px;
  border-left: 3px solid var(--primary);
}
.explain p {
  line-height: 1.65;
  margin-top: 5px;
}
.failures {
  margin-top: 18px;
}
.failures h3 {
  margin-bottom: 6px;
}
.failures h3 small {
  font-weight: 450;
}
.failures button {
  width: 100%;
  justify-content: flex-start;
  min-height: 35px;
  font-size: 12.5px;
  gap: 10px;
  padding: 0 9px;
}
.failures button[aria-current] {
  background: var(--selected);
  color: var(--primary);
}
.failures button code:first-of-type {
  min-width: 43px;
  text-align: left;
}
.failures button svg {
  width: 14px;
}
.failures button svg:last-child {
  color: var(--muted);
}
.rule {
  padding-top: 18px;
}
.rule + .rule {
  margin-top: 16px;
  border-top: 1px solid var(--line);
}
.explain h3 svg {
  color: var(--primary);
}
p {
  font-size: 13px;
  line-height: 1.8;
  margin-top: 7px;
}
.chain {
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 10px;
}
.ref svg {
  width: 13px;
}
.ref span {
  font-family: 'Noto Sans SC Variable', sans-serif;
  font-size: 11px;
}
.link {
  margin-top: 14px;
  font-size: 13px;
}
@media (max-width: 740px) {
  .inspector {
    border: 0;
  }
  .tabs {
    height: 48px;
    padding: 0 14px;
  }
  .body {
    padding: 16px;
  }
  .title {
    margin-bottom: 13px;
  }
  dl {
    row-gap: 6px;
  }
}
</style>
