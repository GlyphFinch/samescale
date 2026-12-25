<script setup lang="ts">
import { label, type Report } from '@/domain/trace'
import { computed } from 'vue'
const props = defineProps<{ data: Report }>()
const r = computed(() => props.data.report)
const hashes = computed(() =>
  Object.entries({
    来源: r.value.source,
    报告: props.data.id,
    Episode: r.value.episode,
    ...Object.fromEntries(r.value.pins.map((x, i) => ['附属文件 ' + (i + 1), x])),
    收据: r.value.delivery.receipt,
  }),
)
</script>
<template>
  <div class="stack">
    <div class="row spread">
      <h3>{{ label(r.format) }} · {{ label(r.kind) }}</h3>
      <code>{{ r.version }}</code>
    </div>
    <dl>
      <dt>来源大小</dt>
      <dd>{{ r.bytes.toLocaleString() }} B</dd>
      <dt>运行</dt>
      <dd>{{ label(r.recorded.stop ?? r.execution) }}</dd>
      <template v-if="r.recorded.files !== undefined"
        ><dt>记录文件数</dt>
        <dd>{{ r.recorded.files }}</dd></template
      >
      <template v-if="r.events.length"
        ><dt>回合开始</dt>
        <dd>{{ r.summary.turns }} 条记录</dd>
        <dt>声明候选</dt>
        <dd>{{ r.summary.claims }} 条</dd></template
      >
      <dt>原始结论</dt>
      <dd>{{ label(r.original) }}</dd>
      <dt>交付验收</dt>
      <dd>
        {{ label(r.delivery.verdict) }}
        {{ r.delivery.required ? r.delivery.passed + ' / ' + r.delivery.required : '' }}
      </dd>
      <dt>证据缺口</dt>
      <dd>{{ r.gaps.map(label).join('、') || '未识别到结构缺口' }}</dd>
      <dt>人工标注</dt>
      <dd>{{ r.review ? '已绑定' : '无' }}</dd>
      <template v-if="data.expires"
        ><dt>报告过期</dt>
        <dd>{{ new Date(data.expires * 1000).toLocaleString() }}</dd></template
      >
    </dl>
    <p class="muted">
      仅供单次诊断 · Custom。摘要核对文件内容，无法认证来源或推断原因。{{
        r.format === 'normalized' || r.format === 'hook'
          ? '# 指向规范记录序号。'
          : r.order === 'source'
            ? 'L 指向源文件行号。'
            : ''
      }}
    </p>
    <template v-for="[name, value] in hashes" :key="name"
      ><div v-if="value">
        <h3>{{ name }} · SHA-256</h3>
        <code>{{ value }}</code>
      </div></template
    >
  </div>
</template>
<style scoped>
dl {
  display: grid;
  grid-template-columns: 100px 1fr;
  gap: 9px;
}
dt {
  color: var(--muted);
}
code {
  overflow-wrap: anywhere;
  user-select: all;
}
</style>
