<script setup lang="ts">
withDefaults(
  defineProps<{
    variant?: 'solid' | 'line' | 'quiet' | 'dark'
    type?: 'button' | 'submit'
    disabled?: boolean
    block?: boolean
    size?: 'md' | 'lg'
  }>(),
  { variant: 'line', type: 'button', disabled: false, block: false, size: 'md' },
)
</script>

<template>
  <button
    :type="type"
    :disabled="disabled"
    class="button"
    :class="[`button--${variant}`, `button--${size}`, { 'button--block': block }]"
  >
    <slot />
  </button>
</template>

<style scoped>
.button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--gap-2);
  min-height: var(--hit-min);
  padding: 0 1.125rem;
  border: 1px solid transparent;
  border-radius: var(--radius-control);
  font-size: var(--text-meta);
  font-weight: 600;
  letter-spacing: 0.02em;
  line-height: 1;
  white-space: nowrap;
  cursor: pointer;
  transition:
    background-color var(--dur-base) var(--ease),
    border-color var(--dur-base) var(--ease),
    color var(--dur-base) var(--ease),
    box-shadow var(--dur-base) var(--ease),
    transform var(--dur-fast) var(--ease);
}

.button--lg {
  min-height: 50px;
  padding: 0 1.5rem;
  font-size: var(--text-body);
  border-radius: 12px;
}

.button:disabled {
  cursor: not-allowed;
  opacity: 0.5;
  transform: none !important;
  box-shadow: none !important;
}

.button--block {
  width: 100%;
}

/* 主操作：深柏松绿 */
.button--solid {
  background-color: var(--signal);
  border-color: var(--signal);
  color: #f8f7f3;
  box-shadow: 0 1px 2px rgba(19, 28, 24, 0.14), inset 0 1px 0 rgba(255, 255, 255, 0.12);
}

.button--solid:hover:not(:disabled) {
  background-color: var(--signal-dark);
  border-color: var(--signal-dark);
  box-shadow: 0 6px 18px -4px rgba(27, 77, 62, 0.36);
  transform: translateY(-1px);
}

.button--solid:active:not(:disabled) {
  transform: translateY(0);
}

/* 奢华墨黑按钮（用于深色档案卡或高亮 CTA） */
.button--dark {
  background-color: var(--obsidian);
  border-color: var(--obsidian);
  color: var(--ink-on-dark);
  box-shadow: 0 2px 8px rgba(19, 28, 24, 0.2);
}

.button--dark:hover:not(:disabled) {
  background-color: var(--obsidian-soft);
  box-shadow: 0 8px 22px -6px rgba(19, 28, 24, 0.36);
  transform: translateY(-1px);
}

/* 次要操作：纯白瓷面 + 细边 */
.button--line {
  background-color: var(--sheet);
  border-color: var(--rule-mid);
  color: var(--ink);
  box-shadow: var(--shadow-xs);
}

.button--line:hover:not(:disabled) {
  background-color: var(--sheet-hover);
  border-color: var(--rule-strong);
  box-shadow: var(--shadow-sm);
}

.button--line:active:not(:disabled) {
  background-color: var(--sheet-subtle);
}

/* 第三级：轻量文字按钮 */
.button--quiet {
  padding: 0 0.75rem;
  color: var(--ink-mid);
}

.button--quiet:hover:not(:disabled) {
  color: var(--ink);
  background-color: rgba(21, 27, 24, 0.05);
}
</style>
