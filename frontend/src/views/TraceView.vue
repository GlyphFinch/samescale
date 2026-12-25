<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue'
import { label, type History, type Report, type Source } from './trace'
import TraceDetail from './TraceDetail.vue'

const token = ref('')
const sources = ref<Source[]>([])
const history = ref<History>({ items: [], more: false })
const connected = ref(false)
const selected = ref(1)
const current = shallowRef<Report>()
const busy = ref(false)
const message = ref('')
const offset = ref(0)
const saved = computed(() => !!current.value?.expires)
const errors: Record<string,string> = {
  TRACE_POLICY: '请检查私有来源清单及文件权限。',
  LOCAL_CONFIGURATION_DISABLED: '请在本机启用私有操作员访问。',
  LOCAL_OPERATOR_REQUIRED: '操作员凭据无效。',
  PREVIEW_CHANGED: '输入已变化，请重新预览。',
  SOURCE_CONFLICT: '相同来源标识已有不同字节。原报告已保留，本次未保存。',
  CORRUPT: '报告校验失败，已阻止读取。',
  TRACE_UNAVAILABLE: '记录已撤回或过期。', WORKSPACE_DATABASE_UNAVAILABLE: '请检查数据库连接及迁移。',
}
async function api<T>(path: string, body?: object, method = body ? 'POST' : 'GET'): Promise<T> {
  const response = await fetch('/api/v2/traces/' + path, {
    method, cache: 'no-store', redirect:'error',
    headers: { Authorization: 'Bearer ' + token.value, 'Content-Type': 'application/json' },
    body: body && JSON.stringify(body),
  })
  const data = await response.json()
  if (!response.ok) throw new Error(data.error?.code ?? 'TRACE_ERROR')
  return data
}
async function run(action: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  message.value = ''
  try { await action() }
  catch (error) {
    const code = (error as Error).message
    message.value = errors[code] ?? (/^[A-Z_]+$/.test(code) ? '读取被拒绝，请检查来源与格式。' + code : '连接中断，请先刷新已保存列表核对结果。')
  } finally { busy.value = false }
}
async function list(start = 0) {
  history.value = await api<History>('reports?offset=' + start)
  offset.value = start
}
async function connect() {
  await list()
  connected.value = true
  sources.value = (await api<{ items: Source[] }>('sources')).items
}
async function preview() {
  current.value = undefined
  current.value = await api('preview', { number: selected.value })
}
async function save() {
  current.value = await api('reports', { number: selected.value, approval: current.value?.id })
  await list()
}
async function open(id: string) {
  current.value = undefined
  current.value = await api('reports/' + id)
}
async function revoke() {
  if (!window.confirm('删除此报告及其诊断？原始文件仍保留在原处。')) return
  await api('reports/' + current.value?.id, undefined, 'DELETE')
  current.value = undefined
  await list()
}
function lock() {
  token.value = ''
  connected.value = false
  current.value = undefined
  sources.value = []
  history.value = { items: [], more: false }
  message.value = ''
  selected.value = 1
}
</script>

<template>
  <div class="trace" :aria-busy="busy">
    <section v-if="!connected" class="welcome">
      <small>SameScale 2.0 · 本地私有工作区</small>
      <h2>检查一次 Agent 运行</h2>
      <p>定位失败的命令，追踪后续尝试，核对完成声明与独立验收。</p>
      <form @submit.prevent="run(connect)">
        <label>本地操作员凭据<input type="password" autocomplete="off" v-model="token" required /></label>
        <button class="primary" :disabled="busy">连接工作区</button>
      </form>
      <details><summary>首次接入 Codex JSONL</summary>
        <p>在本机用私有文件登记已获准的来源，将 HARNESSLAB_TRACE_POLICY 指向清单绝对路径，配置本地操作员凭据后启动 API。文件按清单顺序编号。</p>
        <code>{"version":1,"sources":[{"path":"/absolute/run.jsonl"}]}</code>
        <p>不会扫描会话目录。也可以在终端预览单个文件。</p><code>uv run --locked harnesslab trace /absolute/run.jsonl</code>
      </details>
    </section>
    <template v-else>
      <section class="bar">
        <select aria-label="来源" v-model="selected" :disabled="busy" @change="current = undefined">
          <option v-for="s in sources" :key="s.number" :value="s.number">来源 {{ s.number }} · {{ label(s.format) }} · {{ label(s.kind) }}</option>
        </select>
        <button class="primary" :disabled="busy || !sources.length" @click="run(preview)">预览诊断</button>
        <select aria-label="已保存报告" :disabled="busy" :value="saved ? current?.id : ''" @change="run(() => open(($event.target as HTMLSelectElement).value))">
          <option value="" disabled>已保存报告</option>
          <option v-for="h in history.items" :value="h.id" :key="h.id">{{ h.id.slice(0,8) }} · {{ new Date(h.created).toLocaleString() }}</option>
        </select>
        <button v-if="offset" @click="run(() => list(offset-50))">上一页</button><button v-if="history.more" @click="run(() => list(offset+50))">下一页</button>
        <button @click="run(() => list())">刷新列表</button>
        <button :disabled="busy" @click="lock">锁定</button>
      </section>
      <p v-if="!current && !busy">从已登记的来源预览，或打开已保存的诊断。仅保留经批准的结构化字段。</p>
    </template>
    <p v-if="message" role="alert">{{ message }}</p>
    <p v-if="busy" role="status">正在核对记录…</p>
    <template v-if="current">
      <div class="approval">
        <div>
          <strong>{{ saved ? '已保存' : '预览 · 尚未保存' }} · {{ label(current.report.format) }} · {{ current.report.bytes.toLocaleString() }} 字节</strong>
          <div v-if="saved">到期时间 {{ new Date(current.expires!).toLocaleString() }}</div>
          <div v-else>保留 {{ current.report.retention_days }} 天。仅保存下方投影、引用和摘要。命令、正文及路径不入库。</div>
          <code>报告 {{ current.id }}</code>
        </div>
        <button v-if="saved" :disabled="busy" @click="run(revoke)">撤回删除</button>
        <button v-else class="primary" :disabled="busy" @click="run(save)">批准并保存</button>
      </div>
      <TraceDetail :key="current.id" :data="current.report" />
    </template>
  </div>
</template>

<style scoped>
.trace { color: var(--ink); overflow-wrap: anywhere }
.welcome, .bar, .approval { background: white; border: 1px solid var(--line); border-radius: 10px; padding: 18px; margin-bottom: 16px }
.welcome { max-width: 720px; margin: 6vh auto; padding: clamp(18px, 4vw, 48px) }
.welcome small { color: var(--accent); font-weight: bold }
.welcome h2 { font-size: 26px; margin: 8px 0 }
.welcome form, .bar, .approval { display: flex; gap: 10px; flex-wrap: wrap; align-items: center }
.welcome form { margin: 28px 0; align-items: end }
label { flex: 1 1 240px; min-width: 0 }
input, select, button { max-width: 100%; background: white; color: inherit; border: 1px solid #c6d1d9; border-radius: 6px; padding: 9px 12px; min-height: 40px }
input { display: block; width: 100%; margin-top: 6px }
button, summary { cursor: pointer }
button:hover { border-color: var(--accent) }
button:disabled { opacity: .6; cursor: wait }
.primary { background: #126c65; color: white; border-color: #126c65 }
.approval { justify-content: space-between; background: #edf7f5; border-color: #beded9; font-size: 13px }
code { font-size: 12px; color: #495c70; white-space: normal }
[role=alert] { color: var(--danger) }
</style>
