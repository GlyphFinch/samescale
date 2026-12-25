<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  ChevronLeft,
  ChevronRight,
  MessagesSquare,
  Terminal,
  FilePenLine,
  CircleAlert,
  ChartNoAxesGantt,
  ZoomIn,
  ZoomOut,
  ChevronDown,
  ChevronUp,
} from '@lucide/vue'
import {
  type TraceData,
  tracks,
  markers,
  lineLabel,
  isFailure,
  eventLabel,
  stateLabel,
} from '@/domain/trace'
const props = defineProps<{ report: TraceData; line: number }>()
const emit = defineEmits<{ select: [n: number] }>()
const titles = ['助手消息', '命令调用', '文件变更', '异常事件']
const icons = [MessagesSquare, Terminal, FilePenLine, CircleAlert]
const open = ref(!window.matchMedia?.('(min-width:741px) and (max-height:610px)').matches)
const zoom = ref(false)
const start = ref(0)
const hover = ref<{ x: number; text: string }>()
const positions = computed(() => new Map(props.report.events.map((e, i) => [e.line, i])))
const selected = computed(() => positions.value.get(props.line) ?? 0)
watch([selected, zoom], ([i, zoomed]) => {
  hover.value = undefined
  if (!zoomed) start.value = 0
  else if (i < start.value || i >= start.value + 24 || start.value === 0)
    start.value = Math.max(0, Math.min(i - 12, props.report.events.length - 24))
})
const windowEvents = computed(() =>
  zoom.value ? props.report.events.slice(start.value, start.value + 24) : props.report.events,
)
const lanes = computed(() =>
  tracks.map((t, i) => {
    const marks = markers(
      props.report.events,
      t,
      320,
      start.value,
      windowEvents.value.length,
      positions.value,
    )
    return {
      key: t,
      name: titles[i],
      icon: icons[i],
      marks,
      total: marks.reduce((n, m) => n + m.count, 0),
    }
  }),
)
const ticks = computed(() => {
  const n = windowEvents.value.length
  const step = Math.max(1, Math.ceil((n - 1) / 7))
  return Array.from({ length: Math.floor((n - 1) / step) + 1 }, (_, i) => i * step + 1)
})
const anomalies = computed(() => props.report.events.filter(isFailure).map((e) => e.line))
function next(direction: number) {
  const list = anomalies.value
  if (!list.length) return
  const n =
    direction > 0
      ? (list.find((n) => n > props.line) ?? list[0])
      : (list.findLast((n) => n < props.line) ?? list.at(-1)!)
  emit('select', n)
}
const x = (n: number) => (100 * (n - 0.5)) / windowEvents.value.length + '%'
defineExpose({ next })
</script>
<template>
  <section class="activity" :class="{ closed: !open }">
    <div class="row spread">
      <button class="heading" :aria-expanded="open" @click="open = !open">
        <ChartNoAxesGantt /><span>活动轨迹</span
        ><component :is="open ? ChevronDown : ChevronUp" class="muted" />
      </button>
      <small class="muted desktop">{{ zoom ? '局部 · 24 条事件' : '按事件顺序' }}</small>
      <button
        v-if="report.events.length > 32"
        class="icon zoom"
        :aria-label="zoom ? '显示全部事件' : '放大选中区域'"
        :title="zoom ? '显示全部事件' : '放大选中区域'"
        @click="zoom = !zoom"
      >
        <ZoomOut v-if="zoom" /><ZoomIn v-else />
      </button>
      <div v-if="anomalies.length" class="row push jump">
        <span class="danger row"><CircleAlert />{{ anomalies.length }} 处异常</span>
        <div class="row arrows">
          <button aria-label="上一处异常" title="上一处异常 [" class="icon" @click="next(-1)">
            <ChevronLeft />
          </button>
          <button aria-label="下一处异常" title="下一处异常 ]" class="icon" @click="next(1)">
            <ChevronRight />
          </button>
        </div>
      </div>
      <small v-else class="muted push">未识别到异常</small>
    </div>
    <div v-if="open" class="plot">
      <div class="names">
        <div v-for="lane in lanes" :key="lane.key" class="row">
          <component :is="lane.icon" :class="lane.key" />{{ lane.name
          }}<code class="push muted">{{ lane.total }}</code>
        </div>
      </div>
      <div class="lanes">
        <div
          v-for="n in ticks"
          :key="n"
          :class="{ near: Math.abs(selected - start + 1 - n) / windowEvents.length < 0.13 }"
          class="tick"
          :style="{ left: x(n) }"
        >
          <code v-if="Math.abs(selected - start + 1 - n) / windowEvents.length > 0.05">{{
            windowEvents[n - 1].line
          }}</code>
        </div>
        <div class="lane" v-for="lane in lanes" :key="lane.key" :class="lane.key">
          <button
            v-for="m in lane.marks"
            :key="m.event.line"
            :aria-label="
              lane.name +
              ' ' +
              lineLabel(report, m.event.line) +
              (m.before ? ' · 起点在窗外' : '') +
              (m.after ? ' · 结果在窗外' : '')
            "
            @mouseenter="
              hover = {
                x: Math.min(81, Math.max(19, m.left + m.width / 2)),
                text:
                  (m.before || m.after ? lineLabel(report, m.event.pair!) + ' → ' : '') +
                  lineLabel(report, m.event.line) +
                  ' · ' +
                  eventLabel(m.event) +
                  ' · ' +
                  stateLabel(m.event) +
                  (m.count > 1 ? ' 等 ' + m.count + ' 条' : ''),
              }
            "
            @mouseleave="hover = undefined"
            tabindex="-1"
            :class="{
              alt: m.alt,
              active: m.event.line === line || m.event.pair === line,
              missing: m.event.state === 'started' && !m.event.pair,
              before: m.before,
              after: m.after,
            }"
            :style="{ left: m.left + '%', width: m.width + '%' }"
            @click="emit('select', m.event.line)"
          >
            <i />
          </button>
        </div>
        <div v-if="hover" class="tooltip desktop" :style="{ left: hover.x + '%' }">{{ hover.text }}</div>
        <div class="cursor" :style="{ left: x(selected - start + 1) }">
          <code>{{ lineLabel(report, line) }}</code>
        </div>
      </div>
    </div>
  </section>
