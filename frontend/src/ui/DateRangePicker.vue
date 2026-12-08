<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import AppIcon from '@/components/AppIcon.vue'

const startDate = defineModel<string>('startDate', { default: '' })
const endDate = defineModel<string>('endDate', { default: '' })

const props = withDefaults(
  defineProps<{
    min?: string
    maxDays?: number
    startError?: string
    endError?: string
  }>(),
  { min: '', maxDays: 30, startError: '', endError: '' },
)

const WEEKDAYS = ['日', '一', '二', '三', '四', '五', '六'] as const
const WEEKDAY_NAMES = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'] as const

const rootRef = ref<HTMLElement | null>(null)
const open = ref(false)
const phase = ref<'start' | 'end'>('start')
const hoverDate = ref('')
let closeTimer: number | null = null

/* ----------------------------------------------------------------------------
   日期基础工具（纯本地日历语义，无时区漂移）
   ---------------------------------------------------------------------------- */

function toISO(year: number, monthIndex: number, day: number): string {
  const m = String(monthIndex + 1).padStart(2, '0')
  const d = String(day).padStart(2, '0')
  return `${year}-${m}-${d}`
}

function parseISO(iso: string): { year: number; month: number; day: number } | null {
  if (!iso) return null
  const [y, m, d] = iso.split('-').map(Number)
  if (!y || !m || !d) return null
  return { year: y, month: m - 1, day: d }
}

function isoToUtcMs(iso: string): number | null {
  const p = parseISO(iso)
  if (!p) return null
  return Date.UTC(p.year, p.month, p.day, 12)
}

function daysBetween(a: string, b: string): number {
  const msA = isoToUtcMs(a)
  const msB = isoToUtcMs(b)
  if (msA === null || msB === null) return 0
  return Math.round((msB - msA) / 86_400_000) + 1
}

const now = new Date()
const todayISO = toISO(now.getFullYear(), now.getMonth(), now.getDate())
const minISO = computed(() => props.min || todayISO)
const minParsed = computed(() => parseISO(minISO.value) ?? {
  year: now.getFullYear(),
  month: now.getMonth(),
  day: now.getDate(),
})

const viewYear = ref(now.getFullYear())
const viewMonth = ref(now.getMonth())

interface DayCell {
  key: string
  iso: string | null
  day: number | null
  disabled: boolean
  isToday: boolean
  isWeekend: boolean
}

interface MonthGrid {
  key: string
  title: string
  cells: DayCell[]
}

function buildMonthGrid(year: number, month: number): MonthGrid {
  const firstWeekday = new Date(year, month, 1).getDay()
  const totalDays = new Date(year, month + 1, 0).getDate()
  const cells: DayCell[] = []

  for (let i = 0; i < firstWeekday; i += 1) {
    cells.push({
      key: `empty-${year}-${month}-${i}`,
      iso: null,
      day: null,
      disabled: true,
      isToday: false,
      isWeekend: i === 0 || i === 6,
    })
  }

  for (let day = 1; day <= totalDays; day += 1) {
    const iso = toISO(year, month, day)
    const weekday = (firstWeekday + day - 1) % 7
    cells.push({
      key: iso,
      iso,
      day,
      disabled: iso < minISO.value,
      isToday: iso === todayISO,
      isWeekend: weekday === 0 || weekday === 6,
    })
  }

  return {
    key: `${year}-${month}`,
    title: `${year} 年 ${month + 1} 月`,
    cells,
  }
}

const months = computed<MonthGrid[]>(() => {
  const nextMonth = viewMonth.value === 11 ? 0 : viewMonth.value + 1
  const nextYear = viewMonth.value === 11 ? viewYear.value + 1 : viewYear.value
  return [
    buildMonthGrid(viewYear.value, viewMonth.value),
    buildMonthGrid(nextYear, nextMonth),
  ]
})

const canGoPrev = computed(() => {
  const minP = minParsed.value
  return (
    viewYear.value > minP.year ||
    (viewYear.value === minP.year && viewMonth.value > minP.month)
  )
})

