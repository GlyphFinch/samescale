<script setup lang="ts">
import { ref, computed, nextTick, watch, onMounted } from 'vue'
import { useVirtualizer } from '@tanstack/vue-virtual'
import {
  Search,
  ListFilter,
  Waypoints,
  Terminal,
  MessageSquare,
  FilePenLine,
  Box,
  CornerDownRight,
  Check,
  CircleX,
  Loader,
  X,
  ChevronRight,
  CircleDashed,
} from '@lucide/vue'
import {
  type TraceData,
  type TraceEvent,
  type Filter,
  filters,
  filterEvents,
  eventLabel,
  stateLabel,
  lineLabel,
  classify,
  commandId,
  isMessage,
  isFailure,
  label,
} from '@/domain/trace'
const props = defineProps<{ report: TraceData; line: number; keyLines?: number[] }>()
const emit = defineEmits<{ select: [line: number] }>()
const query = ref(''),
  filter = ref<Filter>('全部事件')
const search = ref<HTMLInputElement>()
const viewport = ref<HTMLElement>()
const concise = ref(false)
const index = computed(() => new Set(props.keyLines))
const events = computed(() =>
  concise.value ? props.report.events.filter((e) => index.value.has(e.line)) : props.report.events,
)
const filtered = computed(() => filterEvents(events.value, filter.value, query.value))
const hidden = computed(() => !filtered.value.some((e) => e.line === props.line))
function toggle() {
  concise.value = !concise.value
  query.value = ''
  filter.value = '全部事件'
  if (hidden.value && filtered.value.length) {
    const target = filtered.value.find((e) => e.line >= props.line) ?? filtered.value.at(-1)!
    emit('select', target.line)
  }
}
const rows = useVirtualizer(
  computed(() => ({
    count: filtered.value.length,
    estimateSize: () => 42,
    getScrollElement: () => viewport.value ?? null,
    overscan: 6,
    getItemKey: (i: number) => filtered.value[i].line,
  })),
)
function reset() {
  concise.value = false
  filter.value = '全部事件'
  query.value = ''
}
function locate(center = true) {
  const idx = filtered.value.findIndex((e) => e.line === props.line)
  if (idx < 0) return
  if (!center) return rows.value.scrollToIndex(idx, { align: 'auto' })
  const visible = Math.floor((viewport.value?.clientHeight ?? 0) / 42)
  rows.value.scrollToIndex(Math.max(0, idx - Math.floor(visible / 2)), { align: 'start' })
}
function dismissSearch() {
  query.value = ''
  search.value?.blur()
}
function focus() {
  search.value?.focus()
  search.value?.select()
}
async function reveal(n: number) {
  if (!filtered.value.some((e) => e.line === n)) reset()
  await nextTick()
  locate()
}
watch([filter, query, concise], async () => {
  await nextTick()
  if (filtered.value.some((event) => event.line === props.line)) locate()
  else rows.value.scrollToOffset(0)
})
watch(
  () => props.line,
  () => locate(false),
)
onMounted(() => nextTick(() => locate()))
function move(step: number) {
  const idx = filtered.value.findIndex((e) => e.line === props.line)
  const event = filtered.value[Math.max(0, Math.min(filtered.value.length - 1, idx + step))]
  if (event) emit('select', event.line)
}
function icon(e: TraceEvent) {
  return isMessage(e)
    ? MessageSquare
    : e.kind === 'command'
      ? Terminal
      : e.kind === 'edit'
        ? FilePenLine
        : Box
}
function related(op: number) {
  concise.value = false
  filter.value = '全部事件'
  query.value = commandId(op)
  nextTick(() => locate())
}
defineExpose({ focus, reveal, move, related })
</script>
<template>
  <section class="log">
    <div class="bar row">
      <h2 class="desktop">{{ report.order === 'canonical' ? '调用记录' : '事件流' }}</h2>
      <code class="muted" role="status" aria-live="polite"
        ><span class="sr">显示事件数</span>{{ filtered.length }}</code
      >
      <button
        v-if="keyLines?.length"
        class="key-lines"
        :aria-pressed="concise"
        aria-label="关键事件"
        title="只看异常、修改、检查、声明、未闭合调用及诊断引用"
        @click="toggle"
      >
        <Waypoints /><span>关键事件</span>
      </button>
      <label class="search row push"
        ><Search /><input
          ref="search"
          aria-label="搜索事件"
          placeholder="搜索事件或行号…"
          autocomplete="off"
          spellcheck="false"
          v-model="query"
          @keydown.esc="dismissSearch"
          @keydown.enter="filtered.length && emit('select', filtered[0].line)" /><kbd v-if="!query"
          >/</kbd
        ><button v-else class="icon" aria-label="清空搜索" @click="query = ''"><X /></button
      ></label>
      <label class="filter row" :class="{ accent: filter !== '全部事件' }"
        ><ListFilter />{{ concise && filter === '全部事件' ? '全部类型' : filter
        }}<select aria-label="筛选事件" v-model="filter">
          <option v-for="f in filters" :key="f">{{ f }}</option>
        </select></label
      >
    </div>
    <div v-if="hidden && filtered.length" class="excluded row">
      <span>{{ lineLabel(report, line) }} 在筛选范围外</span>
      <button class="link push" @click="reset">显示选中事件</button>
    </div>
    <div class="columns header">
      <span>{{ lineLabel(report, 1) === 'L1' ? '源行' : '序号' }}</span><span>事件</span><span>来源</span
      ><span>状态</span>
    </div>
    <div
      class="viewport"
      tabindex="0"
      aria-label="事件列表"
      role="listbox"
      :aria-activedescendant="
        rows.getVirtualItems().some((v) => v.key === line) ? 'event-' + line : undefined
      "
      @keydown.down.prevent="move(1)"
      @keydown.up.prevent="move(-1)"
      ref="viewport"
    >
      <div v-if="!filtered.length" class="empty">
        没有匹配的事件 <button class="link" @click="reset">清空条件</button>
      </div>
      <div :style="{ height: rows.getTotalSize() + 'px', position: 'relative' }">
        <template v-for="v in rows.getVirtualItems()" :key="v.key.toString()">
          <button
            v-for="e in [filtered[v.index]]"
            :key="e.line"
            class="columns entry"
            :id="'event-' + e.line"
            :aria-selected="line === e.line"
            role="option"
            :aria-setsize="filtered.length"
            :aria-posinset="v.index + 1"
            :class="{ paired: e.pair === line }"
            tabindex="-1"
            :style="{ transform: 'translateY(' + v.start + 'px)' }"
            @click="emit('select', e.line)"
          >
            <code>{{ lineLabel(report, e.line) }}</code>
            <span class="row">
              <CornerDownRight v-if="e.pair && e.pair < e.line" class="indent" />
              <component :is="icon(e)" :class="classify(e)" /><span class="cut">{{
                eventLabel(e)
              }}</span>
              <code v-if="e.op" class="op">{{ commandId(e.op) }}</code>
              <small v-if="e.hint" class="hint cut">{{ label(e.hint) }}</small>
            </span>
            <span class="muted small">{{ e.channel === 'hook' ? 'Hook' : label(e.channel) }}</span>
            <span
              class="row state"
              :class="
                isFailure(e)
                  ? 'danger'
                  : e.state === 'ok'
                    ? 'edit'
                    : e.state === 'started' && !e.pair
                      ? 'warn'
                      : 'muted'
              "
            >
              <CircleX v-if="isFailure(e)" /><Check v-else-if="e.state === 'ok'" /><CircleDashed
                v-else-if="e.state === 'started' && !e.pair"
              /><Loader v-else-if="e.state === 'updated'" /><i v-else />{{ stateLabel(e) }}
            </span>
            <ChevronRight v-if="line === e.line" class="go" />
          </button>
        </template>
      </div>
    </div>
  </section>
