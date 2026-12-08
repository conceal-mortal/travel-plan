<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    value: number
    ticks?: number
  }>(),
  { ticks: 10 },
)

const clamped = computed(() => Math.min(100, Math.max(0, props.value)))
</script>

<template>
  <div
    class="meter"
    role="progressbar"
    :aria-valuenow="Math.round(clamped)"
    aria-valuemin="0"
    aria-valuemax="100"
  >
    <div class="meter__track" aria-hidden="true">
      <span class="meter__fill" :style="{ width: `${clamped}%` }" />
    </div>
  </div>
</template>

<style scoped>
.meter {
  position: relative;
  width: 100%;
}

.meter__track {
  position: relative;
  height: 6px;
  border-radius: var(--radius-pill);
  background-color: rgba(255, 255, 255, 0.16);
  background-color: var(--sheet-subtle);
  overflow: hidden;
}

.meter__fill {
  display: block;
  height: 100%;
  border-radius: var(--radius-pill);
  background: linear-gradient(90deg, var(--signal) 0%, #2d7a62 72%, var(--brass) 100%);
  transition: width var(--dur-slow) var(--ease);
}
</style>
