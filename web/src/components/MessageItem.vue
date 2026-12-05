<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import type { ChatMessage } from '../api/chat'
import AppIcon from './AppIcon.vue'
import AgentTimeline from './AgentTimeline.vue'
import MarkdownBody from './MarkdownBody.vue'

const props = withDefaults(
  defineProps<{ message: ChatMessage; waiting?: boolean }>(),
  { waiting: false },
)

const isUser = computed(() => props.message.role === 'user')
const isStreaming = computed(() => props.message.status === 'streaming')
const events = computed(() => props.message.events ?? [])

/** 是否有时间线（纯问答只有思考事件，不显示卡片，也不画分隔线） */
const hasTimeline = computed(
  () => isStreaming.value || events.value.some((event) => event.kind !== 'think'),
)

const copied = ref(false)
let timer: number | undefined

async function copy() {
  try {
    await navigator.clipboard.writeText(props.message.content)
    copied.value = true
    window.clearTimeout(timer)
    timer = window.setTimeout(() => {
      copied.value = false
    }, 1600)
  } catch {
    // 剪贴板不可用时静默失败
  }
}

onBeforeUnmount(() => window.clearTimeout(timer))
</script>

<template>
  <div class="msg" :class="isUser ? 'msg--user' : 'msg--assistant'">
    <template v-if="isUser">
      <div class="bubble">{{ message.content }}</div>
    </template>

    <template v-else>
      <div class="msg__body">
        <AgentTimeline
          :events="events"
          :active="isStreaming"
          :waiting="waiting"
          :stopped="message.stopped"
        />

        <div
          v-if="hasTimeline && (message.content || message.stopped)"
          class="msg__divider"
        />

        <MarkdownBody
          v-if="message.content"
          :content="message.content"
          :streaming="isStreaming"
        />

        <p v-if="message.stopped" class="msg__stopped">已停止生成</p>
        <div v-if="!isStreaming && message.content" class="msg__actions">
          <button class="action" type="button" @click="copy">
            <AppIcon :name="copied ? 'check' : 'copy'" :size="14" />
            {{ copied ? '已复制' : '复制' }}
          </button>
        </div>
      </div>
    </template>
  </div>
</template>
