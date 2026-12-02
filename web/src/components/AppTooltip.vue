<script setup lang="ts">
import { tooltip } from '../composables/useTooltip'
</script>

<template>
  <Teleport to="body">
    <div
      v-if="tooltip.visible"
      class="hovertip"
      :class="tooltip.above ? 'hovertip--above' : 'hovertip--below'"
      :style="{
        top: `${tooltip.top}px`,
        left: tooltip.left === null ? undefined : `${tooltip.left}px`,
        right: tooltip.right === null ? undefined : `${tooltip.right}px`,
        maxWidth: `${tooltip.maxWidth}px`,
      }"
    >
      {{ tooltip.text }}
    </div>
  </Teleport>
</template>
