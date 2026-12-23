<script setup lang="ts">
import { ref, nextTick, computed } from 'vue'
import {
  TimerOff,
  CircleHelp,
  ShieldCheck,
  Terminal,
  Files,
  Dot,
  ChevronRight,
  CircleAlert,
  ListTree,
  GitPullRequestArrow,
  FileCheck2,
  Layers,
  GitCommitHorizontal,
  ArrowRight,
  ScanSearch,
} from '@lucide/vue'
import SplitHandle from '@/design/SplitHandle.vue'
import Activity from './Activity.vue'
import EventList from './EventList.vue'
import Inspector from './Inspector.vue'
import { label, type TraceData } from '@/domain/trace'
const props = defineProps<{
  report: TraceData
  line: number
  title: string
  agent: string
  keyLines?: number[]
}>()
const emit = defineEmits<{ select: [n: number]; source: [] }>()
const list = ref<InstanceType<typeof EventList>>()
const panel = ref<InstanceType<typeof Inspector>>()
const activity = ref<InstanceType<typeof Activity>>()
const ratio = ref(57)
const root = ref<HTMLElement>()
const mobile = ref<'log' | 'inspect'>('inspect')
const recorded = computed(() => props.report.recorded)
const delivery = computed(() => props.report.delivery)
const chronological = computed(() => props.report.order === 'source')
const summary = computed(() => props.report.summary)
async function showList() {
  mobile.value = 'log'
  await nextTick()
  if (window.matchMedia('(max-width:740px)').matches) list.value?.reveal(props.line)
}
async function select(n: number, external = true, open = true) {
  emit('select', n)
  if (open) {
    mobile.value = 'inspect'
    root.value?.scrollTo(0, 0)
  }
  await nextTick()
  panel.value?.inspect()
  if (external) list.value?.reveal(n)
}
async function related(op: number) {
  await showList()
  list.value?.related(op)
}
async function key(k: string) {
  if (k === '/') {
    await showList()
    list.value?.focus()
  }
  if (k === 'j' || k === 'k') list.value?.move(k === 'j' ? 1 : -1)
  if (k === '[' || k === ']') activity.value?.next(k === ']' ? 1 : -1)
}
defineExpose({ key, select, focus: () => root.value?.focus() })
</script>
<template>
  <main ref="root" tabindex="-1" class="reader" :class="{ 'show-log': mobile === 'log' }">
    <header>
      <div class="row heading">
        <h1>{{ title }}</h1>
        <span v-if="recorded.stop" class="warn badge"><TimerOff />{{ label(recorded.stop) }}</span>
        <span v-else-if="report.execution !== 'UNKNOWN'" class="badge muted">{{
          label(report.execution)
        }}</span>
      </div>
      <div class="row byline muted">
        <span class="row"><Terminal />{{ agent }}</span>
        <template v-if="report.events.length"
          ><Dot /><span>{{ report.events.length }} 条事件</span></template
        >
        <template v-if="chronological"
          ><Dot class="desktop" /><span class="desktop">{{ summary.commands }} 条命令结果</span
          ><Dot class="desktop" /><span class="desktop">{{ summary.edits }} 次修改</span></template
        >
        <template v-if="recorded.row"
          ><Dot /><span>第 {{ recorded.row }} 行</span></template
        >
        <span class="separator" />
        <button
          class="verdict"
          :class="
            delivery.verdict === 'VERIFIED_PASS'
              ? 'edit'
              : delivery.verdict === 'VERIFIED_FAIL'
                ? 'danger'
                : ''
          "
          @click="emit('source')"
        >
          <ShieldCheck v-if="delivery.verdict === 'VERIFIED_PASS'" /><CircleHelp
            v-else-if="delivery.verdict === 'NOT_VERIFIED'"
          /><CircleAlert v-else />{{
            delivery.verdict === 'NOT_VERIFIED' ? '验收未验证' : label(delivery.verdict)
          }}<ChevronRight />
        </button>
      </div>
    </header>
    <Activity
      v-if="chronological && report.events.length"
      :report
      :line
      @select="select"
      ref="activity"
    />
    <div class="hook row" v-if="report.order === 'canonical'">
      <GitPullRequestArrow />
      <div>
        <h3>调用配对 · {{ summary.paired }} / {{ summary.starts }}</h3>
        <p>按调用整理，无法还原真实先后顺序。</p>
      </div>
      <button v-if="delivery.required" class="outline push" @click="emit('source')">
        {{ delivery.passed }} / {{ delivery.required }} 项通过 <ChevronRight />
      </button>
    </div>
    <div v-if="report.events.length" class="switch mobile row">
      <button :aria-pressed="mobile === 'log'" @click="showList">
        <ListTree />{{ report.order === 'canonical' ? '调用记录' : '事件流' }} ·
        {{ report.events.length }}
      </button>
      <button :aria-pressed="mobile === 'inspect'" @click="mobile = 'inspect'">
        <ScanSearch />详情与诊断
      </button>
    </div>
    <div class="split" :style="{ '--ratio': ratio + '%' }" :class="{ summary: !report.events.length }">
      <EventList
        v-if="report.events.length"
        ref="list"
        :key-lines="keyLines"
        :report
        :line
        @select="(n) => select(n, false)"
      />
      <article v-else class="stack">
        <h2 class="row"><Layers />历史证据</h2>
        <template v-if="recorded.row">
          <div class="comparison">
            <div class="stack">
              <GitCommitHorizontal />Agent 自报<strong>{{ recorded.claim }}</strong>
            </div>
            <ArrowRight />
            <div class="stack">
              <FileCheck2 />记录中的验收<strong :class="{ danger: recorded.verifier === 'FAIL' }">{{
                recorded.verifier
              }}</strong>
            </div>
          </div>
          <div v-if="recorded.required" class="ratio stack">
            <div class="row spread">
              <span>检查通过</span><code>{{ recorded.passed }} / {{ recorded.required }}</code>
            </div>
            <meter :min="0" :value="recorded.passed" :max="recorded.required" />
          </div>
          <p v-if="recorded.conflicts?.includes(recorded.row)" class="row danger">
            <CircleAlert />自报通过与验收失败冲突
          </p>
          <p>这份摘要没有逐步记录，也没有绑定原始收据。无法据此判断哪一步出错。</p>
        </template>
        <template v-else
          ><p class="row"><Files />归档文件 {{ recorded.files }} 个</p>
          <p>仅有代码记录，无法重建运行过程。</p></template
        >
        <button class="link" @click="emit('source')">核对来源摘要 <ChevronRight /></button>
      </article>
      <SplitHandle v-if="report.events.length" v-model="ratio" />
      <Inspector
        :report
        :line
        ref="panel"
        @related="related"
        @select="select"
        @source="emit('source')"
      />
    </div>
  </main>
