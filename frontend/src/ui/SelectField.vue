<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import AppIcon from '@/components/AppIcon.vue'

interface Option {
  value: string
  label: string
  note?: string
}

const model = defineModel<string>({ default: '' })

const props = withDefaults(
  defineProps<{
    id?: string
    options: Option[]
    placeholder?: string
  }>(),
  { placeholder: '请选择' },
)

const open = ref(false)
const activeIndex = ref(-1)
const triggerRef = ref<HTMLButtonElement | null>(null)
const listRef = ref<HTMLElement | null>(null)

const selected = computed(
  () => props.options.find((item) => item.value === model.value) ?? null,
)

const label = computed(() => selected.value?.label ?? props.placeholder)

const openList = async () => {
  open.value = true
  activeIndex.value = Math.max(
    0,
    props.options.findIndex((item) => item.value === model.value),
  )
  await nextTick()
  listRef.value?.focus()
}

const closeList = (refocus = true) => {
  open.value = false
  if (refocus) triggerRef.value?.focus()
}

const choose = (value: string) => {
  model.value = value
  closeList()
}

const move = (delta: number) => {
  if (props.options.length === 0) return
  const next = activeIndex.value + delta
  activeIndex.value = Math.min(Math.max(next, 0), props.options.length - 1)
}

const onTriggerKeydown = (event: KeyboardEvent) => {
  if (['ArrowDown', 'ArrowUp', 'Enter', ' '].includes(event.key)) {
    event.preventDefault()
    void openList()
  }
}

const onListKeydown = (event: KeyboardEvent) => {
  if (event.key === 'ArrowDown') {
    event.preventDefault()
    move(1)
  } else if (event.key === 'ArrowUp') {
    event.preventDefault()
    move(-1)
  } else if (event.key === 'Home') {
    event.preventDefault()
    activeIndex.value = 0
  } else if (event.key === 'End') {
    event.preventDefault()
    activeIndex.value = props.options.length - 1
  } else if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault()
    const option = props.options[activeIndex.value]
    if (option) choose(option.value)
  } else if (event.key === 'Escape') {
    event.preventDefault()
    closeList()
  } else if (event.key === 'Tab') {
    closeList(false)
  }
}

const onDocumentPointerDown = (event: PointerEvent) => {
  const target = event.target as Node | null
  if (!target) return
  if (listRef.value?.contains(target) || triggerRef.value?.contains(target)) return
  open.value = false
}

watch(open, (value) => {
  if (value) {
    document.addEventListener('pointerdown', onDocumentPointerDown)
  } else {
    document.removeEventListener('pointerdown', onDocumentPointerDown)
  }
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onDocumentPointerDown)
})
</script>

<template>
  <div class="select">
    <button
      :id="id"
      ref="triggerRef"
      type="button"
      class="select__trigger"
      :class="{ 'is-open': open, 'is-empty': !selected }"
      aria-haspopup="listbox"
      :aria-expanded="open"
      @click="open ? closeList() : openList()"
      @keydown="onTriggerKeydown"
    >
      <span class="select__label">{{ label }}</span>
      <AppIcon name="down" :size="15" class="select__caret" />
    </button>

    <ul
      v-if="open"
      ref="listRef"
      class="select__list"
      role="listbox"
      tabindex="-1"
      @keydown="onListKeydown"
    >
      <li
        v-for="(option, index) in options"
        :key="option.value"
        class="select__option"
        :class="{
          'is-active': index === activeIndex,
          'is-selected': option.value === model,
        }"
        role="option"
        :aria-selected="option.value === model"
        @click="choose(option.value)"
        @mouseenter="activeIndex = index"
      >
        <span class="select__option-label">{{ option.label }}</span>
        <span class="select__option-right">
          <span v-if="option.note" class="select__option-note meta">
            {{ option.note }}
          </span>
          <AppIcon
            v-if="option.value === model"
            name="check"
            :size="14"
            class="select__check"
          />
        </span>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.select {
  position: relative;
}

.select__trigger {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-2);
  width: 100%;
  height: var(--hit-min);
  padding: 0 0.875rem;
  background-color: var(--sheet);
  border: 1px solid var(--rule-mid);
  border-radius: var(--radius-control);
  color: var(--ink);
  font-size: var(--text-body);
  text-align: left;
  box-shadow: var(--shadow-xs);
  transition:
    border-color var(--dur-base) var(--ease),
    box-shadow var(--dur-base) var(--ease);
}

.select__trigger:hover {
  border-color: var(--rule-strong);
}

.select__trigger.is-open {
  border-color: var(--signal);
  box-shadow: 0 0 0 3px rgba(27, 77, 62, 0.13);
}

.select__trigger.is-empty .select__label {
  color: var(--ink-faint);
}

.select__label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.select__caret {
  flex: 0 0 auto;
  color: var(--ink-faint);
  transition: transform var(--dur-base) var(--ease);
}

.select__trigger.is-open .select__caret {
  transform: rotate(180deg);
  color: var(--signal);
}

.select__list {
  position: absolute;
  top: calc(100% + 6px);
  left: 0;
  right: 0;
  z-index: 40;
  max-height: 280px;
  overflow-y: auto;
  padding: 6px;
  margin: 0;
  list-style: none;
  background-color: var(--sheet);
  border: 1px solid var(--rule-mid);
  border-radius: 12px;
  box-shadow: var(--shadow-md);
}

.select__list:focus {
  outline: none;
}

.select__option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-2);
  padding: 0.625rem 0.75rem;
  border-radius: 8px;
  cursor: pointer;
  font-size: var(--text-body);
  transition: background-color var(--dur-fast) var(--ease);
}

.select__option.is-active {
  background-color: var(--sheet-hover);
}

.select__option.is-selected {
  background-color: var(--signal-tint);
}

.select__option.is-selected .select__option-label {
  color: var(--signal);
  font-weight: 600;
}

.select__option-right {
  display: inline-flex;
  align-items: center;
  gap: var(--gap-2);
}

.select__check {
  color: var(--signal);
}
</style>