</template>
<style scoped>
.log {
  display: flex;
  flex-direction: column;
  min-height: 0;
  min-width: 0;
  container-type: inline-size;
}
.bar {
  height: 56px;
  flex: none;
  padding: 0 18px 0 var(--gutter);
}
.excluded {
  padding: 4px 18px 4px var(--gutter);
  font-size: 12px;
  color: var(--muted);
  border-top: 1px solid var(--line);
}
.key-lines {
  font-size: 12px;
  min-height: 30px;
  padding-inline: 7px;
  gap: 5px;
  color: var(--muted);
}
.key-lines[aria-pressed='true'] {
  color: var(--primary);
  background: var(--selected);
}
.entry.paired {
  background: color-mix(in srgb, var(--selected) 40%, var(--paper));
  box-shadow: inset 3px 0 var(--command);
}
.bar code {
  background: var(--surface);
  padding: 0 5px;
  border-radius: 4px;
}
.search,
.filter {
  height: 31px;
  position: relative;
  border: 1px solid var(--line);
  border-radius: 6px;
  font-size: 12.5px;
  padding: 0 8px;
  gap: 6px;
}
.search {
  max-width: 185px;
  color: var(--muted);
}
.search input {
  padding: 0;
  font-size: 12px;
  border: none;
  outline: none;
  box-shadow: none;
  background: none;
  color: var(--ink);
}
.search:focus-within,
.filter:focus-within {
  outline: 2px solid var(--focus);
}
.search button {
  width: 24px;
}
.filter {
  flex: none;
  white-space: nowrap;
}
.filter select {
  opacity: 0;
  position: absolute;
  inset: 0;
  cursor: pointer;
}
.columns {
  display: grid;
  grid-template-columns: 62px minmax(0, 1fr) 20% 95px;
  text-align: left;
  padding: 0 10px 0 var(--gutter);
  gap: 0;
}
.header {
  height: 31px;
  background: var(--surface);
  border-block: 1px solid var(--line);
  font-size: 12px;
  color: var(--muted);
  align-items: center;
  flex: none;
}
.viewport {
  overflow: auto;
  flex: 1;
  outline-offset: -3px;
}
.entry {
  width: 100%;
  height: 42px;
  position: absolute;
  top: 0;
  left: 0;
  border-radius: 0;
  border-bottom: 1px solid var(--subtle);
  font-size: 13px;
  color: var(--ink);
  font-weight: 470;
}
.entry code {
  color: var(--muted);
  font-size: 12px;
}
.entry[aria-selected='true'] {
  background: var(--selected);
  box-shadow: inset 3px 0 var(--primary);
}
.entry[aria-selected='true'] code,
.go {
  color: var(--primary);
}
.indent {
  color: var(--muted);
  width: 13px;
}
.go {
  position: absolute;
  right: 11px;
}
.entry .op {
  font-size: 11px;
}
.hint {
  font-size: 11px;
  background: color-mix(in srgb, var(--warn) 9%, transparent);
  color: var(--warn);
  padding: 1px 5px;
  border-radius: 4px;
}
.state {
  font-size: 12.5px;
  gap: 5px;
}
.state svg {
  width: 14px;
}
.state i {
  width: 5px;
  height: 5px;
  background: currentColor;
  border-radius: 50%;
  margin-inline: 4px;
}
@container (max-width:605px) {
  .bar h2 {
    display: none;
  }
  .bar {
    padding-inline: 14px;
  }
  .search {
    max-width: 159px;
  }
}
@container (max-width:460px) {
  .key-lines {
    min-width: 32px;
  }
  .key-lines span {
    display: none;
  }
  .bar {
    gap: 5px;
    padding-inline: 10px;
  }
}
@container (max-width:520px) {
  .columns {
    grid-template-columns: 50px minmax(0, 1fr) 76px;
    padding-left: 15px;
  }
  .columns > span:nth-child(3),
  .bar h2,
  .go,
  .hint,
  .op {
    display: none;
  }
  .bar code {
    position: absolute;
    clip-path: inset(50%);
  }
  .search {
    margin: 0;
    max-width: unset;
    flex: 1;
  }
}
</style>
