<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import type { ChatMessage } from '../api/chat'
import AppIcon from './AppIcon.vue'
import MessageItem from './MessageItem.vue'

const props = withDefaults(
  defineProps<{ messages: ChatMessage[]; waiting?: boolean }>(),
  { waiting: false },
)

const scroller = ref<HTMLElement | null>(null)

/** 用户是不是还「贴着底部」——只有贴着时才自动跟随新内容 */
let pinned = true

/** 离底部太远就显示「回到底部」按钮 */
const atBottom = ref(true)

function onScroll() {
  const el = scroller.value
  if (!el) return

  const distance = el.scrollHeight - el.scrollTop - el.clientHeight
  pinned = distance < 80
  atBottom.value = distance < 120
}

async function scrollToBottom() {
  await nextTick()
  const el = scroller.value
  if (!el) return

  el.scrollTop = el.scrollHeight
  atBottom.value = true
}

/** 按钮点击：平滑滚动，恢复自动跟随 */
async function backToBottom() {
  pinned = true
  const el = scroller.value

  if (!el) return

  el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' })
  atBottom.value = true
}

watch(
  () =>
    [
      props.messages.length,
      props.messages[props.messages.length - 1]?.content.length ?? 0,
    ] as const,
  async ([length, contentLength], [prevLength, prevContentLength]) => {
    const hasNewMessage = length !== prevLength
    // 用户主动往上翻的时候，就不要把他拽回来了
    if (!hasNewMessage && !pinned) return
    if (!hasNewMessage && contentLength === prevContentLength) return

    await scrollToBottom()
    if (hasNewMessage) pinned = true
  },
)

// 切换会话时直接落到底部
watch(
  () => props.messages,
  () => {
    pinned = true
    void scrollToBottom()
  },
)
</script>

<template>
  <div class="messages-wrap">
    <div ref="scroller" class="messages" @scroll.passive="onScroll">
      <div class="messages__inner">
        <MessageItem
          v-for="(item, index) in messages"
          :key="item.id"
          :message="item"
          :waiting="props.waiting && index === messages.length - 1"
        />
      </div>
    </div>

    <div v-if="!atBottom" class="scroll-bottom-wrap">
      <button
        class="scroll-bottom"
        type="button"
        aria-label="回到最新"
        @click="backToBottom"
      >
        <AppIcon name="chevron" :size="18" />
      </button>
    </div>
  </div>
</template>
