<script setup lang="ts">
import { ref } from 'vue'
import AppIcon from './AppIcon.vue'
import TaskPlan from './TaskPlan.vue'
import { hideTooltip, showTooltip } from '../composables/useTooltip'
import type { TodoItem } from '../api/chat'

defineProps<{ open: boolean; plan: TodoItem[] }>()
const emit = defineEmits<{ close: []; 'resize-start': [event: PointerEvent] }>()

/** 面板里放多种视图，用 tab 平级切换 */
type Tab = 'tasks' | 'route'
const tab = ref<Tab>('tasks')

const tabs: { id: Tab; label: string }[] = [
  { id: 'tasks', label: '详情' },
  { id: 'route', label: '路线' },
]
</script>

<template>
  <aside class="panel" :class="{ 'panel--open': open }">
    <div class="panel__inner">
      <div class="panel__head">
        <div class="panel__tabs" role="tablist">
          <button
            v-for="item in tabs"
            :key="item.id"
            class="panel__tab"
            :class="{ 'is-active': tab === item.id }"
            type="button"
            role="tab"
            :aria-selected="tab === item.id"
            @click="tab = item.id"
          >
            {{ item.label }}
          </button>
        </div>

        <button
          class="rail-btn"
          type="button"
          aria-label="收起面板"
          @mouseenter="showTooltip($event, '收起面板')"
          @mouseleave="hideTooltip"
          @click="emit('close')"
        >
          <AppIcon name="close" :size="16" />
        </button>
      </div>

      <div class="panel__body">
        <template v-if="tab === 'tasks'">
          <TaskPlan v-if="plan.length" :items="plan" />

          <div v-else class="panel__empty">
            <span class="panel__empty-icon">
              <AppIcon name="list" :size="18" />
            </span>
            <p class="panel__empty-title">任务清单</p>
          </div>
        </template>

        <div v-else class="panel__empty">
          <span class="panel__empty-icon">
            <AppIcon name="pin" :size="18" />
          </span>
          <p class="panel__empty-title">路线图待接入</p>
        </div>
      </div>
    </div>

    <!-- 拖拽调宽 -->
    <div
      class="resizer resizer--left"
      @pointerdown="emit('resize-start', $event)"
    />
  </aside>
</template>
