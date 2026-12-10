<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import AppIcon from '@/components/AppIcon.vue'

const startDate = defineModel<string>('startDate', { default: '' })
const endDate = defineModel<string>('endDate', { default: '' })
const props = withDefaults(defineProps<{ min?: string; maxDays?: number; startError?: string; endError?: string }>(), { min: '', maxDays: 30, startError: '', endError: '' })

const WEEKDAYS = ['日', '一', '二', '三', '四', '五', '六'] as const
const WEEKDAY_NAMES = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'] as const
const rootRef = ref<HTMLElement | null>(null)
const open = ref(false)
const phase = ref<'start' | 'end'>('start')
const hoverDate = ref('')
let closeTimer: number | null = null

const toISO = (y: number, m: number, d: number) => `${y}-${String(m + 1).padStart(2, '0')}-${String(d).padStart(2, '0')}`
const parseISO = (iso: string) => {
  const [y, m, d] = iso.split('-').map(Number)
  return y && m && d ? { year: y, month: m - 1, day: d } : null
}
const daysBetween = (a: string, b: string) => {
  const pa = parseISO(a), pb = parseISO(b)
  return pa && pb ? Math.round((Date.UTC(pb.year, pb.month, pb.day, 12) - Date.UTC(pa.year, pa.month, pa.day, 12)) / 86_400_000) + 1 : 0
}

const now = new Date()
const todayISO = toISO(now.getFullYear(), now.getMonth(), now.getDate())
const minISO = computed(() => props.min || todayISO)
const minParsed = computed(() => parseISO(minISO.value) ?? { year: now.getFullYear(), month: now.getMonth(), day: now.getDate() })
const viewYear = ref(now.getFullYear())
const viewMonth = ref(now.getMonth())

interface DayCell { key: string; iso: string | null; day: number | null; disabled: boolean; isToday: boolean; isWeekend: boolean }

function buildMonth(year: number, month: number) {
  const firstWd = new Date(year, month, 1).getDay()
  const total = new Date(year, month + 1, 0).getDate()
  const cells: DayCell[] = Array.from({ length: firstWd }, (_, i) => ({
    key: `e-${year}-${month}-${i}`, iso: null, day: null, disabled: true, isToday: false, isWeekend: i === 0 || i === 6,
  }))
  for (let d = 1; d <= total; d++) {
    const iso = toISO(year, month, d)
    const wd = (firstWd + d - 1) % 7
    cells.push({ key: iso, iso, day: d, disabled: iso < minISO.value, isToday: iso === todayISO, isWeekend: wd === 0 || wd === 6 })
  }
  return { key: `${year}-${month}`, title: `${year} 年 ${month + 1} 月`, cells }
}

const months = computed(() => {
  const nm = viewMonth.value === 11 ? 0 : viewMonth.value + 1
  const ny = viewMonth.value === 11 ? viewYear.value + 1 : viewYear.value
  return [buildMonth(viewYear.value, viewMonth.value), buildMonth(ny, nm)]
})

const canGoPrev = computed(() => viewYear.value > minParsed.value.year || (viewYear.value === minParsed.value.year && viewMonth.value > minParsed.value.month))
function shiftMonth(delta: number) {
  if (delta < 0 && !canGoPrev.value) return
  const m = viewMonth.value + delta
  if (m < 0) { viewMonth.value = 11; viewYear.value-- } else if (m > 11) { viewMonth.value = 0; viewYear.value++ } else { viewMonth.value = m }
}

const previewEnd = computed(() => (phase.value === 'end' && startDate.value && !endDate.value && hoverDate.value && hoverDate.value >= startDate.value ? hoverDate.value : endDate.value))
const selectedDays = computed(() => Math.max(0, daysBetween(startDate.value, endDate.value)))
const previewDays = computed(() => Math.max(0, daysBetween(startDate.value, previewEnd.value)))
const isStart = (iso: string | null) => Boolean(iso && iso === startDate.value)
const isEnd = (iso: string | null) => Boolean(iso && iso === previewEnd.value)
const isInRange = (iso: string | null) => Boolean(iso && startDate.value && previewEnd.value && iso > startDate.value && iso < previewEnd.value)
const hasSpan = () => Boolean(startDate.value && previewEnd.value && previewEnd.value > startDate.value)

