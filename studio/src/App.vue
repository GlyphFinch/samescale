<script setup lang="ts">
import { computed, ref, shallowRef, onMounted, onBeforeUnmount } from 'vue'
import {
  PanelLeftOpen,
  ChevronRight,
  Download,
  Trash2,
  Fingerprint,
  Save,
  UploadCloud,
  LockKeyhole,
  ShieldCheck,
  Search,
  X,
  ArrowUpRight,
  ArrowRight,
  Menu,
} from '@lucide/vue'
import Modal from './design/Modal.vue'
import Discovery from './components/Discovery.vue'
import Comparison from './components/Comparison.vue'
import Reader from './components/Reader.vue'
import LibraryNav from './components/LibraryNav.vue'
import Provenance from './components/Provenance.vue'
import { examples, label, landing, short, type Report, type Library } from './domain/trace'
import { download, listing, request, preview, type Input } from './domain/client'
const titles = {
  nav: '工作区',
  import: '导入轨迹',
  unlock: '本机报告库',
  search: '快速查找',
  help: '键盘快捷键',
  source: '证据来源',
  save: '批准保存',
  remove: '删除报告',
  clear: '关闭预览',
}
type Sheet = keyof typeof titles
const sheet = ref<Sheet>()
const side = ref(true),
  dark = ref(localStorage.getItem('theme') === 'dark')
const token = ref(''),
  credential = ref(''),
  enabled = ref(false)
const library = shallowRef<Library>()
const returnGroup = ref('')
const returnArea = ref('archive')
const fromIssues = ref(false)
const reader = ref<InstanceType<typeof Reader>>()
const data = shallowRef<Report>()
const input = shallowRef<Input>()
const active = ref(''),
  line = ref(0),
  busy = ref(false),
  error = ref(''),
  query = ref(''),
  searchIndex = ref(0)