</template>
<style scoped>
.reader {
  display: flex;
  flex-direction: column;
  min-height: 0;
  flex: 1;
}
header {
  padding: 20px var(--gutter) 18px;
}
.heading {
  gap: 12px;
  flex-wrap: wrap;
}
.byline {
  margin-top: 9px;
  gap: 4px;
  font-size: 13px;
  flex-wrap: wrap;
}
.byline > svg {
  width: 13px;
}
.verdict {
  padding: 0 4px;
  min-height: 23px;
  font-size: 13px;
  gap: 4px;
}
.verdict svg:last-child {
  width: 13px;
}
.split {
  display: grid;
  grid-template-columns: clamp(340px, var(--ratio), 100% - 350px) 0 minmax(0, 1fr);
  flex: 1;
  border-top: 1px solid var(--line);
  min-height: 0;
}
.summary {
  grid-template-columns: minmax(0, 1.2fr) minmax(345px, 1fr);
}
@media (max-height: 500px) and (min-width: 741px) {
  .reader {
    overflow-y: auto;
  }
  .split {
    min-height: 360px;
  }
}
.reader:focus-visible {
  outline-offset: -3px;
}
.hook {
  margin: 0 var(--gutter) 22px;
  gap: 14px;
  background: var(--surface);
  padding: 18px;
  border: 1px solid var(--line);
  border-radius: 9px;
  flex-wrap: wrap;
}
.hook > svg {
  width: 24px;
  height: 24px;
  color: var(--primary);
}
article {
  padding: var(--gutter);
  overflow: auto;
  gap: 20px;
  align-items: start;
}
.comparison {
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  gap: 14px;
  align-items: center;
  width: 100%;
}
.comparison div {
  border: 1px solid var(--line);
  border-radius: 9px;
  padding: 18px;
  gap: 7px;
}
.comparison strong {
  font: 500 23px var(--mono);
}
.ratio,
meter {
  width: 100%;
}
.ratio {
  gap: 6px;
}
meter {
  height: 12px;
}
meter::-webkit-meter-optimum-value {
  background: var(--jade);
}
meter::-webkit-meter-bar {
  background: var(--coral);
  border: 0;
}
@media (max-width: 740px) {
  .reader {
    overflow: auto;
    display: block;
  }
  header {
    padding-block: 15px 12px;
  }
  .heading {
    gap: 7px;
  }
  .byline {
    font-size: 12px;
    margin-top: 6px;
    gap: 1px 3px;
  }
  .byline .separator {
    display: none;
  }
  .byline {
    gap: 2px;
  }
  .byline > span svg {
    display: none;
  }
  .verdict {
    font-size: 12px;
  }
  .switch {
    background: var(--hover);
    margin: 0 var(--gutter) 8px;
    padding: 3px;
    border-radius: 8px;
  }
  .switch button {
    flex: 1;
    color: var(--muted);
    height: 30px;
    font-size: 13px;
  }
  .switch [aria-pressed='true'] {
    color: var(--ink);
    background: var(--paper);
    box-shadow: 0 1px 3px #18223818;
  }
  .split {
    display: block;
  }
  .split.summary .inspector {
    border-top: 1px solid var(--line);
  }
  .log {
    height: max(430px, 69dvh);
  }
  .reader:not(.show-log) .log,
  .reader.show-log .inspector {
    display: none;
  }
  .comparison {
    gap: 6px;
  }
  .comparison div {
    padding: 12px;
  }
}
</style>