const formatMain = (iso: string) => { const p = parseISO(iso); return p ? `${p.year !== now.getFullYear() ? `${p.year} 年 ` : ''}${p.month + 1} 月 ${p.day} 日` : '' }
const formatWd = (iso: string) => { const p = parseISO(iso); return p ? WEEKDAY_NAMES[new Date(p.year, p.month, p.day).getDay()] : '' }
const errorText = computed(() => props.startError || props.endError)
const footerHint = computed(() => {
  if (startDate.value && endDate.value) {
    return selectedDays.value > props.maxDays
      ? `已选 ${selectedDays.value} 天，单次行程最长支持 ${props.maxDays} 天`
      : `${formatMain(startDate.value)} — ${formatMain(endDate.value)} · 共 ${selectedDays.value} 天`
  }
  if (phase.value === 'end' && startDate.value) {
    return previewDays.value > 1 ? `出发 ${formatMain(startDate.value)}，预览共 ${previewDays.value} 天` : `已选出发 ${formatMain(startDate.value)}，请点选返程日期`
  }
  return '请在日历中点选出发与返程日期'
})

function openPicker(target: 'start' | 'end') {
  if (closeTimer) { window.clearTimeout(closeTimer); closeTimer = null }
  phase.value = target === 'end' && !startDate.value ? 'start' : target
  if (!open.value) {
    const t = parseISO(startDate.value) ?? minParsed.value
    const tooEarly = t.year < minParsed.value.year || (t.year === minParsed.value.year && t.month < minParsed.value.month)
    viewYear.value = tooEarly ? minParsed.value.year : t.year
    viewMonth.value = tooEarly ? minParsed.value.month : t.month
    open.value = true
  }
}

function closePicker() {
  if (closeTimer) { window.clearTimeout(closeTimer); closeTimer = null }
  open.value = false; hoverDate.value = ''
}

function selectDay(cell: DayCell) {
  if (!cell.iso || cell.disabled) return
  if (phase.value === 'end' && startDate.value) {
    if (cell.iso < startDate.value) { startDate.value = cell.iso; endDate.value = ''; return }
    endDate.value = cell.iso; phase.value = 'start'; hoverDate.value = ''
    if (daysBetween(startDate.value, cell.iso) <= props.maxDays) closeTimer = window.setTimeout(() => { open.value = false; closeTimer = null }, 180)
    return
  }
  startDate.value = cell.iso; endDate.value = ''; phase.value = 'end'; hoverDate.value = ''
}

const clearDates = () => { startDate.value = ''; endDate.value = ''; phase.value = 'start'; hoverDate.value = '' }
const onDocDown = (e: PointerEvent) => { if (!rootRef.value?.contains(e.target as Node | null)) closePicker() }
const onDocKey = (e: KeyboardEvent) => { if (e.key === 'Escape') closePicker() }

watch(open, (v) => {
  const fn = v ? document.addEventListener : document.removeEventListener
  fn('pointerdown', onDocDown); fn('keydown', onDocKey)
})
onBeforeUnmount(() => {
  if (closeTimer) window.clearTimeout(closeTimer)
  document.removeEventListener('pointerdown', onDocDown)
  document.removeEventListener('keydown', onDocKey)
})
</script>