const current = computed(() => examples.find((v) => v.key === active.value))
const agent = computed(() => current.value?.agent ?? label(data.value?.report.format ?? ''))
const title = computed(() => current.value?.title ?? agent.value + ' · ' + short(data.value?.id ?? ''))
const keyboard = [
  ['Ctrl / ⌘ K', '快速查找'],
  ['/', '搜索事件或行号'],
  ['J / K', '下一条 / 上一条事件'],
  ['[ / ]', '上一处 / 下一处异常'],
  ['?', '键盘快捷键'],
  ['Esc', '关闭对话框'],
]
const options = computed(() =>
  [
    { key: 'issues', name: '跨运行发现', desc: '评测集' },
    { key: 'compare', name: '版本对照', desc: '真实 Agent 评测' },
    ...examples.map((x) => ({ key: x.key, name: x.name, desc: x.title })),
    ...(library.value?.items ?? []).map((x) => ({
      key: x.id,
      name: label(x.format),
      desc: short(x.id),
    })),
    { key: 'import', name: '导入轨迹', desc: 'JSONL' },
    { key: 'help', name: '键盘快捷键', desc: '?' },
    { key: 'theme', name: dark.value ? '切换浅色' : '切换深色', desc: '' },
  ].filter((x) => (x.name + x.desc).toLowerCase().includes(query.value.trim().toLowerCase())),
)
function palette(index: number) {
  const item = options.value[index]
  if (!item) return
  if (item.key === 'import' || item.key === 'help' || item.key === 'theme') action(item.key)
  else open(item.key)
}
function highlight(step: number) {
  const count = options.value.length
  if (!count) return
  searchIndex.value = (searchIndex.value + count + step) % count
  document.getElementById('option-' + searchIndex.value)?.scrollIntoView({ block: 'nearest' })
}
function display(key?: Sheet) {
  sheet.value = key
  error.value = ''
  credential.value = ''
  query.value = ''
  searchIndex.value = 0
}
function action(k: Sheet | 'theme' | 'lock' | 'hide') {
  if (busy.value && k !== 'theme') return
  if (k === 'theme') {
    dark.value = !dark.value
    document.documentElement.dataset.theme = dark.value ? 'dark' : 'light'
    localStorage.setItem('theme', document.documentElement.dataset.theme)
    if (sheet.value !== 'nav') display()
  } else if (k === 'lock') {
    returnArea.value = 'archive'
    returnGroup.value = ''
    library.value = undefined
    token.value = ''
    clear()
  } else if (k === 'hide') {
    if (sheet.value === 'nav') display()
    else side.value = false
  } else display(k)
}
async function run(fn: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await fn()
  } catch (e) {
    error.value = e instanceof Error && !(e instanceof TypeError) ? e.message : '无法连接本机服务。'
  } finally {
    busy.value = false
  }
}
function link() {
  history.replaceState(
    null,
    '',
    location.pathname + (current.value ? '#/' + active.value + '/' + line.value : ''),
  )
}
function select(n: number) {
  line.value = n
  link()
}
function render(key: string, result: Report, n?: number, source?: Input) {
  display()
  fromIssues.value = false
  active.value = key
  data.value = result
  input.value = source
  select(n && result.report.events.some((e) => e.line === n) ? n : landing(result.report))
  document.title = title.value + ' · SameScale'
}
async function evidence(area: string, group: string, key: string, n: number) {
  await run(async () => {
    const item = await request<Report>(
      (area === 'archive' ? 'archive/' : 'library/') + key,
      area === 'archive' ? '' : token.value,
    )
    render(key, item, n)
    returnArea.value = area
    returnGroup.value = group
    fromIssues.value = true
  })
}
function open(key: string, n?: number) {
  if (busy.value) return
  if (key === 'compare') {
    forget()
    active.value = 'compare'
    document.title = '版本对照 · SameScale'
    return
  }
  if (key === 'issues') {
    forget()
    active.value = 'issues'
    document.title = '跨运行发现 · SameScale'
    return
  }
  if (!examples.some((x) => x.key === key) && !library.value?.items.some((x) => x.id === key)) return
  return run(async () => {
    const demo = examples.some((x) => x.key === key)
    const result = await request<Report>(
      (demo ? 'examples/' : 'library/') + key,
      demo ? '' : token.value,
    )
    render(key, result, n)
  })
}
function forget() {
  fromIssues.value = false
  display()
  active.value = ''
  data.value = undefined
  input.value = undefined
  document.title = 'SameScale'
  link()
}
function clear() {
  forget()
  void open('lecture')
}
function unlock() {
  const key = credential.value.trim()
  credential.value = ''
  return run(async () => {
    const entries = await listing(key)
    library.value = entries
    token.value = key
    display(active.value === 'preview' ? 'save' : entries.sources.length ? 'import' : undefined)
  })
}
function load(file?: Input) {
  if (file === undefined) return
  return run(async () => render('preview', await preview(file, token.value), undefined, file))
}
function save() {
  if (!input.value || !data.value) return
  const obj = input.value,
    id = data.value.id
  return run(async () => {
    const stored = await preview(obj, token.value, id)
    render(id, stored, line.value)
    library.value = await listing(token.value)
  })
}
async function remove() {
  const key = active.value
  await run(async () => {
    await request('library/' + key, token.value, 'DELETE')
    library.value = await listing(token.value)
    forget()
  })
  if (!data.value) void open('lecture')
}
function shortcuts(e: KeyboardEvent) {
  if (busy.value || e.isComposing) return
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    display(sheet.value === 'search' ? undefined : 'search')
    return
  }
  if (
    sheet.value ||
    e.ctrlKey ||
    e.metaKey ||
    e.altKey ||
    (e.target as HTMLElement)?.matches('input,select,textarea')
  )
    return
  if (e.key === '?') display('help')
  if (['/', 'j', 'k', '[', ']'].includes(e.key)) {
    e.preventDefault()
    reader.value?.key(e.key)
  }
}
function route() {
  const [, key, n] = location.hash.split('/')
  void open(examples.some((x) => x.key === key) ? key : 'lecture', Number(n))
}
onMounted(async () => {
  document.documentElement.dataset.theme = dark.value ? 'dark' : 'light'
  window.addEventListener('keydown', shortcuts)
  window.addEventListener('hashchange', route)
  await run(async () => {
    enabled.value = (await request<{ library: boolean }>('info')).library
  })
  route()
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', shortcuts)
  window.removeEventListener('hashchange', route)
})
</script>
<template>
  <button v-if="data" class="skip" @click="reader?.focus()">跳至诊断区</button>
  <div class="shell" :aria-busy="busy">
    <LibraryNav v-if="side" class="rail" :active :dark :enabled :library @open="open" @action="action" />
    <div class="workspace">
      <div class="progress" role="status" aria-label="正在处理" v-if="busy" />
      <div class="top row">
        <button class="icon narrow" aria-label="打开工作区" @click="display('nav')"><Menu /></button>
        <button v-if="!side" class="icon wide" aria-label="展开侧栏" @click="side = true">
          <PanelLeftOpen />
        </button>
        <span class="row crumb muted cut" v-if="!['issues', 'compare'].includes(active) && !fromIssues"
          ><span class="desktop">{{ current ? '历史案例' : '我的轨迹' }}</span
          ><ChevronRight class="desktop" /><strong class="cut">{{
            current?.name ?? (input ? '临时预览' : '本机报告')
          }}</strong></span
        >
        <strong v-else-if="!fromIssues" class="row crumb"
          >工作区 <ChevronRight />{{ active === 'issues' ? '跨运行发现' : '版本对照' }}</strong
        >
        <button v-else class="link" @click="open('issues')">返回发现</button>
        <div v-if="data" class="actions row push">
          <button v-if="input" class="primary" @click="display(library ? 'save' : 'unlock')">
            <Save />保存
          </button>
          <button
            v-if="input"
            class="icon"
            title="关闭预览"
            aria-label="关闭预览"
            @click="display('clear')"
          >
            <X />
          </button>
          <button
            v-else-if="!current && !active.startsWith('row-')"
            class="icon"
            title="删除报告"
            aria-label="删除报告"
            @click="display('remove')"
          >
            <Trash2 />
          </button>
          <span v-if="!current" class="separator" />
          <button class="source" aria-label="核对来源" title="核对来源" @click="display('source')">
            <Fingerprint /><span class="desktop">证据来源</span>
          </button>
          <button class="outline" aria-label="导出报告" title="导出结构化 JSON" @click="download(data)">
            <Download /><span class="desktop">导出报告</span>
          </button>
        </div>
      </div>
      <div v-if="error && !sheet" class="empty danger" role="alert">
        {{ error }} <button class="link" @click="route">重新加载</button>
      </div>
      <Discovery
        v-if="active === 'issues'"
        :token
        :initial-area="returnArea"
        :initial-group="returnGroup"
        @evidence="evidence"
      />
      <Comparison v-if="active === 'compare'" />
      <Reader
        v-if="data"
        :key="active + data.id"
        ref="reader"
        :line
        :report="data.report"
        :key-lines="data.keyLines"
        :title
        :agent
        @select="select"
        @source="display('source')"
      />
      <div v-else-if="busy" class="empty" role="status">正在读取证据…</div>
    </div>
  </div>
  <Modal
    v-if="sheet"
    :key="sheet"
    :title="titles[sheet]"
    :nav="sheet === 'nav'"
    @close="!busy && display()"
  >
    <LibraryNav v-if="sheet === 'nav'" :active :dark :enabled :library @open="open" @action="action" />
    <template v-if="sheet === 'import'">
      <label class="drop stack" @dragover.prevent @drop.prevent="load($event.dataTransfer?.files[0])">
        <UploadCloud /><strong>{{ busy ? '正在解析…' : '选择或拖入 JSONL 文件' }}</strong>
        <small class="muted">Codex 会话 / exec --json · 最大 32 MB</small>
        <input
          type="file"
          class="sr"
          aria-label="选择轨迹文件"
          :disabled="busy"
          accept=".jsonl,.ndjson,.json"
          @change="
            load(($event.target as HTMLInputElement).files?.[0])
            ;($event.target as HTMLInputElement).value = ''
          "
        />
      </label>
      <p class="muted">
        仅选择已获授权的记录。原文件在本机内存中解析，预览不会写入报告库。打开新轨迹会替换当前预览。
      </p>
      <button v-if="!library" class="outline" @click="display('unlock')">
        <LockKeyhole />{{ enabled ? '解锁报告库与登记来源' : '如何保存报告' }}
      </button>
      <p v-if="library?.policyError" class="danger">无法读取来源清单，请检查本机配置。</p>
      <div v-if="library?.sources.length" class="stack">
        <h3>已登记来源</h3>
        <button
          v-for="s in library.sources"
          class="outline spread"
          :key="s.number"
          @click="load(s.number)"
        >
          #{{ s.number }} · {{ label(s.format) }} · {{ label(s.kind) }}<ArrowRight />
        </button>
      </div>
    </template>
    <template v-if="sheet === 'search'">
      <input
        data-focus
        type="search"
        aria-label="查找案例与操作"
        autocomplete="off"
        placeholder="查找案例、报告或操作…"
        v-model="query"
        @input="searchIndex = 0"
        @keydown.down.prevent="highlight(1)"
        @keydown.up.prevent="highlight(-1)"
        @keydown.enter.prevent="palette(searchIndex)"
      />
      <div class="choices">
        <button
          v-for="(item, i) in options"
          :id="'option-' + i"
          :key="item.key"
          :class="{ highlight: i === searchIndex }"
          @click="palette(i)"
        >
          <Search />{{ item.name }}<small class="muted cut">{{ item.desc }}</small
          ><ArrowUpRight class="push" />
        </button>
        <p class="empty" v-if="!options.length">没有找到匹配项</p>
      </div>
    </template>
    <template v-if="sheet === 'unlock'">
      <form v-if="enabled" @submit.prevent="unlock" class="stack">
        <p>输入启动服务时配置的本机口令。解锁后可查看此库中的全部报告及已登记来源。</p>
        <input
          data-focus
          type="password"
          v-model="credential"
          autocomplete="off"
          aria-label="本机口令"
          placeholder="本机口令"
        />
        <button class="primary" :disabled="busy || !credential">解锁</button>
      </form>
      <template v-else
        ><p>
          当前为临时模式，可直接导出
          JSON。要保存到本机报告库，请在终端重新启动服务，并设置独立的随机口令。
        </p>
        <code>./samescale --private</code>
        <p>刷新页面会清空当前预览，之后可重新选择文件。</p></template
      >
    </template>
    <Provenance v-if="sheet === 'source' && data" :data />
    <template v-if="sheet === 'help'"
      ><div class="row spread" v-for="[keys, description] in keyboard" :key="keys">
        <span>{{ description }}</span><kbd>{{ keys }}</kbd>
      </div></template
    >
    <template v-if="sheet === 'save' && data">
      <p class="row"><ShieldCheck />仅保存结构化报告，不含命令原文和文件内容。</p>
      <p>
        再次核对来源后写入本机报告库。保留 {{ data.report.retention_days }} 天，重复批准不会重置到期日。
      </p>
      <Provenance :data />
      <button class="primary" :disabled="busy" @click="save">批准并保存</button>
    </template>
    <template v-if="sheet === 'remove' || sheet === 'clear'">
      <p>
        {{
          input ? '关闭后需重新导入。' : '同时删除本库中引用此报告的裁定和冻结集，无法撤销。'
        }}原始文件不受影响。
      </p>
      <div class="row push">
        <button @click="display()">取消</button
        ><button class="danger outline" :disabled="busy" @click="input ? clear() : remove()">
          {{ input ? '关闭预览' : '确认删除' }}
        </button>
      </div>
    </template>
    <p role="alert" class="danger" v-if="error">{{ error }}</p>
  </Modal>