function shiftMonth(delta: number): void {
  if (delta < 0 && !canGoPrev.value) return
  let nextM = viewMonth.value + delta
  let nextY = viewYear.value
  if (nextM < 0) {
    nextM = 11
    nextY -= 1
  } else if (nextM > 11) {
    nextM = 0
    nextY += 1
  }
  viewYear.value = nextY
  viewMonth.value = nextM
}

/* ----------------------------------------------------------------------------
   范围高亮与悬浮预览
   ---------------------------------------------------------------------------- */

const previewEnd = computed(() => {
  if (phase.value === 'end' && startDate.value && !endDate.value && hoverDate.value) {
    if (hoverDate.value >= startDate.value) return hoverDate.value
  }
  return endDate.value
})

const selectedDays = computed(() => {
  if (!startDate.value || !endDate.value) return 0
  const count = daysBetween(startDate.value, endDate.value)
  return count > 0 ? count : 0
})

const previewDays = computed(() => {
  if (!startDate.value || !previewEnd.value) return 0
  const count = daysBetween(startDate.value, previewEnd.value)
  return count > 0 ? count : 0
})

function isRangeStart(iso: string | null): boolean {
  return Boolean(iso && startDate.value && iso === startDate.value)
}

function isRangeEnd(iso: string | null): boolean {
  return Boolean(iso && previewEnd.value && iso === previewEnd.value)
}

function isInRange(iso: string | null): boolean {
  if (!iso || !startDate.value || !previewEnd.value) return false
  return iso > startDate.value && iso < previewEnd.value
}

function hasSpan(): boolean {
  return Boolean(
    startDate.value && previewEnd.value && previewEnd.value > startDate.value,
  )
}

function formatTriggerMain(iso: string): string {
  const p = parseISO(iso)
  if (!p) return ''
  const yearPrefix = p.year !== now.getFullYear() ? `${p.year} 年 ` : ''
  return `${yearPrefix}${p.month + 1} 月 ${p.day} 日`
}

function formatTriggerWeekday(iso: string): string {
  const p = parseISO(iso)
  if (!p) return ''
  const weekday = new Date(p.year, p.month, p.day).getDay()
  return WEEKDAY_NAMES[weekday]
}

const errorText = computed(() => props.startError || props.endError)

const footerHint = computed(() => {
  if (startDate.value && endDate.value) {
    const days = selectedDays.value
    if (days > props.maxDays) {
      return `已选 ${days} 天，单次行程最长支持 ${props.maxDays} 天`
    }
    return `${formatTriggerMain(startDate.value)} — ${formatTriggerMain(endDate.value)} · 共 ${days} 天`
  }
  if (phase.value === 'end' && startDate.value) {
    if (previewDays.value > 1) {
      return `出发 ${formatTriggerMain(startDate.value)}，预览共 ${previewDays.value} 天`
    }
    return `已选出发 ${formatTriggerMain(startDate.value)}，请点选返程日期`
  }
  return '请在日历中点选出发与返程日期'
})

/* ----------------------------------------------------------------------------
   打开、关闭与点选交互
   ---------------------------------------------------------------------------- */

function syncViewToStart(): void {
  const target = parseISO(startDate.value) ?? minParsed.value
  const minP = minParsed.value
  if (
    target.year < minP.year ||
    (target.year === minP.year && target.month < minP.month)
  ) {
    viewYear.value = minP.year
    viewMonth.value = minP.month
  } else {
    viewYear.value = target.year
    viewMonth.value = target.month
  }
}

function openPicker(targetPhase: 'start' | 'end'): void {
  if (closeTimer) {
    window.clearTimeout(closeTimer)
    closeTimer = null
  }
  phase.value = targetPhase === 'end' && !startDate.value ? 'start' : targetPhase
  if (!open.value) {
    syncViewToStart()
    open.value = true
  }
}

function closePicker(): void {
  if (closeTimer) {
    window.clearTimeout(closeTimer)
    closeTimer = null
  }
  open.value = false
  hoverDate.value = ''
}

