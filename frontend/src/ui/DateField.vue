<script setup lang="ts">
const model = defineModel<string>({ default: '' })

withDefaults(
  defineProps<{
    id?: string
    min?: string
    max?: string
  }>(),
  {},
)
</script>

<template>
  <input
    :id="id"
    v-model="model"
    class="date"
    type="date"
    :min="min"
    :max="max"
  />
</template>

<style scoped>
.date {
  width: 100%;
  height: var(--hit-min);
  padding: 0 0.875rem;
  background-color: var(--sheet);
  border: 1px solid var(--rule-mid);
  border-radius: var(--radius-control);
  color: var(--ink);
  font-size: var(--text-body);
  font-variant-numeric: tabular-nums;
  box-shadow: var(--shadow-xs);
  -webkit-appearance: none;
  appearance: none;
  transition:
    border-color var(--dur-base) var(--ease),
    box-shadow var(--dur-base) var(--ease);
}

.date:hover {
  border-color: var(--rule-strong);
}

.date:focus {
  outline: none;
  border-color: var(--signal);
  box-shadow: 0 0 0 3px rgba(27, 77, 62, 0.13);
}

.date::-webkit-calendar-picker-indicator {
  cursor: pointer;
  opacity: 0.55;
  transition: opacity var(--dur-base) var(--ease);
}

.date::-webkit-calendar-picker-indicator:hover {
  opacity: 1;
}
</style>