</template>
<style scoped>
.skip {
  position: fixed;
  left: 10px;
  top: -60px;
  z-index: 10;
  background: var(--paper);
}
.skip:focus {
  top: 10px;
}
.progress {
  position: fixed;
  top: 0;
  left: 0;
  height: 2px;
  width: 100%;
  background: var(--primary);
  z-index: 4;
}
.shell {
  display: flex;
  height: 100dvh;
  overflow: hidden;
}
.rail {
  width: 232px;
  flex: none;
}
.workspace {
  min-width: 0;
  flex: 1;
  display: flex;
  flex-direction: column;
}
.top {
  height: 58px;
  padding: 0 var(--gutter);
  border-bottom: 1px solid var(--line);
  flex: none;
}
.crumb {
  font-size: 13px;
}
.crumb svg {
  width: 13px;
}
.crumb strong {
  font-weight: 550;
}
.actions {
  gap: 9px;
}
.actions button {
  font-size: 13px;
}
.drop {
  align-items: center;
  padding: 30px 8px;
  border: 1px dashed var(--muted);
  border-radius: 10px;
  cursor: pointer;
  background: var(--surface);
  gap: 6px;
}
.drop svg {
  color: var(--primary);
  width: 26px;
  height: 26px;
  margin-bottom: 8px;
}
.drop:focus-within,
.drop:hover {
  border-color: var(--primary);
  background: var(--selected);
}
.choices {
  overflow: auto;
  max-height: 52dvh;
}
.choices button {
  width: 100%;
  justify-content: start;
  height: 40px;
}
.choices .highlight {
  background: var(--selected);
  color: var(--primary);
}
@media (min-width: 981px) {
  .narrow {
    display: none;
  }
}
@media (max-width: 980px) {
  .rail,
  .wide {
    display: none;
  }
  .top {
    padding-left: 9px;
  }
}
@media (max-width: 740px) {
  .top {
    height: 49px;
    gap: 4px;
    padding-right: 10px;
  }
  .actions {
    gap: 3px;
  }
  .actions button:not(.primary) {
    width: 34px;
    padding: 0;
  }
  .source {
    color: var(--text);
  }
}
@media (min-width: 741px) and (max-height: 740px) {
  .workspace {
    overflow: auto;
  }
  .workspace main {
    min-height: 730px;
  }
}
</style>
