<script setup lang="ts">
const model = defineModel<number>({ default: 0 })

withDefaults(
  defineProps<{
    id?: string
    min?: number
    max?: number
    step?: number
    unit?: string
  }>(),
  { min: undefined, max: undefined, step: 1, unit: '' },
)
</script>

<template>
  <div class="number">
    <input
      :id="id"
      v-model.number="model"
      class="number__input"
      type="number"
      inputmode="numeric"
      :min="min"
      :max="max"
      :step="step"
    />
    <span v-if="unit" class="number__unit meta">{{ unit }}</span>
  </div>
</template>

<style scoped>
.number {
  display: flex;
  align-items: center;
  gap: var(--gap-2);
}

.number__input {
  flex: 1 1 auto;
  min-width: 0;
  height: var(--hit-min);
  padding: 0 0.875rem;
  background-color: var(--sheet);
  border: 1px solid var(--rule-mid);
  border-radius: var(--radius-control);
  color: var(--ink);
  font-size: var(--text-body);
  font-variant-numeric: tabular-nums;
  box-shadow: var(--shadow-xs);
  transition:
    border-color var(--dur-base) var(--ease),
    box-shadow var(--dur-base) var(--ease);
}

.number__input:hover {
  border-color: var(--rule-strong);
}

.number__input:focus {
  outline: none;
  border-color: var(--signal);
  box-shadow: 0 0 0 3px rgba(27, 77, 62, 0.13);
}

.number__unit {
  flex: 0 0 auto;
}
</style>
