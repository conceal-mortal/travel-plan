import { readonly, ref } from 'vue'

/**
 * 轻量提示（替代 ant-design-vue 的 `message`）。
 *
 * 为什么自己写：`message` 是 antd 的全局单例，去掉 antd 后需要等价能力。
 * 这里用一个模块级数组 + 一个宿主组件（ToastHost.vue），
 * 任何地方 import `toast` 就能调用，不需要 provide/inject 或事件总线。
 *
 * 交互决定：
 * - 自动消失（默认 2.6s），因为这些都是「操作已生效」的回执，不需要用户处理。
 * - 需要用户处理的错误不走 toast，直接渲染在页面里（例如地图错误、行程生成失败）。
 * - 最多同时显示 3 条，超出时挤掉最旧的，避免刷屏。
 */

export type ToastTone = 'info' | 'success' | 'warn'

export interface ToastItem {
  id: number
  tone: ToastTone
  text: string
}

const MAX_VISIBLE = 3
const DEFAULT_DURATION = 2600

const items = ref<ToastItem[]>([])
let nextId = 1

/** 移除一条（供宿主组件在定时器或点击关闭时调用） */
function dismiss(id: number): void {
  items.value = items.value.filter((item) => item.id !== id)
}

function push(text: string, tone: ToastTone, duration: number): number {
  const id = nextId++
  items.value = [...items.value, { id, tone, text }]

  // 超出上限时挤掉最旧的
  if (items.value.length > MAX_VISIBLE) {
    items.value = items.value.slice(items.value.length - MAX_VISIBLE)
  }

  if (duration > 0) {
    window.setTimeout(() => dismiss(id), duration)
  }
  return id
}

export const toast = {
  info(text: string, duration = DEFAULT_DURATION): number {
    return push(text, 'info', duration)
  },
  success(text: string, duration = DEFAULT_DURATION): number {
    return push(text, 'success', duration)
  },
  warn(text: string, duration = DEFAULT_DURATION): number {
    return push(text, 'warn', duration)
  },
  dismiss
}

/** 供宿主组件只读消费 */
export const toastItems = readonly(items)