function selectDay(cell: DayCell): void {
  if (!cell.iso || cell.disabled) return
  const iso = cell.iso

  if (phase.value === 'end' && startDate.value) {
    if (iso < startDate.value) {
      // 点击早于出发日期：顺手把出发日期改到这天，继续等选返程
      startDate.value = iso
      endDate.value = ''
      phase.value = 'end'
      return
    }
    endDate.value = iso
    phase.value = 'start'
    hoverDate.value = ''
    if (daysBetween(startDate.value, iso) <= props.maxDays) {
      closeTimer = window.setTimeout(() => {
        open.value = false
        closeTimer = null
      }, 180)
    }
    return
  }

  // 选择出发日期
  startDate.value = iso
  endDate.value = ''
  phase.value = 'end'
  hoverDate.value = ''
}

function clearDates(): void {
  startDate.value = ''
  endDate.value = ''
  phase.value = 'start'
  hoverDate.value = ''
}

function onDocumentPointerDown(event: PointerEvent): void {
  const target = event.target as Node | null
  if (!target || rootRef.value?.contains(target)) return
  closePicker()
}

function onDocumentKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') closePicker()
}

watch(open, (isOpen) => {
  if (isOpen) {
    document.addEventListener('pointerdown', onDocumentPointerDown)
    document.addEventListener('keydown', onDocumentKeydown)
  } else {
    document.removeEventListener('pointerdown', onDocumentPointerDown)
    document.removeEventListener('keydown', onDocumentKeydown)
  }
})

onBeforeUnmount(() => {
  if (closeTimer) window.clearTimeout(closeTimer)
  document.removeEventListener('pointerdown', onDocumentPointerDown)
  document.removeEventListener('keydown', onDocumentKeydown)
})
</script>

