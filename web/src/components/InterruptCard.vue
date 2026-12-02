<script setup lang="ts">
import { computed, reactive, watch } from 'vue'
import type { InterruptPayload } from '../api/chat'
import AppIcon from './AppIcon.vue'

const props = defineProps<{ payload: InterruptPayload; busy: boolean }>()
const emit = defineEmits<{ submit: [value: unknown] }>()

const values = reactive<Record<string, string>>({})

const details = computed(() =>
  props.payload.type === 'inquire' ? props.payload.details : [],
)

const subagentName = computed(() =>
  props.payload.type === 'subagent_approval' ? props.payload.subagent : '',
)

const payloadText = computed(() => {
  if (props.payload.type !== 'subagent_approval') return ''
  const raw = JSON.stringify(props.payload.payload, null, 2) ?? ''
  return raw.length > 500 ? `${raw.slice(0, 500)}…` : raw
})

watch(
  () => props.payload,
  (payload) => {
    Object.keys(values).forEach((key) => delete values[key])

    if (payload.type === 'inquire') {
      payload.details.forEach((detail) => {
        values[detail.field] = ''
      })
    }
  },
  { immediate: true },
)

type Detail = { field: string; question: string; required?: boolean }

/**
 * 后端给了 required 就以它为准；
 * 没给（老版本后端）就看文案里有没有「可选 / 选填」。
 */
function isRequired(detail: Detail): boolean {
  if (detail.required === false) return false
  if (detail.required === true) return true
  return !/可选|选填|optional/i.test(`${detail.field} ${detail.question}`)
}

const canSubmit = computed(() => {
  if (props.payload.type !== 'inquire') return true
  if (details.value.length === 0) return true

  return details.value.every(
    (detail) =>
      !isRequired(detail) || (values[detail.field] ?? '').trim().length > 0,
  )
})

function submit() {
  if (props.busy || !canSubmit.value) return

  if (props.payload.type === 'inquire') {
    // 空着的可选字段不带过去，免得给模型一堆空串
    const filled: Record<string, string> = {}
    for (const detail of details.value) {
      const value = (values[detail.field] ?? '').trim()
      if (value) filled[detail.field] = value
    }
    emit('submit', filled)
    return
  }

  emit('submit', { approved: true })
}

function reject() {
  if (props.busy) return
  emit('submit', { approved: false })
}
</script>

<template>
  <div class="interrupt">
    <div class="interrupt__head">
      <AppIcon name="alert" :size="15" />
      <span>需要你确认</span>
    </div>

    <template v-if="payload.type === 'inquire'">
      <p class="interrupt__hint">Agent 缺少必要信息，补充后它会继续执行。</p>

      <label
        v-for="(detail, index) in details"
        :key="detail.field"
        class="interrupt__field"
      >
        <span class="interrupt__label">
          {{ detail.question || detail.field }}
          <span v-if="!isRequired(detail)" class="interrupt__optional">可选</span>
        </span>
        <input
          :id="`interrupt-${index}`"
          v-model="values[detail.field]"
          class="interrupt__input"
          type="text"
          :placeholder="detail.field"
          @keydown.enter.prevent="submit"
        />
      </label>

      <button
        class="interrupt__primary"
        type="button"
        :disabled="busy || !canSubmit"
        @click="submit"
      >
        提交并继续
      </button>
    </template>

    <template v-else>
      <p class="interrupt__hint">
        子 Agent <code>{{ subagentName }}</code> 请求执行，需要你确认。
      </p>

      <pre v-if="payloadText" class="interrupt__payload">{{ payloadText }}</pre>

      <div class="interrupt__actions">
        <button
          class="interrupt__primary"
          type="button"
          :disabled="busy"
          @click="submit"
        >
          同意执行
        </button>
        <button
          class="interrupt__ghost"
          type="button"
          :disabled="busy"
          @click="reject"
        >
          拒绝
        </button>
      </div>
    </template>
  </div>
</template>
