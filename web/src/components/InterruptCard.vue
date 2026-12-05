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

// 后端给了人话说明就用它，没给退回工具名
const toolTitle = computed(() => {
  if (props.payload.type !== 'tool_approval') return ''
  return props.payload.title || props.payload.tool
})

const agentName = computed(() =>
  props.payload.type === 'tool_approval' ? (props.payload.agent ?? '') : '',
)

const argsText = computed(() => {
  if (props.payload.type !== 'tool_approval' || !props.payload.args) return ''

  const raw = JSON.stringify(props.payload.args, null, 2) ?? ''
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
    // 一个都没填时不能发空对象：LangGraph 会把它当成"没有 resume 值"，
    // 于是中断重新抛出、卡片又弹一次
    emit('submit', Object.keys(filled).length ? filled : { skipped: true })
    return
  }

  emit('submit', { approval: true })
}

function reject() {
  if (props.busy) return
  emit('submit', { approval: false })
}
</script>

<template>
  <div class="interrupt">
    <div class="interrupt__head">
      <AppIcon name="alert" :size="15" />
      <span>{{ payload.type === 'inquire' ? '需要你补充信息' : '需要你确认' }}</span>
    </div>

    <template v-if="payload.type === 'inquire'">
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
      <p class="interrupt__title">{{ toolTitle }}</p>
      <p class="interrupt__meta">
        <template v-if="agentName">{{ agentName }} 请求执行</template>
        <template v-else>主流程请求执行</template>
        · <code>{{ payload.tool }}</code>
      </p>

      <pre v-if="argsText" class="interrupt__payload">{{ argsText }}</pre>

      <div class="interrupt__actions">
        <button
          class="interrupt__primary"
          type="button"
          :disabled="busy"
          @click="submit"
        >
          允许执行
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
