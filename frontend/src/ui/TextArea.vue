<script setup lang="ts">
const model = defineModel<string>({ default: '' })

withDefaults(
  defineProps<{
    id?: string
    placeholder?: string
    rows?: number
    maxlength?: number
  }>(),
  { rows: 3, maxlength: undefined },
)
</script>

<template>
  <div class="textarea-wrap">
    <textarea
      :id="id"
      v-model="model"
      class="textarea"
      :rows="rows"
      :placeholder="placeholder"
      :maxlength="maxlength"
    />
    <span v-if="maxlength" class="textarea__count num">
      {{ model.length }} / {{ maxlength }}
    </span>
  </div>
</template>

<style scoped>
.textarea-wrap {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
}

.textarea {
  width: 100%;
  min-height: 92px;
  padding: 0.75rem 0.875rem;
  background-color: var(--sheet);
  border: 1px solid var(--rule-mid);
  border-radius: var(--radius-control);
  color: var(--ink);
  font-size: var(--text-body);
  line-height: var(--leading-normal);
  resize: vertical;
  box-shadow: var(--shadow-xs);
  transition:
    border-color var(--dur-base) var(--ease),
    box-shadow var(--dur-base) var(--ease);
}

.textarea::placeholder {
  color: var(--ink-faint);
  opacity: 0.78;
}

.textarea:hover {
  border-color: var(--rule-strong);
}

.textarea:focus {
  outline: none;
  border-color: var(--signal);
  box-shadow: 0 0 0 3px rgba(27, 77, 62, 0.13);
}

.textarea__count {
  align-self: flex-end;
  font-size: var(--text-xs);
  color: var(--ink-faint);
}
</style>