<template>
  <div ref="rootRef" class="drp">
    <!-- 双槽一体化日历触发条 -->
    <div
      class="drp__bar"
      :class="{ 'is-open': open, 'has-error': Boolean(errorText) }"
    >
      <button
        id="startDate"
        type="button"
        class="drp__slot"
        :class="{ 'is-active': open && phase === 'start' }"
        aria-haspopup="dialog"
        :aria-expanded="open"
        @click="openPicker('start')"
      >
        <span class="drp__slot-icon" aria-hidden="true">
          <AppIcon name="calendar" :size="16" />
        </span>
        <span class="drp__slot-body">
          <span class="drp__slot-label">出发日期</span>
          <span v-if="startDate" class="drp__slot-value num">
            <strong>{{ formatTriggerMain(startDate) }}</strong>
            <span class="drp__slot-week">{{ formatTriggerWeekday(startDate) }}</span>
          </span>
          <span v-else class="drp__slot-placeholder">选择出发日期</span>
        </span>
      </button>

      <div class="drp__divider" aria-hidden="true">
        <span v-if="selectedDays > 0" class="drp__days-badge num">
          {{ selectedDays }} 天
        </span>
        <span v-else class="drp__arrow">→</span>
      </div>

      <button
        id="endDate"
        type="button"
        class="drp__slot"
        :class="{ 'is-active': open && phase === 'end' }"
        aria-haspopup="dialog"
        :aria-expanded="open"
        @click="openPicker('end')"
      >
        <span class="drp__slot-body">
          <span class="drp__slot-label">返程日期</span>
          <span v-if="endDate" class="drp__slot-value num">
            <strong>{{ formatTriggerMain(endDate) }}</strong>
            <span class="drp__slot-week">{{ formatTriggerWeekday(endDate) }}</span>
          </span>
          <span v-else class="drp__slot-placeholder">选择返程日期</span>
        </span>
      </button>

      <button
        v-if="startDate || endDate"
        type="button"
        class="drp__clear"
        aria-label="清空已选日期"
        @click.stop="clearDates"
      >
        <AppIcon name="close" :size="14" />
      </button>
    </div>

    <p v-if="errorText" class="drp__error">{{ errorText }}</p>

    <!-- 浮层双月日历选择器 -->
    <Transition name="drp-pop">
      <div
        v-if="open"
        class="drp__popover"
        role="dialog"
        aria-label="选择起止日期"
      >
        <div class="drp__nav">
          <button
            type="button"
            class="drp__nav-btn"
            aria-label="上一个月"
            :disabled="!canGoPrev"
            @click="shiftMonth(-1)"
          >
            <AppIcon name="chevron-left" :size="16" />
          </button>

          <div class="drp__nav-titles">
            <span class="drp__month-title num">{{ months[0].title }}</span>
            <span class="drp__month-title drp__month-title--second num">
              {{ months[1].title }}
            </span>
          </div>

          <button
            type="button"
            class="drp__nav-btn"
            aria-label="下一个月"
            @click="shiftMonth(1)"
          >
            <AppIcon name="chevron-right" :size="16" />
          </button>
        </div>

        <div class="drp__months" @mouseleave="hoverDate = ''">
          <div
            v-for="(month, mIndex) in months"
            :key="month.key"
            class="drp__month"
            :class="{ 'drp__month--second': mIndex === 1 }"
          >
            <div class="drp__weekdays" aria-hidden="true">
              <span
                v-for="(wd, wIndex) in WEEKDAYS"
                :key="wd"
                class="drp__weekday"
                :class="{ 'is-weekend': wIndex === 0 || wIndex === 6 }"
              >
                {{ wd }}
              </span>
            </div>

            <div class="drp__grid">
              <div
                v-for="cell in month.cells"
                :key="cell.key"
                class="drp__cell"
                :class="{
                  'is-start': isRangeStart(cell.iso),
                  'is-end': isRangeEnd(cell.iso),
                  'is-in-range': isInRange(cell.iso),
                  'has-span': hasSpan(),
                  'is-preview-end':
                    phase === 'end' && !endDate && isRangeEnd(cell.iso),
                }"
              >
                <button
                  v-if="cell.day !== null"
                  type="button"
                  class="drp__day num"
                  :class="{
                    'is-today': cell.isToday,
                    'is-weekend': cell.isWeekend,
                    'is-start': isRangeStart(cell.iso),
                    'is-end': isRangeEnd(cell.iso),
                    'is-in-range': isInRange(cell.iso),
                  }"
                  :disabled="cell.disabled"
                  :aria-label="cell.iso ?? undefined"
                  :aria-pressed="isRangeStart(cell.iso) || isRangeEnd(cell.iso)"
                  @click="selectDay(cell)"
                  @mouseenter="cell.iso && !cell.disabled && (hoverDate = cell.iso)"
                >
                  <span>{{ cell.day }}</span>
                  <span v-if="cell.isToday" class="drp__today-dot" aria-hidden="true" />
                </button>
              </div>
            </div>
          </div>
        </div>

        <footer class="drp__footer">
          <p
            class="drp__hint num"
            :class="{ 'is-warn': selectedDays > maxDays }"
          >
            {{ footerHint }}
          </p>
          <div class="drp__footer-actions">
            <button
              v-if="startDate || endDate"
              type="button"
              class="drp__action-text"
              @click="clearDates"
            >
              清空
            </button>
            <button
              type="button"
              class="drp__action-done"
              @click="closePicker"
            >
              完成
            </button>
          </div>
        </footer>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.drp {
  position: relative;
}

/* ============================================================================
   双槽触发条
   ============================================================================ */
.drp__bar {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr) auto;
  align-items: center;
  background-color: var(--sheet);
  border: 1px solid var(--rule-mid);
  border-radius: 12px;
  box-shadow: var(--shadow-xs);
  transition:
    border-color var(--dur-base) var(--ease),
    box-shadow var(--dur-base) var(--ease);
}

.drp__bar:hover {
  border-color: var(--rule-strong);
}

.drp__bar.is-open {
  border-color: var(--signal);
  box-shadow: 0 0 0 3px rgba(27, 77, 62, 0.13);
}

.drp__bar.has-error {
  border-color: var(--rust);
}

.drp__slot {
  display: flex;
  align-items: center;
  gap: 0.7rem;
  min-width: 0;
  padding: 0.65rem 0.95rem;
  border-radius: 11px;
  text-align: left;
  transition: background-color var(--dur-fast) var(--ease);
}

