import { ref } from 'vue'

export type ToastTone = 'info' | 'success' | 'warn'
export interface ToastItem { id: number; tone: ToastTone; text: string }

export const toastItems = ref<ToastItem[]>([])
let nextId = 1

function push(tone: ToastTone, text: string, duration = 3200): number {
  const id = nextId++
  toastItems.value = [...toastItems.value, { id, tone, text }]
  if (duration > 0) window.setTimeout(() => dismiss(id), duration)
  return id
}

function dismiss(id: number): void {
  toastItems.value = toastItems.value.filter((i) => i.id !== id)
}

export const toast = {
  info: (text: string, duration = 3200) => push('info', text, duration),
  success: (text: string, duration = 2800) => push('success', text, duration),
  warn: (text: string, duration = 4200) => push('warn', text, duration),
  dismiss,
}
