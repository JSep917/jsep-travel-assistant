<script setup lang="ts">
import AppIcon from './AppIcon.vue'
import { hideTooltip, showTooltip } from '../composables/useTooltip'

withDefaults(
  defineProps<{ title: string; asideOpen: boolean; collapsed?: boolean }>(),
  { collapsed: false },
)

const emit = defineEmits<{
  'toggle-sidebar': []
  'toggle-aside': []
  'toggle-collapse': []
}>()
</script>

<template>
  <header class="header">
    <button
      class="icon-btn menu-btn"
      type="button"
      aria-label="打开侧边栏"
      @click="emit('toggle-sidebar')"
    >
      <AppIcon name="menu" />
    </button>

    <button
      class="icon-btn collapse-btn"
      type="button"
      :aria-expanded="!collapsed"
      :aria-label="collapsed ? '展开侧边栏' : '收起侧边栏'"
      @mouseenter="showTooltip($event, collapsed ? '展开侧边栏' : '收起侧边栏')"
      @mouseleave="hideTooltip"
      @click="emit('toggle-collapse')"
    >
      <AppIcon name="panel" :size="18" />
    </button>

    <div class="header__title">
      <span>{{ title }}</span>
    </div>

    <div class="header__spacer" />

    <button
      class="icon-btn"
      :class="{ 'is-active': asideOpen }"
      type="button"
      :aria-pressed="asideOpen"
      :aria-label="asideOpen ? '收起面板' : '展开面板'"
      @mouseenter="showTooltip($event, asideOpen ? '收起面板' : '展开面板')"
      @mouseleave="hideTooltip"
      @click="emit('toggle-aside')"
    >
      <AppIcon name="panel-right" />
    </button>
  </header>
</template>