<template>
  <div ref="rootRef" class="drp">
    <div class="drp__bar" :class="{ 'is-open': open, 'has-error': Boolean(errorText) }">
      <button id="startDate" type="button" class="drp__slot" :class="{ 'is-active': open && phase === 'start' }" aria-haspopup="dialog" :aria-expanded="open" @click="openPicker('start')">
        <span class="drp__slot-icon" aria-hidden="true"><AppIcon name="calendar" :size="16" /></span>
        <span class="drp__slot-body">
          <span class="drp__slot-label">出发日期</span>
          <span v-if="startDate" class="drp__slot-value num"><strong>{{ formatMain(startDate) }}</strong><span class="drp__slot-week">{{ formatWd(startDate) }}</span></span>
          <span v-else class="drp__slot-ph">选择出发日期</span>
        </span>
      </button>

      <div class="drp__divider" aria-hidden="true">
        <span v-if="selectedDays > 0" class="drp__days-badge num">{{ selectedDays }} 天</span>
        <span v-else class="meta">→</span>
      </div>

      <button id="endDate" type="button" class="drp__slot" :class="{ 'is-active': open && phase === 'end' }" aria-haspopup="dialog" :aria-expanded="open" @click="openPicker('end')">
        <span class="drp__slot-body">
          <span class="drp__slot-label">返程日期</span>
          <span v-if="endDate" class="drp__slot-value num"><strong>{{ formatMain(endDate) }}</strong><span class="drp__slot-week">{{ formatWd(endDate) }}</span></span>
          <span v-else class="drp__slot-ph">选择返程日期</span>
        </span>
      </button>

      <button v-if="startDate || endDate" type="button" class="drp__clear" aria-label="清空已选日期" @click.stop="clearDates">
        <AppIcon name="close" :size="14" />
      </button>
    </div>

    <p v-if="errorText" class="field__error drp__err">{{ errorText }}</p>

    <Transition name="drp-pop">
      <div v-if="open" class="drp__popover" role="dialog" aria-label="选择起止日期">
        <div class="drp__nav">
          <button type="button" class="drp__nav-btn" aria-label="上一个月" :disabled="!canGoPrev" @click="shiftMonth(-1)"><AppIcon name="chevron-left" :size="16" /></button>
          <div class="drp__nav-titles">
            <span class="drp__month-title num">{{ months[0].title }}</span>
            <span class="drp__month-title drp__second num">{{ months[1].title }}</span>
          </div>
          <button type="button" class="drp__nav-btn" aria-label="下一个月" @click="shiftMonth(1)"><AppIcon name="chevron-right" :size="16" /></button>
        </div>

        <div class="drp__months" @mouseleave="hoverDate = ''">
          <div v-for="(month, mi) in months" :key="month.key" :class="{ drp__second: mi === 1 }">
            <div class="drp__weekdays" aria-hidden="true">
              <span v-for="(wd, wi) in WEEKDAYS" :key="wd" class="drp__wd" :class="{ 'is-wk': wi === 0 || wi === 6 }">{{ wd }}</span>
            </div>
            <div class="drp__grid">
              <div
                v-for="cell in month.cells"
                :key="cell.key"
                class="drp__cell"
                :class="{ 'is-start': isStart(cell.iso), 'is-end': isEnd(cell.iso), 'is-in': isInRange(cell.iso), 'has-span': hasSpan(), 'is-pre': phase === 'end' && !endDate && isEnd(cell.iso) }"
              >
                <button
                  v-if="cell.day !== null"
                  type="button"
                  class="drp__day num"
                  :class="{ 'is-wk': cell.isWeekend, 'is-start': isStart(cell.iso), 'is-end': isEnd(cell.iso), 'is-in': isInRange(cell.iso) }"
                  :disabled="cell.disabled"
                  :aria-label="cell.iso ?? undefined"
                  :aria-pressed="isStart(cell.iso) || isEnd(cell.iso)"
                  @click="selectDay(cell)"
                  @mouseenter="cell.iso && !cell.disabled && (hoverDate = cell.iso)"
                >
                  <span>{{ cell.day }}</span>
                  <span v-if="cell.isToday" class="drp__today" aria-hidden="true" />
                </button>
              </div>
            </div>
          </div>
        </div>

        <footer class="drp__footer">
          <p class="drp__hint num" :class="{ 'is-warn': selectedDays > maxDays }">{{ footerHint }}</p>
          <div class="drp__actions">
            <button v-if="startDate || endDate" type="button" class="drp__act-clear" @click="clearDates">清空</button>
            <button type="button" class="drp__act-done" @click="closePicker">完成</button>
          </div>
        </footer>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.drp { position: relative; }