.drp__slot:hover {
  background-color: var(--sheet-hover);
}

.drp__slot.is-active {
  background-color: var(--signal-tint);
}

.drp__slot-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  border-radius: 9px;
  background-color: var(--paper);
  color: var(--signal);
  flex-shrink: 0;
}

.drp__slot.is-active .drp__slot-icon {
  background-color: var(--signal);
  color: #ffffff;
}

.drp__slot-body {
  display: flex;
  flex-direction: column;
  gap: 0.1rem;
  min-width: 0;
}

.drp__slot-label {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.03em;
  color: var(--ink-faint);
}

.drp__slot-value {
  display: inline-flex;
  align-items: baseline;
  gap: 0.4rem;
  font-size: var(--text-body);
  color: var(--ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.drp__slot-value strong {
  font-weight: 600;
}

.drp__slot-week {
  font-size: var(--text-xs);
  color: var(--ink-faint);
}

.drp__slot-placeholder {
  font-size: var(--text-body);
  color: var(--ink-faint);
  opacity: 0.8;
  white-space: nowrap;
}

.drp__divider {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0 0.25rem;
}

.drp__arrow {
  font-size: var(--text-meta);
  color: var(--ink-faint);
}

.drp__days-badge {
  padding: 0.18rem 0.55rem;
  border-radius: var(--radius-pill);
  background-color: var(--brass-tint);
  color: #70522a;
  font-size: 11px;
  font-weight: 700;
  white-space: nowrap;
}

.drp__clear {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  margin-right: 0.5rem;
  border-radius: 50%;
  color: var(--ink-faint);
  transition:
    background-color var(--dur-fast) var(--ease),
    color var(--dur-fast) var(--ease);
}

.drp__clear:hover {
  background-color: var(--sheet-subtle);
  color: var(--ink);
}

.drp__error {
  margin: 0.45rem 0 0;
  font-size: var(--text-xs);
  font-weight: 500;
  color: var(--rust);
}

/* ============================================================================
   浮层双月日历
   ============================================================================ */
.drp__popover {
  position: absolute;
  top: calc(100% + 10px);
  left: 0;
  z-index: 50;
  width: 100%;
  min-width: min(588px, calc(100vw - 32px));
  background-color: var(--sheet);
  border: 1px solid var(--rule-mid);
  border-radius: 18px;
  box-shadow: var(--shadow-lg);
  padding: 1.25rem 1.35rem 1rem;
}

.drp__nav {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-3);
  margin-bottom: 1rem;
}

.drp__nav-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  border-radius: 9px;
  border: 1px solid var(--rule-mid);
  background-color: var(--paper);
  color: var(--ink);
  flex-shrink: 0;
  transition:
    background-color var(--dur-fast) var(--ease),
    border-color var(--dur-fast) var(--ease),
    color var(--dur-fast) var(--ease);
}

.drp__nav-btn:hover:not(:disabled) {
  background-color: var(--signal-tint);
  border-color: var(--signal);
  color: var(--signal);
}

.drp__nav-btn:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}

.drp__nav-titles {
  flex: 1 1 auto;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 1.5rem;
  text-align: center;
}

.drp__month-title {
  font-family: var(--font-display);
  font-size: 1.0625rem;
  font-weight: 600;
  color: var(--ink);
}

.drp__months {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 1.5rem;
}

.drp__weekdays {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  margin-bottom: 0.35rem;
}

.drp__weekday {
  text-align: center;
  font-size: 11px;
  font-weight: 600;
  color: var(--ink-faint);
  padding: 0.25rem 0;
}

.drp__weekday.is-weekend {
  color: var(--brass);
}

.drp__grid {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  row-gap: 4px;
}

.drp__cell {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  height: 38px;
}

/* 区间连贯背景带 */
.drp__cell.is-in-range::before,
.drp__cell.is-start.has-span::before,
.drp__cell.is-end.has-span::before {
  content: '';
  position: absolute;
  top: 2px;
  bottom: 2px;
  background-color: var(--signal-tint);
  z-index: 0;
}

.drp__cell.is-in-range::before {
  left: 0;
  right: 0;
}

