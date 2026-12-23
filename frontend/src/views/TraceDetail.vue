<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import { buckets, label, tone, type TraceData } from './trace'

const props = defineProps<{ data:TraceData }>()
const filter = ref('全部')
const line = ref(0)
const page = ref(0)
const more = ref(20)
const prefix = computed(() => ['hook','normalized'].includes(props.data.format) ? '序号 ' : 'L')
const events = computed(() => props.data.events.filter(e => {
  if (filter.value === '异常') return tone(e) === 'bad' || (e.state === 'started' && !e.pair)
  if (filter.value === '操作') return ['command','edit'].includes(e.kind)
  if (filter.value === '声明') return !!e.claim
  if (filter.value === '模型侧') return e.channel === 'returned'
  return true
}))
const bars = computed(() => buckets(props.data.events))
const findings = computed(() => [...props.data.observations].sort((a,b) => {
  const rank = (v:typeof a) => ['FAIL','ERROR'].includes(v.verdict) || ['reported_conflict', 'adverse_check', 'later_edit'].includes(v.reason) ? 0 : ['same_command_ok','repeated_failure'].includes(v.reason) ? 1 : 2
  return rank(a) - rank(b)
}))
const first = computed(() => props.data.events.find(e => e.line === props.data.summary.first))
const lastOpen = computed(() => props.data.events.findLast(e => e.state === 'started' && !e.pair))
const detail = ref<HTMLDetailsElement>()
async function jump(n: number) {
  filter.value = '全部'
  page.value = Math.floor(events.value.findIndex(e => e.line === n)/60)
  line.value = n
  await nextTick()
  const row = document.getElementById('event-' + n)
  row?.focus({ preventScroll: true })
  row?.scrollIntoView({ block:'center' })
}
function showEvidence() {
  if (detail.value) { detail.value.open = true; detail.value.scrollIntoView({block:'center'}) }
}
</script>

