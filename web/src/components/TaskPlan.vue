<script setup lang="ts">
import { computed } from 'vue'
import type { TodoItem } from '../api/chat'
import AppIcon from './AppIcon.vue'

const props = defineProps<{ items: TodoItem[] }>()

const completed = computed(
  () => props.items.filter((item) => item.status === 'completed').length,
)

const percent = computed(() =>
  props.items.length === 0
    ? 0
    : Math.round((completed.value / props.items.length) * 100),
)
</script>

<template>
  <section class="plan">
    <!-- 标题已经在 tab 上，这里只留进度 -->
    <header class="plan__head">
      <div class="plan__bar">
        <span class="plan__bar-fill" :style="{ width: `${percent}%` }" />
      </div>
      <span class="plan__count">{{ completed }}/{{ items.length }}</span>
    </header>

    <ul class="plan__list">
      <li
        v-for="item in items"
        :key="item.id"
        class="plan__item"
        :class="`is-${item.status}`"
      >
        <span class="plan__mark">
          <AppIcon v-if="item.status === 'completed'" name="check" :size="12" />
          <AppIcon v-else-if="item.status === 'cancelled'" name="close" :size="12" />
          <span
            v-else-if="item.status === 'in_progress'"
            class="spinner spinner--sm"
          />
          <span v-else class="plan__dot" />
        </span>
        <span class="plan__text">{{ item.title }}</span>
      </li>
    </ul>
  </section>
</template>
