<script setup lang="ts">
withDefaults(
  defineProps<{
    tone?: 'note' | 'warn'
    title?: string
  }>(),
  { tone: 'note', title: '' },
)
</script>

<template>
  <div class="notice" :class="`notice--${tone}`">
    <p v-if="title" class="notice__title">{{ title }}</p>
    <div class="notice__body">
      <slot />
    </div>
  </div>
</template>

<style scoped>
.notice {
  padding: 0.9rem 1.125rem;
  border-radius: 12px;
  border: 1px solid transparent;
  border-left-width: 3px;
  font-size: var(--text-meta);
  line-height: var(--leading-normal);
}

.notice--note {
  background-color: var(--signal-tint);
  border-color: var(--signal-border);
  border-left-color: var(--signal);
  color: var(--ink);
}

.notice--warn {
  background-color: var(--rust-tint);
  border-color: var(--rust-border);
  border-left-color: var(--rust);
  color: var(--ink);
}

.notice__title {
  margin: 0 0 0.25rem;
  font-weight: 600;
  color: var(--ink);
}

.notice--warn .notice__title {
  color: var(--rust);
}

.notice__body :deep(ul) {
  margin: 0;
  padding-left: 1.15em;
  list-style: disc;
}

.notice__body :deep(li + li) {
  margin-top: 0.25rem;
}
</style>
