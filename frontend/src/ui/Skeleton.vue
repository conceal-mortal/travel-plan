<script setup lang="ts">
withDefaults(
  defineProps<{
    lines?: number
    height?: string
  }>(),
  { lines: 3, height: '' },
)
</script>

<template>
  <div class="skeleton" :style="height ? { height } : undefined" aria-hidden="true">
    <span
      v-for="index in lines"
      :key="index"
      class="skeleton__line"
      :style="{ width: index === lines ? '62%' : '100%' }"
    />
  </div>
</template>

<style scoped>
.skeleton {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  width: 100%;
  padding: var(--gap-4) 0;
}

.skeleton__line {
  display: block;
  height: 11px;
  border-radius: 999px;
  background: linear-gradient(
    90deg,
    rgba(21, 27, 24, 0.06) 25%,
    rgba(21, 27, 24, 0.11) 50%,
    rgba(21, 27, 24, 0.06) 75%
  );
  background-size: 200% 100%;
  animation: skeleton-shimmer 1.8s ease-in-out infinite;
}

@keyframes skeleton-shimmer {
  0% {
    background-position: 200% 0;
  }
  100% {
    background-position: -200% 0;
  }
}
</style>
