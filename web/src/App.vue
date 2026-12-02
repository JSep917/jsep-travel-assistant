<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import AppSidebar from './components/AppSidebar.vue'
import ChatComposer from './components/ChatComposer.vue'
import ChatHeader from './components/ChatHeader.vue'
import ChatMessages from './components/ChatMessages.vue'
import EmptyState from './components/EmptyState.vue'
import InterruptCard from './components/InterruptCard.vue'
import AppTooltip from './components/AppTooltip.vue'
import TaskPanel from './components/TaskPanel.vue'
import { useChat } from './composables/useChat'
import { useResize } from './composables/useResize'

const {
  messages,
  plan,
  threads,
  threadId,
  isStreaming,
  errorText,
  pendingInterrupt,
  isEmpty,
  send,
  stop,
  respondInterrupt,
  newThread,
  loadThread,
  restoreLastThread,
  rename,
  remove,
  refreshThreads,
} = useChat()

const sidebarOpen = ref(false)

// 两侧栏可拖拽调宽：现在的宽度是最窄，另设上限
const { width: sidebarWidth, onPointerDown: onSidebarResize } = useResize({
  initial: 264,
  min: 264,
  max: 460,
  dir: 1,
  storageKey: 'vue-chat-sidebar-width',
})

const { width: panelWidth, onPointerDown: onPanelResize } = useResize({
  initial: 320,
  min: 320,
  max: 560,
  dir: -1,
  storageKey: 'vue-chat-panel-width',
})

const COLLAPSE_KEY = 'vue-chat-sidebar-collapsed'

function readCollapsed(): boolean {
  try {
    return localStorage.getItem(COLLAPSE_KEY) === '1'
  } catch {
    return false
  }
}

const collapsed = ref(readCollapsed())

const ASIDE_KEY = 'vue-chat-aside-open'

function readAside(): boolean {
  try {
    return localStorage.getItem(ASIDE_KEY) === '1'
  } catch {
    return false
  }
}

const asideOpen = ref(readAside())

const headerTitle = computed(
  () => threads.value.find((item) => item.id === threadId.value)?.title ?? '新对话',
)

function toggleCollapse() {
  if (window.matchMedia('(max-width: 880px)').matches) {
    sidebarOpen.value = false
    return
  }

  collapsed.value = !collapsed.value
  try {
    localStorage.setItem(COLLAPSE_KEY, collapsed.value ? '1' : '0')
  } catch {
    // 存不进去也不影响使用
  }
}

function toggleAside() {
  asideOpen.value = !asideOpen.value
  try {
    localStorage.setItem(ASIDE_KEY, asideOpen.value ? '1' : '0')
  } catch {
    // 存不进去也不影响使用
  }
}

function startNewChat() {
  // 生成中不让切走，否则会打断一轮还没写完的对话
  if (isStreaming.value) return

  newThread()
  sidebarOpen.value = false
}

function openConversation(id: string) {
  if (isStreaming.value) return

  void loadThread(id)
  sidebarOpen.value = false
}

onMounted(async () => {
  await refreshThreads()
  await restoreLastThread()
})
</script>

<template>
  <div
    class="app"
    :class="{ 'sidebar-open': sidebarOpen }"
    :style="{
      '--sidebar-w': `${sidebarWidth}px`,
      '--panel-w': `${panelWidth}px`,
    }"
  >
    <AppSidebar
      :threads="threads"
      :active-id="threadId"
      :collapsed="collapsed"
      :busy="isStreaming"
      @new-chat="startNewChat"
      @select="openConversation"
      @rename="rename"
      @remove="remove"
    />

    <div v-if="sidebarOpen" class="scrim" @click="sidebarOpen = false" />

    <main class="main">
      <!-- 拖拽调宽放在主区域这侧，避免压住侧栏的滚动条 -->
      <div
        v-if="!collapsed"
        class="resizer resizer--main"
        @pointerdown="onSidebarResize"
      />

      <ChatHeader
        :title="headerTitle"
        :aside-open="asideOpen"
        :collapsed="collapsed"
        @toggle-sidebar="sidebarOpen = !sidebarOpen"
        @toggle-collapse="toggleCollapse"
        @toggle-aside="toggleAside"
      />

      <EmptyState v-if="isEmpty" @send="send" />

      <template v-else>
        <ChatMessages :messages="messages" :waiting="Boolean(pendingInterrupt)" />

        <div class="dock">
          <div class="dock__inner">
            <InterruptCard
              v-if="pendingInterrupt"
              :payload="pendingInterrupt"
              :busy="isStreaming"
              @submit="respondInterrupt"
            />

            <p v-if="errorText" class="error-bar">{{ errorText }}</p>

            <ChatComposer
              :streaming="isStreaming"
              :disabled="Boolean(pendingInterrupt)"
              @send="send"
              @stop="stop"
            />
          </div>
        </div>
      </template>
    </main>

    <TaskPanel
      :open="asideOpen"
      :plan="plan"
      @close="asideOpen = false"
      @resize-start="onPanelResize"
    />

    <AppTooltip />
  </div>
</template>