<template>
  <article class="diagnosis">
    <div class="metrics">
      <div><span>运行状态{{ data.summary.turns > 1 ? " · 末回合" : "" }}</span><b>{{ label(data.execution) }}{{ data.recorded.stop === 'timeout' ? ' · 超时' : '' }}</b></div>
      <div><span>命令结果 / 已应用修改</span><b>{{ data.events.length ? data.summary.commands + ' / ' + data.summary.edits : '无轨迹' }}</b></div>
      <div><span>异常记录 / 同命令恢复</span><b>{{ data.events.length ? data.summary.failures + ' / ' + data.summary.recovered : '未知' }}</b></div>
      <div><span>交付验收</span><b :class="{ good:data.delivery.verdict==='VERIFIED_PASS',bad:data.delivery.verdict==='VERIFIED_FAIL' }">{{ label(data.delivery.verdict) }}
        <template v-if="data.delivery.required"> {{ data.delivery.passed }}/{{ data.delivery.required }}</template></b></div>
    </div>
    <div class="scope">
      CUSTOM · {{ label(data.kind) }} · 来源未认证 · 原 Episode {{ label(data.original) }}
      <span v-if="data.recorded.files !== undefined"> · 保存 {{ data.recorded.files }} 个文件</span>
      <div v-if="data.recorded.row">历史报告第 {{ data.recorded.row }} 行 · 自报 {{ data.recorded.claim }} · 验收 {{ data.recorded.verifier }}
        <span v-if="data.recorded.required">{{ data.recorded.passed }}/{{ data.recorded.required }}</span> · 全批可评 {{ data.recorded.eligible }}/{{ data.recorded.total }} · 声明冲突行 {{ data.recorded.conflicts?.join('、') || '无' }}</div>
      <div v-if="data.gaps.length" class="warning">证据限制 · {{ data.gaps.map(label).join(' · ') }}</div>
      <div v-if="first || lastOpen" class="signals">
        <button v-if="first" @click="jump(first.line)">{{ prefix }}{{ first.line }} · {{ label(first.kind) }}{{ first.exit != null ? '退出 '+first.exit : '' }}{{ first.hint ? ' · 输出含'+label(first.hint)+'信号' : '' }}</button>
        <button v-if="lastOpen" @click="jump(lastOpen.line)">{{ prefix }}{{ lastOpen.line }} · {{ label(lastOpen.kind) }}缺少结果</button>
      </div>
      <div>只能确认记录中的行为。未采集内容、模型实际理解和根因未知。{{ data.review ? '含操作员标注，未认证。' : '' }}</div>
      <details ref="detail"><summary>来源、收据与规则版本</summary>
        <p>SHA-256 {{ data.source }}</p><p v-if="data.episode">Episode {{ data.episode }}</p>
        <p>{{ data.version }} · {{ data.summary.turns }} 个回合开始 · 调用配对 {{ data.summary.paired }}/{{ data.summary.starts }}（含工具包装） · {{ data.summary.claims }} 个声明候选</p>
        <pre>{{ JSON.stringify({ ...data, events: undefined, observations: undefined }, null, 2) }}</pre>
      </details>
    </div>
    <section v-if="bars.length" class="overview">
      <header><h3>{{ data.order==='canonical' ? '规范排列' : '事件分布' }} · {{ data.events.length }} 条</h3>
        <button v-if="data.summary.first" class="bad" @click="jump(data.summary.first)">首个异常 {{ prefix }}{{ data.summary.first }}</button>
        <button @click="jump(data.summary.last)">末项 {{ prefix }}{{ data.summary.last }}</button>
      </header>
      <div class="bars">
        <button v-for="bar in bars" :key="bar.start" :class="[tone(bar.focus),{ active:bar.start<=line && line<=bar.end }]"
          :title="prefix + bar.start + '–' + bar.end + ' · ' + label(bar.focus.kind)" :aria-label="'跳到' + prefix + bar.focus.line" @click="jump(bar.focus.line)" />
      </div>
      <small>按事件等分，组内优先显示异常 · <span class="bad">异常</span> · <span class="good">成功</span> · <span class="change">修改</span> · <span class="claim">声明候选</span></small>
    </section>
    <div class="split">
      <section v-if="data.events.length" class="timeline">
        <header><h3>{{ data.order==='canonical' ? '调用配对' : '事件时间线' }}</h3><span>{{ events.length }} 条</span></header>
        <div class="filters"><button v-for="f in ['全部','异常','操作','声明','模型侧']" :key="f" :aria-pressed="filter===f" @click="filter=f;page=0">{{ f }}</button></div>
        <div class="stream">
          <div v-for="e in events.slice(page*60,page*60+60)" :id="'event-'+e.line" :key="e.line" tabindex="-1" class="row" :class="[tone(e), { selected:e.line===line }]">
            <code>{{ prefix }}{{ e.line }}</code>
            <div><strong>{{ label(e.kind) }} {{ e.action ? '· '+label(e.action) : '' }} {{ e.op ? '#'+e.op : '' }}</strong>
              <small>{{ e.turn ? '回合 '+e.turn+' · ' : '' }}{{ label(e.channel) }} {{ e.files !== undefined ? '· '+e.files+' 文件' : '' }}
                <span v-if="e.hint" class="bad">输出含{{ label(e.hint) }}信号</span>
                <span v-if="e.claim" class="claim">{{ label(e.claim) }}</span>
                <span v-if="e.tokens">输入 {{ e.tokens.input_tokens ?? '?' }} · 缓存 {{ e.tokens.cached_input_tokens ?? '?' }} · 输出 {{ e.tokens.output_tokens ?? '?' }}</span>
              </small>
            </div>
            <div class="state">{{ label(e.state) }} {{ e.exit !== undefined ? '· exit '+e.exit : '' }}
              <button v-if="e.pair" @click="jump(e.pair)">↔ {{ prefix }}{{ e.pair }}</button>
              <small v-else-if="e.state==='started'">未配对</small>
            </div>
          </div>
          <p v-if="!events.length">当前筛选下没有可见记录。</p>
        </div>
        <footer v-if="events.length>60"><button :disabled="!page" @click="page--">上一页</button> {{ page+1 }} / {{ Math.ceil(events.length/60) }} <button :disabled="(page+1)*60>=events.length" @click="page++">下一页</button></footer>
      </section>
      <section class="findings">
        <header><h3>自动评测</h3><span>{{ findings.length }} 条观察</span></header>
        <div v-for="(o,i) in findings.slice(0, more)" :key="i" class="finding">
          <header><strong>{{ o.rule }} · {{ label(o.rule) }}</strong>
            <small :class="o.verdict==='PASS' ? 'good' : ['ERROR','FAIL'].includes(o.verdict) ? 'bad' : ''">{{ label(o.verdict) }}</small></header>
          <p>{{ label(o.reason) }} <span v-if="o.collected!==undefined">{{ o.passed }}/{{ o.collected }}</span></p>
          <button v-for="n in o.refs" :key="n" @click="jump(n)">{{ prefix }}{{ n }}</button>
          <button v-if="o.intervening_edit" @click="jump(o.intervening_edit)">期间修改 {{ prefix }}{{ o.intervening_edit }}</button>
          <button v-if="o.evidence || data.review" @click="showEvidence">绑定依据</button>
        </div>
        <button v-if="findings.length>more" @click="more+=20">更多观察</button>
      </section>
    </div>
  </article>
