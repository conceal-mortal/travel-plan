<script setup lang="ts">
const model = defineModel<string>({ default: '' })

withDefaults(
  defineProps<{
    id?: string
    placeholder?: string
    maxlength?: number
    type?: string
    readonly?: boolean
    autocomplete?: string
  }>(),
  { type: 'text', maxlength: undefined },
)
</script>

<template>
  <div class="input-wrap">
    <input
      :id="id"
      v-model="model"
      class="input"
      :type="type"
      :placeholder="placeholder"
      :maxlength="maxlength"
      :readonly="readonly"
      :autocomplete="autocomplete"
    />
    <span v-if="maxlength" class="input__count num">
      {{ model.length }}/{{ maxlength }}
    </span>
  </div>
</template>

<style scoped>
.input-wrap {
  position: relative;
  display: flex;
  align-items: center;
  gap: var(--gap-2);
}

.input {
  flex: 1 1 auto;
  min-width: 0;
  height: var(--hit-min);
  padding: 0 0.875rem;
  background-color: var(--sheet);
  border: 1px solid var(--rule-mid);
  border-radius: var(--radius-control);
  color: var(--ink);
  font-size: var(--text-body);
  box-shadow: var(--shadow-xs);
  transition:
    border-color var(--dur-base) var(--ease),
    box-shadow var(--dur-base) var(--ease),
    background-color var(--dur-base) var(--ease);
}

.input::placeholder {
  color: var(--ink-faint);
  opacity: 0.78;
}

.input:hover {
  border-color: var(--rule-strong);
}

.input:focus {
  outline: none;
  border-color: var(--signal);
  box-shadow: 0 0 0 3px rgba(27, 77, 62, 0.13);
}

.input:read-only {
  color: var(--ink-mid);
  background-color: var(--sheet-subtle);
}

.input__count {
  flex: 0 0 auto;
  font-size: var(--text-xs);
  color: var(--ink-faint);
}
</style>
