<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { X } from '@lucide/vue'
defineProps<{ title: string; nav?: boolean }>()
const emit = defineEmits<{ close: [] }>()
const el = ref<HTMLDialogElement>()
onMounted(() => {
  el.value?.showModal()
  el.value?.querySelector<HTMLElement>('[data-focus]')?.focus()
})
onBeforeUnmount(() => el.value?.close())
</script>
<template>
  <dialog
    ref="el"
    :aria-label="title"
    :class="{ nav }"
    @cancel.prevent="emit('close')"
    @click.self="emit('close')"
  >
    <div class="box">
      <div class="row spread" v-if="!nav">
        <h2>{{ title }}</h2>
        <button class="icon" aria-label="关闭" @click="emit('close')"><X /></button>
      </div>
      <slot />
    </div>
  </dialog>
</template>
<style scoped>
dialog {
  width: min(490px, 94vw);
  border: 1px solid var(--line);
  background: var(--paper);
  color: var(--text);
  box-shadow: var(--shadow);
  border-radius: 14px;
  padding: 0;
  max-height: 90dvh;
}
dialog::backdrop {
  background: #10183150;
  backdrop-filter: blur(2px);
}
.box {
  padding: 20px 24px 24px;
  display: grid;
  gap: 18px;
  grid-template-columns: minmax(0, 1fr);
}
h2 {
  font-size: 17px;
}
.nav {
  margin: 0;
  width: min(285px, 88vw);
  height: 100dvh;
  max-height: 100dvh;
  border: none;
  border-radius: 0;
}
.nav .box {
  display: block;
  height: 100%;
  padding: 0;
}
</style>
