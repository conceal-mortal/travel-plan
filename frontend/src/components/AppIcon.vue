<script lang="ts">
/**
 * 统一的线性图标路径表（24×24 网格）。
 */
export const ICON_PATHS = {
  /** 返回 */
  back: ['M15 18l-6-6 6-6'],
  /** 左箭头 */
  'chevron-left': ['M15 18l-6-6 6-6'],
  /** 右箭头 */
  'chevron-right': ['M9 18l6-6-6-6'],
  /** 编辑 */
  edit: ['M12 20h9', 'M16.5 3.5a2.121 2.121 0 013 3L7 19l-4 1 1-4L16.5 3.5z'],
  /** 导出/下载 */
  download: ['M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4', 'M7 10l5 5 5-5', 'M12 15V3'],
  /** 向上 */
  up: ['M18 15l-6-6-6 6'],
  /** 向下 */
  down: ['M6 9l6 6 6-6'],
  /** 关闭 */
  close: ['M18 6L6 18', 'M6 6l12 12'],
  /** 勾选 */
  check: ['M20 6L9 17l-5-5'],
  /** 定位/地图针 */
  pin: ['M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0118 0z', 'M12 13a3 3 0 100-6 3 3 0 000 6z'],
  /** 指南针（品牌 / 探索） */
  compass: [
    'M12 22a10 10 0 100-20 10 10 0 000 20z',
    'M16.24 7.76l-2.12 6.36-6.36 2.12 2.12-6.36 6.36-2.12z',
  ],
  /** 星芒（智能编排） */
  sparkles: [
    'M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3z',
    'M19 3v3',
    'M17.5 4.5h3',
    'M5 17v3',
    'M3.5 18.5h3',
  ],
  /** 地图 */
  map: ['M9 20l-6 3V6l6-3 6 3 6-3v17l-6 3-6-3z', 'M9 3v17', 'M15 6v17'],
  /** 概览/列表 */
  list: ['M8 6h13', 'M8 12h13', 'M8 18h13', 'M3 6h.01', 'M3 12h.01', 'M3 18h.01'],
  /** 预算/钱包 */
  wallet: [
    'M21 12V7a2 2 0 00-2-2H5a2 2 0 000 4h16a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2V7',
    'M17 12h.01',
  ],
  /** 日历 */
  calendar: [
    'M8 2v4',
    'M16 2v4',
    'M3 10h18',
    'M21 6a2 2 0 00-2-2H5a2 2 0 00-2 2v13a2 2 0 002 2h14a2 2 0 002-2V6z',
  ],
  /** 时钟 */
  clock: ['M12 22a10 10 0 100-20 10 10 0 000 20z', 'M12 6v6l4 2'],
  /** 评分星 */
  star: [
    'M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z',
  ],
  /** 床铺/酒店 */
  bed: [
    'M2 4v16',
    'M2 8h18a2 2 0 012 2v10',
    'M2 17h20',
    'M6 8v9',
  ],
  /** 汽车/自驾 */
  car: [
    'M5 17H3v-5l2-5h14l2 5v5h-2',
    'M7 17a2 2 0 104 0 2 2 0 00-4 0z',
    'M13 17a2 2 0 104 0 2 2 0 00-4 0z',
    'M5 12h14',
  ],
  /** 轨道/公共交通 */
  train: [
    'M4 15V6a3 3 0 013-3h10a3 3 0 013 3v9a3 3 0 01-3 3H7a3 3 0 01-3-3z',
    'M4 11h16',
    'M12 3v8',
    'M8 15h.01',
    'M16 15h.01',
    'M7 18l-2 3',
    'M17 18l2 3',
  ],
  /** 步行/脚印 */
  walk: [
    'M13 4a1.5 1.5 0 100-3 1.5 1.5 0 000 3z',
    'M9 21l2-6 3 2v4',
    'M11 15l1-5-3-1-2 3',
    'M12 10l4 1 2 3',
  ],
  /** 混合出行 */
  route: [
    'M6 19a2 2 0 100-4 2 2 0 000 4z',
    'M18 9a2 2 0 100-4 2 2 0 000 4z',
    'M8 17h5a3 3 0 000-6h-2a3 3 0 010-6h5',
  ],
  /** 删除 */
  trash: [
    'M3 6h18',
    'M8 6V4a2 2 0 012-2h4a2 2 0 012 2v2',
    'M19 6l-1 14a2 2 0 01-2 2H8a2 2 0 01-2-2L5 6',
  ],
  /** 提示 */
  info: ['M12 22a10 10 0 100-20 10 10 0 000 20z', 'M12 16v-4', 'M12 8h.01'],
  /** 天气（多云底） */
  weather: ['M18 10h-1.26A8 8 0 109 20h9a5 5 0 000-10z'],
  /** 阴/多云 */
  cloud: ['M18 10h-1.26A8 8 0 109 20h9a5 5 0 000-10z'],
  /** 晴 */
  sun: [
    'M12 17a5 5 0 100-10 5 5 0 000 10z',
    'M12 1v2',
    'M12 21v2',
    'M4.22 4.22l1.42 1.42',
    'M18.36 18.36l1.42 1.42',
    'M1 12h2',
    'M21 12h2',
    'M4.22 19.78l1.42-1.42',
    'M18.36 5.64l1.42-1.42',
  ],
  /** 雨 */
  rain: ['M18 10h-1.26A8 8 0 109 20h9a5 5 0 000-10z', 'M8 21v2', 'M12 21v2', 'M16 21v2'],
  /** 雪 */
  snow: ['M18 10h-1.26A8 8 0 109 20h9a5 5 0 000-10z', 'M8 21h.01', 'M12 22h.01', 'M16 21h.01'],
  /** 雷 */
  thunder: ['M19 16.9A5 5 0 0018 7h-1.26a8 8 0 10-11.62 9', 'M13 11l-4 6h6l-4 6'],
  /** 雾 */
  fog: ['M3 8h18', 'M3 12h18', 'M3 16h12', 'M3 20h8'],
  /** 温度计 */
  thermometer: ['M14 14.76V3.5a2.5 2.5 0 00-5 0v11.26a4 5 0 105 0z'],
  /** 飞机 */
  plane: ['M2 12l20-8-8 20-2.5-7.5L2 12z'],
  /** 回到顶部 */
  'arrow-up': ['M12 19V5', 'M5 12l7-7 7 7'],
  /** 建筑/博物馆（偏好：历史文化） */
  building: [
    'M3 21h18',
    'M5 21V7l7-4 7 4v14',
    'M9 21v-6h6v6',
    'M9 11h.01',
    'M15 11h.01',
  ],
  /** 山峦（偏好：自然风光） */
  mountain: ['M8 3l4 8 5-5 5 15H2L8 3z'],
  /** 餐饮（偏好：美食） */
  food: ['M3 2v7a3 3 0 006 0V2', 'M6 9v13', 'M18 2c-1.5 2-2 4-2 6s.5 4 2 5v9'],
  /** 购物袋（偏好：购物） */
  shopping: [
    'M6 2L3 6v14a2 2 0 002 2h14a2 2 0 002-2V6l-3-4H6z',
    'M3 6h18',
    'M16 10a4 4 0 01-8 0',
  ],
  /** 调色板（偏好：艺术） */
  palette: [
    'M12 21a9 9 0 110-18c4.97 0 9 3.58 9 8 0 2.5-2 4-4 4h-2a2 2 0 00-2 2v1a3 3 0 01-3 3z',
    'M7.5 10.5h.01',
    'M12 7.5h.01',
    'M16.5 10.5h.01',
  ],
  /** 咖啡杯（偏好：休闲） */
  coffee: [
    'M18 8h1a4 4 0 010 8h-1',
    'M2 8h16v9a4 4 0 01-4 4H6a4 4 0 01-4-4V8z',
    'M6 1v3',
    'M10 1v3',
    'M14 1v3',
  ],
} as const

export type IconName = keyof typeof ICON_PATHS
</script>

<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    name: IconName
    size?: number | string
    strokeWidth?: number
    label?: string
  }>(),
  { size: '1em', strokeWidth: 1.75, label: '' },
)

const paths = computed<readonly string[]>(() => ICON_PATHS[props.name] ?? [])
</script>

<template>
  <svg
    class="icon"
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    :stroke-width="strokeWidth"
    stroke-linecap="round"
    stroke-linejoin="round"
    :aria-hidden="label ? undefined : 'true'"
    :role="label ? 'img' : undefined"
    :aria-label="label || undefined"
    focusable="false"
  >
    <path v-for="(d, i) in paths" :key="i" :d="d" />
  </svg>
</template>

<style scoped>
.icon {
  display: inline-block;
  vertical-align: -0.125em;
  flex: 0 0 auto;
}
</style>
