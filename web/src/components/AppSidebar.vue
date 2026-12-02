<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import ThreadActionDialog from './ThreadActionDialog.vue'
import { hideTooltip, showTooltip } from '../composables/useTooltip'
import { useTheme } from '../composables/useTheme'
import { formatRelative } from '../utils/format'
import type { ThreadSummary } from '../api/chat'

defineProps<{
  threads: ThreadSummary[]
  activeId: string | null
  collapsed: boolean
  busy?: boolean
}>()

const emit = defineEmits<{
  'new-chat': []
  select: [id: string]
  rename: [id: string, title: string]
  remove: [id: string]
}>()

const menuId = ref<string | null>(null)
const menuPos = ref({ top: 0, right: 0 })
const dialog = ref<{ mode: 'rename' | 'delete'; item: ThreadSummary } | null>(null)

// 主题切换放在侧栏底部：顶栏只留结构和面板开关，三栏顶部更统一
const { theme, toggleTheme } = useTheme()

/** 相对时间要随时间走：每分钟刷新一次基准 */
const now = ref(Date.now())
let clock: number | undefined

/** 菜单用 fixed 定位，避免被列表的滚动容器裁掉 */
function placeMenu(event: MouseEvent) {
  const rect = (event.currentTarget as HTMLElement).getBoundingClientRect()
  const estimated = 92
  const openUp = rect.bottom + estimated > window.innerHeight - 8

  menuPos.value = {
    top: openUp ? rect.top - estimated - 6 : rect.bottom + 6,
    right: Math.max(8, window.innerWidth - rect.right),
  }
}

function toggleMenu(event: MouseEvent, id: string) {
  event.stopPropagation()

  if (menuId.value === id) {
    menuId.value = null
    return
  }

  placeMenu(event)
  menuId.value = id
}

function openDialog(mode: 'rename' | 'delete', item: ThreadSummary) {
  menuId.value = null
  dialog.value = { mode, item }
}

function closeDialog() {
  dialog.value = null
}

function confirmDialog(value: string) {
  const current = dialog.value
  if (!current) return

  dialog.value = null

  if (current.mode === 'rename') {
    emit('rename', current.item.id, value)
    return
  }

  emit('remove', current.item.id)
}

function closeMenus() {
  menuId.value = null
}

function onDocumentClick() {
  if (menuId.value) menuId.value = null
}

onMounted(() => {
  document.addEventListener('click', onDocumentClick)
  clock = window.setInterval(() => {
    now.value = Date.now()
  }, 60_000)
})

onBeforeUnmount(() => {
  document.removeEventListener('click', onDocumentClick)
  window.clearInterval(clock)
})
</script>

<template>
  <aside class="sidebar" :class="{ 'sidebar--collapsed': collapsed }">
    <div class="sidebar__head">
      <span class="sidebar__title">
        <span class="sidebar__brand">JSep</span>
        <span class="sidebar__sep">·</span>
        <span class="sidebar__product">Travel Assistant</span>
      </span>
    </div>

    <div class="sidebar__actions">
      <button
        class="new-chat"
        type="button"
        :aria-label="busy ? '正在生成，先停止再开新对话' : '新对话'"
        :disabled="busy"
        @click="emit('new-chat')"
      >
        <AppIcon name="plus" :size="16" />
        <span class="new-chat__label">新对话</span>
      </button>
    </div>

    <div class="sidebar__divider" />

    <nav class="sidebar__list" @scroll.passive="closeMenus">
      <div v-if="threads.length === 0" class="sidebar__empty">
        <AppIcon name="chat" :size="18" />
        <span>还没有会话</span>
      </div>

      <div
        v-for="item in threads"
        :key="item.id"
        class="conv-row"
        :class="{ 'is-active': item.id === activeId }"
      >
        <button
          type="button"
          class="conv"
          :disabled="busy"
          @click="emit('select', item.id)"
        >
          <span class="conv__head">
            <span class="conv__title">{{ item.title }}</span>
            <span class="conv__time">
              {{ formatRelative(item.updatedAt, now) }}
            </span>
          </span>
          <span v-if="item.preview" class="conv__preview">{{ item.preview }}</span>
        </button>

        <button
          class="conv__more"
          type="button"
          aria-label="会话操作"
          @mouseenter="showTooltip($event, '重命名 / 删除')"
          @mouseleave="hideTooltip"
          @click="toggleMenu($event, item.id)"
        >
          <AppIcon name="more" :size="16" />
        </button>

        <div
          v-if="menuId === item.id"
          class="conv__menu"
          :style="{ top: `${menuPos.top}px`, right: `${menuPos.right}px` }"
          @click.stop
        >
          <button
            class="conv__menu-item"
            type="button"
            @click="openDialog('rename', item)"
          >
            重命名
          </button>
          <button
            class="conv__menu-item is-danger"
            type="button"
            @click="openDialog('delete', item)"
          >
            删除
          </button>
        </div>
      </div>
    </nav>

    <div class="sidebar__footer">
      <button
        class="theme-btn"
        type="button"
        :aria-label="theme === 'dark' ? '切换到浅色模式' : '切换到深色模式'"
        @mouseenter="
          showTooltip($event, theme === 'dark' ? '切换到浅色模式' : '切换到深色模式')
        "
        @mouseleave="hideTooltip"
        @click="toggleTheme"
      >
        <AppIcon :name="theme === 'dark' ? 'sun' : 'moon'" :size="16" />
        <span class="theme-btn__label">
          {{ theme === 'dark' ? '浅色' : '深色' }}
        </span>
      </button>
    </div>

    <ThreadActionDialog
      v-if="dialog"
      :mode="dialog.mode"
      :title="dialog.item.title"
      @cancel="closeDialog"
      @confirm="confirmDialog"
    />
  </aside>
</template>
