<script setup lang="ts">
defineProps<{
  label: string
  htmlFor?: string
  hint?: string
  error?: string
  wide?: boolean
}>()
</script>

<template>
  <div class="field" :class="{ 'field--wide': wide }">
    <label class="field__label" :for="htmlFor">{{ label }}</label>
    <slot />
    <p v-if="error" class="field__error">{{ error }}</p>
    <p v-else-if="hint" class="field__hint">{{ hint }}</p>
  </div>
</template>

<style scoped>
.field {
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
  min-width: 0;
}

.field--wide {
  grid-column: 1 / -1;
}

.field__label {
  font-size: var(--text-meta);
  color: var(--ink);
  font-weight: 500;
  letter-spacing: 0.01em;
}

.field__hint,
.field__error {
  font-size: var(--text-xs);
  line-height: var(--leading-normal);
  margin: 0;
}

.field__hint {
  color: var(--ink-faint);
}

.field__error {
  color: var(--rust);
  font-weight: 500;
}
</style>
