<script setup lang="ts">
import AppIcon from './AppIcon.vue'
import ChatComposer from './ChatComposer.vue'

const emit = defineEmits<{ send: [text: string] }>()

const suggestions = [
  '帮我规划杭州一日游',
  '上海外滩到迪士尼怎么走最快',
  '北京周末两天，经典景点打卡',
  '帮我找附近评价不错的餐厅',
]
</script>

<template>
  <section class="empty">
    <div class="empty__inner">
      <h1 class="empty__title">今天想去哪儿？</h1>

      <ChatComposer variant="hero" @send="emit('send', $event)" />

      <div class="chips">
        <button
          v-for="item in suggestions"
          :key="item"
          class="chip"
          type="button"
          @click="emit('send', item)"
        >
          <AppIcon name="chat" :size="15" class="chip__icon" />
          <span>{{ item }}</span>
        </button>
      </div>
    </div>
  </section>
</template>
