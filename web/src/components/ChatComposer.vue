<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'
import AppIcon from './AppIcon.vue'

const props = withDefaults(
  defineProps<{
    streaming?: boolean
    disabled?: boolean
    variant?: 'dock' | 'hero'
  }>(),
  {
    streaming: false,
    disabled: false,
    variant: 'dock',
  },
)

const emit = defineEmits<{
  send: [text: string]
  stop: []
}>()

const text = ref('')
const ta = ref<HTMLTextAreaElement | null>(null)

/** 跟着内容长高，最多到 200px，再高就内部滚动 */
function resize() {
  const el = ta.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 200)}px`
}

function submit() {
  const value = text.value.trim()
  if (!value || props.streaming || props.disabled) return

  emit('send', value)
  text.value = ''
  nextTick(() => {
    resize()
    ta.value?.focus()
  })
}

function onKeydown(event: KeyboardEvent) {
  // 输入法组字过程中的回车不发送
  if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return
  event.preventDefault()
  submit()
}

onMounted(() => {
  resize()
  ta.value?.focus()
})
</script>

<template>
  <form class="composer" @submit.prevent="submit">
    <div class="composer__box" :class="{ 'composer__box--hero': variant === 'hero' }">
      <textarea
        ref="ta"
        v-model="text"
        class="composer__input"
        rows="1"
        :placeholder="
          variant === 'hero'
            ? '问路线、找餐馆，或者让我排个行程'
            : '继续问，或让我改行程'
        "
        aria-label="输入消息"
        :disabled="disabled"
        @input="resize"
        @keydown="onKeydown"
      />

      <div class="composer__bar">
        <button
          v-if="streaming"
          class="send-btn"
          type="button"
          aria-label="停止生成"
          @click="emit('stop')"
        >
          <AppIcon name="stop" :size="15" />
        </button>
        <button
          v-else
          class="send-btn"
          type="submit"
          aria-label="发送"
          :disabled="!text.trim() || disabled"
        >
          <AppIcon name="send" :size="18" />
        </button>
      </div>
    </div>
  </form>
</template>
