<script setup lang="ts">
import { toast, toastItems } from './toast'

const onDismiss = (id: number) => {
  toast.dismiss(id)
}
</script>

<template>
  <div class="toast-host" role="status" aria-live="polite">
    <TransitionGroup name="toast-fade">
      <button
        v-for="item in toastItems"
        :key="item.id"
        type="button"
        class="toast"
        :class="`toast--${item.tone}`"
        @click="onDismiss(item.id)"
      >
        <span class="toast__dot" aria-hidden="true" />
        <span class="toast__text">{{ item.text }}</span>
      </button>
    </TransitionGroup>
  </div>
</template>

<style scoped>
.toast-host {
  position: fixed;
  left: 50%;
  bottom: var(--gap-6);
  z-index: 200;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--gap-2);
  transform: translateX(-50%);
  pointer-events: none;
  padding-bottom: env(safe-area-inset-bottom, 0);
}

.toast {
  pointer-events: auto;
  display: inline-flex;
  align-items: center;
  gap: 0.625rem;
  max-width: min(92vw, 420px);
  padding: 0.7rem 1.125rem;
  border-radius: var(--radius-pill);
  border: 1px solid rgba(255, 255, 255, 0.12);
  background-color: var(--obsidian);
  color: var(--ink-on-dark);
  font-size: var(--text-meta);
  font-weight: 500;
  line-height: 1.45;
  text-align: left;
  box-shadow: var(--shadow-lg);
  cursor: pointer;
}

.toast__dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex-shrink: 0;
}

.toast--info .toast__dot {
  background-color: var(--brass-light);
}

.toast--success .toast__dot {
  background-color: #4eb889;
}

.toast--warn .toast__dot {
  background-color: #e26d77;
}

.toast-fade-enter-active,
.toast-fade-leave-active {
  transition:
    opacity var(--dur-base) var(--ease),
    transform var(--dur-base) var(--ease);
}

.toast-fade-enter-from,
.toast-fade-leave-to {
  opacity: 0;
  transform: translateY(10px) scale(0.97);
}

@media (max-width: 768px) {
  .toast-host {
    bottom: var(--gap-4);
    left: var(--gap-4);
    right: var(--gap-4);
    transform: none;
    align-items: stretch;
  }

  .toast {
    max-width: none;
    justify-content: center;
  }
}
</style>
