<script setup lang="ts">
import { computed, onBeforeUnmount } from 'vue'
import { renderMarkdown } from '../utils/markdown'

const props = defineProps<{ content: string; streaming?: boolean }>()

const html = computed(() => renderMarkdown(props.content))
const timers = new Set<number>()

/** 代码块里的复制按钮用事件代理，避免给每块代码单独挂监听 */
function onClick(event: MouseEvent) {
  const target = event.target
  if (!(target instanceof HTMLElement)) return

  const button = target.closest('.code-copy')
  if (!(button instanceof HTMLElement)) return

  const code =
    button.closest('.code-block')?.querySelector('code')?.textContent ?? ''
  if (!code) return

  navigator.clipboard
    .writeText(code)
    .then(() => {
      const label = button.querySelector('span')
      if (!label) return
      const previous = label.textContent ?? '复制'
      label.textContent = '已复制'
      const timer = window.setTimeout(() => {
        label.textContent = previous
        timers.delete(timer)
      }, 1600)
      timers.add(timer)
    })
    .catch(() => {
      // 剪贴板不可用（非安全上下文等）时静默失败
    })
}

onBeforeUnmount(() => {
  timers.forEach((timer) => window.clearTimeout(timer))
  timers.clear()
})
</script>

<template>
  <div
    class="md"
    :class="{ 'is-streaming': streaming }"
    v-html="html"
    @click="onClick"
  />
</template>