.drp__bar { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr) auto; align-items: center; background: var(--sheet); border: 1px solid var(--rule-mid); border-radius: 12px; box-shadow: var(--shadow-xs); transition: border-color var(--dur-base) var(--ease), box-shadow var(--dur-base) var(--ease); }
.drp__bar:hover { border-color: var(--rule-strong); }
.drp__bar.is-open { border-color: var(--signal); box-shadow: 0 0 0 3px rgba(27, 77, 62, 0.13); }
.drp__bar.has-error { border-color: var(--rust); }
.drp__slot { display: flex; align-items: center; gap: 0.7rem; min-width: 0; padding: 0.65rem 0.95rem; border-radius: 11px; text-align: left; transition: background-color var(--dur-fast) var(--ease); }
.drp__slot:hover { background: var(--sheet-hover); }
.drp__slot.is-active { background: var(--signal-tint); }
.drp__slot-icon { display: inline-flex; align-items: center; justify-content: center; width: 34px; height: 34px; border-radius: 9px; background: var(--paper); color: var(--signal); flex-shrink: 0; }
.drp__slot.is-active .drp__slot-icon { background: var(--signal); color: #fff; }
.drp__slot-body { display: flex; flex-direction: column; gap: 0.1rem; min-width: 0; }
.drp__slot-label { font-size: 11px; font-weight: 600; color: var(--ink-faint); }
.drp__slot-value { display: inline-flex; align-items: baseline; gap: 0.4rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.drp__slot-value strong { font-weight: 600; }
.drp__slot-week { font-size: var(--text-xs); color: var(--ink-faint); }
.drp__slot-ph { color: var(--ink-faint); opacity: 0.8; white-space: nowrap; }
.drp__divider { display: flex; align-items: center; justify-content: center; padding: 0 0.25rem; }
.drp__days-badge { padding: 0.18rem 0.55rem; border-radius: var(--radius-pill); background: var(--brass-tint); color: #70522a; font-size: 11px; font-weight: 700; white-space: nowrap; }
.drp__clear { display: inline-flex; align-items: center; justify-content: center; width: 30px; height: 30px; margin-right: 0.5rem; border-radius: 50%; color: var(--ink-faint); }
.drp__clear:hover { background: var(--sheet-subtle); color: var(--ink); }
.drp__err { margin-top: 0.45rem; }

.drp__popover { position: absolute; top: calc(100% + 10px); left: 0; z-index: 50; width: 100%; min-width: min(588px, calc(100vw - 32px)); background: var(--sheet); border: 1px solid var(--rule-mid); border-radius: 18px; box-shadow: var(--shadow-lg); padding: 1.25rem 1.35rem 1rem; }
.drp__nav { display: flex; align-items: center; justify-content: space-between; gap: var(--gap-3); margin-bottom: 1rem; }
.drp__nav-btn { display: inline-flex; align-items: center; justify-content: center; width: 34px; height: 34px; border-radius: 9px; border: 1px solid var(--rule-mid); background: var(--paper); flex-shrink: 0; }
.drp__nav-btn:hover:not(:disabled) { background: var(--signal-tint); border-color: var(--signal); color: var(--signal); }
.drp__nav-btn:disabled { opacity: 0.35; cursor: not-allowed; }
.drp__nav-titles, .drp__months { display: grid; grid-template-columns: 1fr 1fr; gap: 1.5rem; }
.drp__nav-titles { flex: 1; text-align: center; }
.drp__month-title { font-family: var(--font-display); font-size: 1.0625rem; font-weight: 600; }
.drp__weekdays, .drp__grid { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); }
.drp__weekdays { margin-bottom: 0.35rem; }
.drp__wd { text-align: center; font-size: 11px; font-weight: 600; color: var(--ink-faint); padding: 0.25rem 0; }
.drp__wd.is-wk { color: var(--brass); }
.drp__grid { row-gap: 4px; }
.drp__cell { position: relative; display: flex; align-items: center; justify-content: center; height: 38px; }
.drp__cell.is-in::before, .drp__cell.is-start.has-span::before, .drp__cell.is-end.has-span::before { content: ''; position: absolute; top: 2px; bottom: 2px; background: var(--signal-tint); z-index: 0; }
.drp__cell.is-in::before { left: 0; right: 0; }
.drp__cell.is-start.has-span::before { left: 50%; right: 0; }
.drp__cell.is-end.has-span::before { left: 0; right: 50%; }
.drp__cell.is-start.is-end::before { display: none; }
.drp__day { position: relative; z-index: 1; width: 34px; height: 34px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; font-size: var(--text-meta); font-weight: 500; transition: background-color var(--dur-fast) var(--ease), color var(--dur-fast) var(--ease); }
.drp__day.is-wk:not(:disabled):not(.is-start):not(.is-end) { color: #7a5c32; }
.drp__day:hover:not(:disabled):not(.is-start):not(.is-end) { background: var(--sheet-subtle); }
.drp__day:disabled { color: rgba(21, 27, 24, 0.24); cursor: not-allowed; }
.drp__day.is-in { color: var(--signal-dark); font-weight: 600; }
.drp__day.is-start, .drp__day.is-end { background: var(--signal); color: #fff; font-weight: 600; box-shadow: 0 3px 10px rgba(27, 77, 62, 0.28); }
.drp__cell.is-pre .drp__day.is-end { background: rgba(27, 77, 62, 0.8); }
.drp__today { position: absolute; bottom: 3px; width: 4px; height: 4px; border-radius: 50%; background: var(--brass); }
.drp__day.is-start .drp__today, .drp__day.is-end .drp__today { background: var(--brass-light); }

.drp__footer { display: flex; align-items: center; justify-content: space-between; gap: var(--gap-3); margin-top: 1rem; padding-top: 0.85rem; border-top: 1px solid var(--rule); flex-wrap: wrap; }
.drp__hint { font-size: var(--text-xs); color: var(--ink-mid); }
.drp__hint.is-warn { color: var(--rust); font-weight: 600; }
.drp__actions { display: inline-flex; align-items: center; gap: 0.5rem; }
.drp__act-clear { height: 32px; padding: 0 0.7rem; border-radius: 8px; font-size: var(--text-xs); font-weight: 500; color: var(--ink-mid); }
.drp__act-clear:hover { background: var(--sheet-subtle); color: var(--ink); }
.drp__act-done { height: 32px; padding: 0 0.95rem; border-radius: 8px; background: var(--signal); color: #fff; font-size: var(--text-xs); font-weight: 600; }
.drp__act-done:hover { background: var(--signal-dark); }
.drp-pop-enter-active, .drp-pop-leave-active { transition: opacity var(--dur-fast) var(--ease), transform var(--dur-base) var(--ease); }
.drp-pop-enter-from, .drp-pop-leave-to { opacity: 0; transform: translateY(-6px) scale(0.99); }

@media (max-width: 720px) {
  .drp__bar { grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); }
  .drp__slot { padding: 0.65rem 0.75rem; gap: 0.5rem; }
  .drp__slot-icon, .drp__clear, .drp__second { display: none; }
  .drp__popover { min-width: 0; padding: 1rem 1rem 0.9rem; }
  .drp__nav-titles, .drp__months { grid-template-columns: 1fr; }
  .drp__cell { height: 42px; }
  .drp__day { width: 38px; height: 38px; }
}
</style>