.drp__cell.is-start.has-span::before {
  left: 50%;
  right: 0;
}

.drp__cell.is-end.has-span::before {
  left: 0;
  right: 50%;
}

.drp__cell.is-start.is-end::before {
  display: none;
}

.drp__day {
  position: relative;
  z-index: 1;
  width: 34px;
  height: 34px;
  border-radius: 50%;
  display: inline-flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  font-size: var(--text-meta);
  font-weight: 500;
  color: var(--ink);
  transition:
    background-color var(--dur-fast) var(--ease),
    color var(--dur-fast) var(--ease),
    transform var(--dur-fast) var(--ease);
}

.drp__day.is-weekend:not(:disabled):not(.is-start):not(.is-end) {
  color: #7a5c32;
}

.drp__day:hover:not(:disabled):not(.is-start):not(.is-end) {
  background-color: var(--sheet-subtle);
  color: var(--ink);
}

.drp__day:disabled {
  color: rgba(21, 27, 24, 0.24);
  cursor: not-allowed;
}

.drp__day.is-in-range {
  color: var(--signal-dark);
  font-weight: 600;
}

.drp__day.is-start,
.drp__day.is-end {
  background-color: var(--signal);
  color: #ffffff;
  font-weight: 600;
  box-shadow: 0 3px 10px rgba(27, 77, 62, 0.28);
}

.drp__cell.is-preview-end .drp__day.is-end {
  background-color: rgba(27, 77, 62, 0.8);
}

.drp__today-dot {
  position: absolute;
  bottom: 3px;
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background-color: var(--brass);
}

.drp__day.is-start .drp__today-dot,
.drp__day.is-end .drp__today-dot {
  background-color: var(--brass-light);
}

/* ---------- 底部操作栏 ---------- */
.drp__footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-3);
  margin-top: 1rem;
  padding-top: 0.85rem;
  border-top: 1px solid var(--rule);
  flex-wrap: wrap;
}

.drp__hint {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--ink-mid);
}

.drp__hint.is-warn {
  color: var(--rust);
  font-weight: 600;
}

.drp__footer-actions {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
}

.drp__action-text {
  height: 32px;
  padding: 0 0.7rem;
  border-radius: 8px;
  font-size: var(--text-xs);
  font-weight: 500;
  color: var(--ink-mid);
  transition: background-color var(--dur-fast) var(--ease);
}

.drp__action-text:hover {
  background-color: var(--sheet-subtle);
  color: var(--ink);
}

.drp__action-done {
  height: 32px;
  padding: 0 0.95rem;
  border-radius: 8px;
  background-color: var(--signal);
  color: #ffffff;
  font-size: var(--text-xs);
  font-weight: 600;
  transition: background-color var(--dur-fast) var(--ease);
}

.drp__action-done:hover {
  background-color: var(--signal-dark);
}

/* ---------- 弹出动效 ---------- */
.drp-pop-enter-active,
.drp-pop-leave-active {
  transition:
    opacity var(--dur-fast) var(--ease),
    transform var(--dur-base) var(--ease);
}

.drp-pop-enter-from,
.drp-pop-leave-to {
  opacity: 0;
  transform: translateY(-6px) scale(0.99);
}

/* ============================================================================
   响应式（小屏切换为单月日历，避免挤压）
   ============================================================================ */
@media (max-width: 720px) {
  .drp__bar {
    grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
  }

  .drp__slot {
    padding: 0.65rem 0.75rem;
    gap: 0.5rem;
  }

  .drp__slot-icon {
    display: none;
  }

  .drp__clear {
    display: none;
  }

  .drp__popover {
    min-width: 0;
    width: 100%;
    padding: 1rem 1rem 0.9rem;
  }

  .drp__nav-titles {
    grid-template-columns: 1fr;
  }

  .drp__month-title--second,
  .drp__month--second {
    display: none;
  }

  .drp__months {
    grid-template-columns: 1fr;
  }

  .drp__cell {
    height: 42px;
  }

  .drp__day {
    width: 38px;
    height: 38px;
  }
}
</style>
