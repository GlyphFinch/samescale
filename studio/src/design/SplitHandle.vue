<script setup lang="ts">
import { ref } from 'vue'
const ratio = defineModel<number>({ required: true })
const held = ref(false)
function adjust(n: number) {
  ratio.value = Math.max(44, Math.min(66, Math.round(n)))
}
function drag(e: PointerEvent) {
  if (!held.value) return
  const area = (e.currentTarget as HTMLElement).parentElement!.getBoundingClientRect()
  adjust((100 * (e.clientX - area.left)) / area.width)
}
function start(e: PointerEvent) {
  if (e.button !== 0) return
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
  held.value = true
}
</script>
<template>
  <div
    role="separator"
    aria-orientation="vertical"
    aria-label="调整事件列表宽度"
    title="拖动或按左右键调整宽度，双击复位"
    tabindex="0"
    :aria-valuenow="ratio"
    aria-valuemin="44"
    aria-valuemax="66"
    :class="{ held }"
    @keydown.left.prevent="adjust(ratio - 2)"
    @keydown.right.prevent="adjust(ratio + 2)"
    @keydown.home.prevent="adjust(44)"
    @keydown.end.prevent="adjust(66)"
    @keydown.enter.prevent="adjust(57)"
    @dblclick="adjust(57)"
    @pointerdown="start"
    @pointermove="drag"
    @lostpointercapture="held = false"
  />
</template>
<style scoped>
div {
  position: relative;
  z-index: 3;
  width: 10px;
  margin-inline: -5px;
  touch-action: none;
  cursor: col-resize;
  display: grid;
  place-items: center;
  user-select: none;
}
div::before {
  content: '';
  width: 3px;
  height: 28px;
  border-radius: 3px;
  background: var(--line);
}
div:hover::before,
div:focus-visible::before,
div.held::before {
  height: 100%;
  background: var(--primary);
}
@media (max-width: 740px) {
  div {
    display: none;
  }
}
</style>
