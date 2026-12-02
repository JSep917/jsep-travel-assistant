<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps<{
  mode: 'rename' | 'delete'
  title: string
}>()

const emit = defineEmits<{
  cancel: []
  confirm: [value: string]
}>()

const value = ref(props.title)
const inputEl = ref<HTMLInputElement | null>(null)

watch(
  () => props.title,
  (next) => {
    value.value = next
  },
)

function submit() {
  if (props.mode === 'rename') {
    const next = value.value.trim()
    if (!next) return
    emit('confirm', next)
    return
  }

  emit('confirm', props.title)
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    event.preventDefault()
    emit('cancel')
  }
}

onMounted(() => {
  document.addEventListener('keydown', onKeydown)

  if (props.mode === 'rename') {
    nextTick(() => {
      inputEl.value?.focus()
      inputEl.value?.select()
    })
  }
})

onBeforeUnmount(() => document.removeEventListener('keydown', onKeydown))
</script>

<template>
  <Teleport to="body">
    <div class="dialog" @click.self="emit('cancel')">
      <div class="dialog__card" role="dialog" aria-modal="true">
        <h2 class="dialog__title">
          {{ mode === 'rename' ? '重命名会话' : '删除会话' }}
        </h2>

        <label v-if="mode === 'rename'" class="dialog__label">
          <span>会话名称</span>
          <input
            ref="inputEl"
            v-model="value"
            class="dialog__input"
            type="text"
            maxlength="100"
            @keydown.enter.prevent="submit"
          />
        </label>

        <p v-else class="dialog__text">
          确定删除「{{ title }}」？删除后该会话的历史记录不可恢复。
        </p>

        <div class="dialog__actions">
          <button class="dialog__btn" type="button" @click="emit('cancel')">
            取消
          </button>
          <button
            class="dialog__btn dialog__btn--primary"
            :class="{ 'is-danger': mode === 'delete' }"
            type="button"
            :disabled="mode === 'rename' && !value.trim()"
            @click="submit"
          >
            {{ mode === 'rename' ? '保存' : '删除' }}
          </button>
        </div>
      </div>
    </div>
  </Teleport>
</template>
