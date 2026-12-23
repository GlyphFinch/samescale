<script setup lang="ts">
import {
  Search,
  ScanLine,
  ArrowLeftRight,
  Plus,
  LockKeyhole,
  Sun,
  Moon,
  Keyboard,
  Monitor,
  FileTerminal,
  Files,
  ClosedCaption,
  GitPullRequestArrow,
  BookOpen,
  FunctionSquare,
  ShieldCheck,
  PanelLeftClose,
} from '@lucide/vue'
import { examples, label, short, type Library } from '@/domain/trace'
defineProps<{ active: string; library?: Library; dark: boolean; enabled: boolean }>()
defineEmits<{
  open: [key: string]
  action: [key: 'search' | 'import' | 'unlock' | 'help' | 'lock' | 'theme' | 'hide']
}>()
const isMac = /Mac/.test(navigator.platform)
const descriptions = ['字幕语言元数据修复', '幂等写入与冲突处理', '声明与验收冲突', '声明与验收冲突']
const symbols = [ClosedCaption, GitPullRequestArrow, BookOpen, FunctionSquare]
</script>
<template>
  <aside>
    <div class="brand row">
      <img src="/mark.svg" width="23" height="25" alt="" />SameScale<button
        aria-label="收起侧栏"
        class="icon push"
        @click="$emit('action', 'hide')"
      >
        <PanelLeftClose />
      </button>
    </div>
    <div class="tools stack">
      <button class="primary" @click="$emit('action', 'import')"><Plus />导入轨迹</button>
      <button class="search" @click="$emit('action', 'search')">
        <Search />快速查找<kbd class="push">{{ isMac ? '⌘' : 'Ctrl ' }}K</kbd>
      </button>
    </div>
    <nav>
      <button
        class="discovery"
        :aria-current="active === 'issues' ? 'page' : undefined"
        @click="$emit('open', 'issues')"
      >
        <ScanLine />跨运行发现
      </button>
      <button
        class="discovery"
        :aria-current="active === 'compare' ? 'page' : undefined"
        @click="$emit('open', 'compare')"
      >
        <ArrowLeftRight />版本对照
      </button>
      <h3 class="row">历史案例 <span class="divider" /></h3>
      <button
        v-for="(item, i) in examples"
        :key="item.key"
        class="case"
        :aria-label="item.name"
        :aria-current="item.key === active ? 'page' : undefined"
        @click="$emit('open', item.key)"
      >
        <component :is="symbols[i]" /><span class="caption"
          >{{ item.name }}<small>{{ descriptions[i] }}</small></span
        ><i v-if="active === item.key" class="push" />
      </button>
      <h3 class="row">
        我的轨迹<span class="divider" /><button
          v-if="library"
          class="icon push"
          aria-label="锁定并清空预览"
          title="锁定并清空预览"
          @click="$emit('action', 'lock')"
        >
          <LockKeyhole />
        </button>
      </h3>
      <button v-if="active === 'preview'" aria-current="page" @click="$emit('action', 'import')">
        <FileTerminal />临时预览
      </button>
      <button v-if="!library" @click="$emit('action', 'unlock')">
        <LockKeyhole />{{ enabled ? '解锁报告库' : '启用报告库' }}
      </button>
      <p v-else-if="!library.items.length" class="muted small">暂无已保存的报告</p>
      <button
        v-for="item in library?.items"
        :key="item.id"
        :aria-current="active === item.id ? 'page' : undefined"
        @click="$emit('open', item.id)"
        :title="new Date(item.created * 1000).toLocaleString()"
      >
        <Files /><span class="cut">{{ label(item.format) }}</span
        ><code class="push">{{ short(item.id) }}</code>
      </button>
    </nav>
    <footer>
      <button @click="$emit('action', 'help')"><Keyboard />键盘快捷键<kbd class="push">?</kbd></button>
      <div class="row local">
        <component :is="library ? ShieldCheck : Monitor" />{{ library ? '报告库已解锁' : '本机工作区' }}
        <button
          class="icon push"
          :aria-label="dark ? '切换浅色' : '切换深色'"
          :title="dark ? '切换浅色' : '切换深色'"
          @click="$emit('action', 'theme')"
        >
          <Sun v-if="dark" /><Moon v-else />
        </button>
      </div>
    </footer>
  </aside>
</template>
<style scoped>
aside {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  background: var(--sidebar);
  border-right: 1px solid var(--line);
}
.caption {
  display: grid;
  text-align: left;
  font-weight: 580;
  gap: 1px;
}
.caption small {
  font-size: 11.5px;
  font-weight: 450;
  color: var(--muted);
}
nav .discovery:not(.icon) {
  margin-top: 9px;
}
nav .case:not(.icon) {
  height: 58px;
  gap: 11px;
  margin-block: 2px;
}
nav .case > svg {
  align-self: start;
  margin-top: 11px;
  width: 17px;
  height: 17px;
}
.divider {
  height: 1px;
  background: var(--line);
  flex: 1;
  margin-right: 9px;
}
.brand {
  height: 58px;
  padding: 0 13px 0 20px;
  color: var(--ink);
  font-size: 20px;
  font-weight: 690;
  letter-spacing: -0.8px;
  gap: 9px;
  flex: none;
}
.tools {
  padding: 12px 14px 0;
  gap: 9px;
}
button:not(.icon) {
  width: 100%;
  height: 37px;
  gap: 10px;
  font-size: 13.5px;
  justify-content: start;
  padding-inline: 11px;
}
button.primary {
  justify-content: center;
  gap: 6px;
}
nav {
  overflow: auto;
  flex: 1;
  padding: 0 12px 20px;
}
nav button:not(.icon) {
  margin: 1px 0;
}
h3 {
  font-size: 12px;
  font-weight: 510;
  color: var(--muted);
  margin: 21px 0 5px 11px;
  height: 24px;
}
p {
  padding-left: 11px;
}
nav svg,
.search svg,
footer svg {
  color: var(--muted);
}
nav [aria-current],
nav [aria-current] svg {
  color: var(--primary);
  background: var(--selected);
  font-weight: 590;
}
nav i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
}
footer {
  padding: 10px 12px 13px;
}
footer button:not(.icon) {
  color: var(--muted);
  font-size: 13px;
}
.local {
  margin-top: 8px;
  border-top: 1px solid var(--line);
  padding: 11px 0 0 11px;
  font-size: 13px;
}
</style>
