<script setup lang="ts">
import AppIcon from '@/components/AppIcon.vue'
import type { IconName } from '@/components/AppIcon.vue'

interface Option {
  value: string
  label: string
  icon: IconName
}

const model = defineModel<string[]>({ default: () => [] })

defineProps<{ options: Option[] }>()

const toggle = (value: string) => {
  const next = model.value.includes(value)
    ? model.value.filter((item) => item !== value)
    : [...model.value, value]
  model.value = next
}
</script>

<template>
  <div class="toggles" role="group">
    <label
      v-for="option in options"
      :key="option.value"
      class="toggle"
      :class="{ 'is-on': model.includes(option.value) }"
    >
      <input
        class="toggle__input"
        type="checkbox"
        :value="option.value"
        :checked="model.includes(option.value)"
        @change="toggle(option.value)"
      />
      <span class="toggle__icon">
        <AppIcon :name="option.icon" :size="16" />
      </span>
      <span class="toggle__text">{{ option.label }}</span>
      <span v-if="model.includes(option.value)" class="toggle__check" aria-hidden="true">
        <AppIcon name="check" :size="13" :stroke-width="2.4" />
      </span>
    </label>
  </div>
</template>

<style scoped>
.toggles {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.625rem;
}

.toggle {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 0.55rem;
  min-height: 46px;
  padding: 0 0.875rem;
  background-color: var(--sheet);
  border: 1px solid var(--rule-mid);
  border-radius: 12px;
  color: var(--ink-mid);
  font-size: var(--text-meta);
  font-weight: 500;
  cursor: pointer;
  user-select: none;
  box-shadow: var(--shadow-xs);
  transition:
    border-color var(--dur-base) var(--ease),
    background-color var(--dur-base) var(--ease),
    color var(--dur-base) var(--ease),
    box-shadow var(--dur-base) var(--ease),
    transform var(--dur-fast) var(--ease);
}

.toggle:hover {
  border-color: var(--rule-strong);
  color: var(--ink);
  transform: translateY(-1px);
  box-shadow: var(--shadow-sm);
}

.toggle:focus-within {
  outline: 2px solid var(--signal);
  outline-offset: 2px;
}

.toggle.is-on {
  background-color: var(--signal-tint);
  border-color: var(--signal);
  color: var(--signal-dark);
  box-shadow: inset 0 0 0 1px rgba(27, 77, 62, 0.14);
}

.toggle__input {
  position: absolute;
  width: 1px;
  height: 1px;
  margin: -1px;
  padding: 0;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

.toggle__icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--ink-faint);
  transition: color var(--dur-fast) var(--ease);
}

.toggle:hover .toggle__icon {
  color: var(--ink);
}

.toggle.is-on .toggle__icon {
  color: var(--signal);
}

.toggle__text {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.toggle__check {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background-color: var(--signal);
  color: #fff;
  flex-shrink: 0;
}

@media (max-width: 640px) {
  .toggles {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