</template>

<style scoped>
.diagnosis { display:grid; gap:14px; min-width:0; font-size:14px; --good:#107164; --bad:#a43231 }
.metrics { display:grid; grid-template-columns:repeat(4,1fr); gap:12px }
.metrics>div,section,.scope { background:white; border:1px solid var(--line); border-radius:10px; min-width:0; padding:18px }
.metrics span,small,.scope { color:#526174; font-size:13px }
.metrics b { display:block; margin-top:6px; font-size:21px; font-variant-numeric:tabular-nums }
.scope { line-height:1.85; padding-block:12px }
.signals { margin:6px 0 }
.warning { color:#905207 }
summary,button { cursor:pointer }
summary { color:var(--accent); font-weight:600 }
pre { max-height:300px; overflow:auto; white-space:pre-wrap; word-break:break-all }
header,.filters,footer { display:flex; align-items:center; flex-wrap:wrap; gap:6px }
header { justify-content:space-between }
h3 { margin:0 auto 0 0; font-size:16px }
button { font-size:13px; border:1px solid #d4dfe3; background:white; color:#345264; border-radius:5px; padding:5px 9px; margin:1px }
button:hover,button[aria-pressed=true] { background:#e6f5f2; color:#09554b; border-color:#9acdc8 }
button:disabled { opacity:.45 }
.bars { display:flex; gap:2px; margin:14px 0 6px }
.bad { color:var(--bad); --bar:#c84d49 }
.good { color:var(--good); --bar:#20887b }
.change { color:#2f5bad; --bar:#507cc4 }
.claim { color:#7245a2; --bar:#8960b5 }
.bars button { flex:1; padding:0; margin:0; min-width:0; background:var(--bar,#ced8e0); border:none; border-radius:3px; height:24px }
.bars button:hover,.bars .active { outline:2px solid #263848; outline-offset:1px }
.split { display:grid; grid-template-columns:minmax(0,1.45fr) minmax(0,1fr); gap:14px; align-items:start }
.findings:only-child { grid-column:1/-1 }
.filters { margin:12px 0 }
.stream,.findings { max-height:65vh; overflow:auto }
.row { display:grid; grid-template-columns:64px 1fr auto; align-items:center; gap:8px; border-top:1px solid #edf1f3; padding:11px 6px; border-left:3px solid var(--bar,#d9e2e8); font-size:13px }
.row code { color:#55687c; font-size:12px }
.row small { display:block; font-size:12px }
.row.selected,.row:focus { background:#eef7f7; outline:2px solid #32857f; outline-offset:-2px }
.state { text-align:right }
.state button { display:block; margin-left:auto; padding:1px 6px }
.finding { padding:16px 0; margin-top:8px; border-top:1px solid var(--line) }
.finding p { margin:6px 0; font-size:13px; color:#465467 }
footer { justify-content:center; padding-top:8px }
@media(max-width:1080px) {
  .split { grid-template-columns:minmax(0,1fr) }
  .findings { grid-row:1; max-height:400px }
  .metrics { grid-template-columns:repeat(2,minmax(0,1fr)) }
}
@media(max-width:550px) {
  .metrics>div,section,.scope { padding:12px }
  .metrics b { font-size:17px }
  .row { grid-template-columns:48px 1fr auto; padding:8px 4px; gap:4px; font-size:12px }
  .bars { gap:1px }
}
</style>