</template>
<style scoped>
.activity {
  --paper: var(--scope);
  --text: #dce4f5;
  color-scheme: dark;
  --ink: #ffffff;
  --muted: var(--ruler);
  --line: #36405b;
  --surface: #26314a;
  --primary: #a8c1ff;
  --danger: #ff9a8d;
  --coral: #ff806d;
  --message: #c1a1ff;
  --command: #739bff;
  --jade: #45d2b2;
  --hover: #354567;
  --focus: #e8edff;
  color: var(--text);
  background: var(--scope);
  margin: 0 var(--gutter) 14px;
  padding: 9px 18px 13px;
  border: 1px solid var(--scope);
  border-radius: 11px;
  box-shadow: 0 1px 3px #10182806;
}
.tooltip {
  position: absolute;
  bottom: calc(100% + 5px);
  z-index: 5;
  transform: translateX(-50%);
  pointer-events: none;
  background: var(--ink);
  color: var(--paper);
  font-size: 12px;
  padding: 4px 10px;
  border-radius: 5px;
  white-space: nowrap;
}
.closed {
  padding-block: 5px;
}
.heading {
  margin-left: -6px;
  padding: 0 6px;
  font-size: 14px;
  color: var(--ink);
  font-weight: 600;
}
.heading svg:first-child {
  color: var(--primary);
  width: 18px;
  height: 18px;
}
.jump {
  gap: 12px;
  font-size: 13px;
  font-weight: 500;
}
.jump span {
  gap: 6px;
}
.arrows {
  gap: 0;
  border: 1px solid var(--line);
  border-radius: 6px;
}
.arrows button {
  min-height: 26px;
  width: 29px;
  border-radius: 5px;
}
.arrows button + button {
  border-left: 1px solid var(--line);
  border-top-left-radius: 0;
  border-bottom-left-radius: 0;
}
.plot {
  display: grid;
  grid-template-columns: 115px 1fr;
  gap: 24px;
  padding: 26px 12px 0 0;
}
.names .row {
  height: 27px;
  font-size: 12.5px;
}
.names svg {
  width: 15px;
}
.lanes {
  position: relative;
  min-width: 0;
}
.tick,
.cursor {
  position: absolute;
  top: -3px;
  bottom: -1px;
  pointer-events: none;
  border-left: 1px dashed var(--line);
}
.tick code,
.cursor code {
  position: absolute;
  left: 0;
  bottom: 100%;
  transform: translateX(-50%);
  color: var(--muted);
  font-size: 11px;
  padding: 1px 5px;
}
.cursor {
  border-left: 1.5px solid #d4e2ff;
  box-shadow: 0 0 0 4px #a8c1ff15;
  z-index: 2;
}
.cursor code {
  background: #d4e2ff;
  color: #142453;
  border-radius: 4px;
  z-index: 4;
  white-space: nowrap;
}
.lane {
  height: 27px;
  position: relative;
  display: flex;
  align-items: center;
}
.lane:before {
  content: '';
  height: 12px;
  width: 100%;
  background: var(--surface);
  border-radius: 3px;
}
.lane button {
  position: absolute;
  min-width: 3px;
  min-height: 26px;
  color: inherit;
  padding: 0 1.5px;
  background: none;
  justify-content: stretch;
}
.lane i {
  background: currentColor;
  border-radius: 2px;
  height: 12px;
  min-width: 3px;
  flex: 1;
}
.lane button:hover i,
.lane .active i {
  box-shadow:
    0 0 0 2px var(--paper),
    0 0 0 3px currentColor;
}
.lane .alt {
  z-index: 1;
  min-height: 9px;
  top: 16px;
}
.lane .alt i {
  height: 6px;
  box-shadow: 0 0 0 1px var(--paper);
  filter: brightness(0.85);
}
.lane .before i {
  border-radius: 0 3px 3px 0;
  border-left: 4px double var(--paper);
}
.lane .after i {
  border-top-right-radius: 0;
  border-bottom-right-radius: 0;
  border-right: 4px double var(--paper);
}
.lane .missing i {
  background: var(--paper);
  border: 1px dashed currentColor;
}
.names .edit,
.lane.edit {
  color: var(--jade);
}
.names .danger,
.lane.danger {
  color: var(--coral);
}
.lane.danger i {
  height: 13px;
}
.lane.danger button i {
  background: repeating-linear-gradient(115deg, #ffc0ac 0 2px, var(--coral) 2px 5px);
}
.lane button.active i {
  outline: 1px solid white;
  outline-offset: 2px;
}
@media (max-height: 810px) and (min-width: 741px) {
  .activity {
    margin-bottom: 8px;
    padding-block: 5px 7px;
  }
  .plot {
    padding-top: 19px;
  }
  .lane,
  .names .row {
    height: 22px;
  }
  .lane .alt {
    top: 12px;
  }
}
@media (max-width: 740px) {
  .activity {
    margin-bottom: 14px;
    padding: 7px 10px 10px;
  }
  .plot {
    grid-template-columns: 69px 1fr;
    gap: 11px;
    padding: 19px 7px 0 0;
  }
  .names svg {
    display: none;
  }
  .names .row {
    font-size: 11px;
    gap: 0;
  }
  .names code {
    font-size: 10px;
  }
  .lane,
  .names .row {
    height: 24px;
  }
  .lane button {
    padding: 0 0.5px;
    min-height: 24px;
  }
  .lane i,
  .lane:before {
    height: 9px;
  }
  .jump {
    font-size: 12px;
    gap: 6px;
  }
  .arrows button {
    min-height: 30px;
  }
  .tick.near code,
  .tick:nth-child(even) code {
    display: none;
  }
  .tick code {
    font-size: 9px;
  }
  .activity .row {
    gap: 3px;
  }
  .names .row {
    gap: 0;
  }
  .activity .zoom {
    width: 27px;
  }
  .cursor code {
    font-size: 10px;
  }
  .activity .jump {
    gap: 5px;
  }
  .arrows {
    gap: 0 !important;
  }
  .heading svg:first-child {
    display: none;
  }
}
</style>
