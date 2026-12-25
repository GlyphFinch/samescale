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
const open = ref(true)
const zoom = ref(false)
const start = ref(0)
const hover = ref<{ x: number; text: string }>()
const selected = computed(() => props.report.events.findIndex((e) => e.line === props.line))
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
    const marks = markers(windowEvents.value, t, 320)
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
      <small class="muted desktop">{{ zoom ? '局部 · 24 条事件' : '按事件序号排列' }}</small>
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
            :aria-label="lane.name + ' ' + lineLabel(report, m.event.line)"
            @mouseenter="
              hover = {
                x: Math.min(81, Math.max(19, m.left + m.width / 2)),
                text:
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
              missing: m.event.state === 'started',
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
  margin: 0 var(--gutter) 22px;
  padding: 12px 18px 16px;
  border: 1px solid var(--line);
  border-radius: 10px;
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
  padding: 24px 10px 0 0;
}
.names .row {
  height: 29px;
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
  border-left: 1.5px solid var(--primary);
  z-index: 2;
}
.cursor code {
  background: var(--primary);
  color: var(--paper);
  border-radius: 4px;
  z-index: 4;
  white-space: nowrap;
}
.lane {
  height: 29px;
  position: relative;
  display: flex;
  align-items: center;
}
.lane:before {
  content: '';
  height: 13px;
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
  border-radius: 3px;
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
  top: 7px;
  z-index: 1;
}
.lane .alt {
  min-height: 9px;
  top: 16px;
}
.lane .alt i {
  height: 6px;
  box-shadow: 0 0 0 1px var(--paper);
  filter: brightness(0.85);
}
.lane .missing i {
  background: var(--paper);
  border: 1px dashed currentColor;
}
.lane.edit {
  color: var(--jade);
}
.lane.danger {
  color: var(--coral);
}
.lane.danger i {
  height: 14px;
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
