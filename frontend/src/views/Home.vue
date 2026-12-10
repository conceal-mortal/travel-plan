<template>
  <div class="home">
    <section class="hero" aria-label="产品简介">
      <img class="hero__media" src="/hero-landscape.jpg" alt="" aria-hidden="true" fetchpriority="high" />
      <div class="hero__scrim" aria-hidden="true" />
      <div class="hero__content">
        <p class="hero__eyebrow">BESPOKE ITINERARY · 真实地理数据编排</p>
        <h1 class="display hero__title">为真实世界编排的私属旅程</h1>
        <p class="hero__lede">给出城市与日期，实时融合高德开放平台 POI、道路路径与逐日天气，为您织就一份可从容落地的每日漫游指南。</p>
        <ul class="hero__pillars" aria-label="核心特性">
          <li><AppIcon name="pin" :size="14" /><span>高德真实 POI 坐标</span></li>
          <li><AppIcon name="route" :size="14" /><span>沿道路实测里程耗时</span></li>
          <li><AppIcon name="sparkles" :size="14" /><span>LangGraph 多节点协同</span></li>
        </ul>
      </div>
    </section>

    <div class="workspace">
      <form id="trip-form" class="composer" novalidate @submit.prevent="handleSubmit">
        <section class="panel">
          <header class="panel__head">
            <span class="panel__index num">01</span>
            <div>
              <h2 class="h3">目的地与日程</h2>
              <p class="meta">填城市名并选择起止日期，也可一键选用灵感预设</p>
            </div>
          </header>

          <div class="panel__body">
            <div class="field">
              <label class="field__label" for="city">目的地城市</label>
              <input id="city" v-model="form.city" class="input" type="text" placeholder="输入城市名，例如杭州、成都、大理" autocomplete="off" />
              <p v-if="errors.city" class="field__error">{{ errors.city }}</p>
            </div>

            <div class="presets" aria-label="热门目的地灵感">
              <span class="presets__label">灵感城市</span>
              <div class="presets__chips">
                <button v-for="city in curatedCities" :key="city" type="button" class="chip" :class="{ 'is-active': form.city.trim() === city }" @click="form.city = city">{{ city }}</button>
              </div>
            </div>

            <div class="dates-block">
              <div class="dates-block__top">
                <span class="presets__label">起止日期</span>
                <div class="presets__chips">
                  <button v-for="p in durationPresets" :key="p.label" type="button" class="quick-link" @click="applyPreset(p.days, p.weekend)">{{ p.label }}</button>
                </div>
              </div>
              <DateRangePicker v-model:start-date="form.startDate" v-model:end-date="form.endDate" :min="today" :max-days="30" :start-error="errors.startDate" :end-error="errors.endDate" />
            </div>

            <div class="ruler" aria-live="polite">
              <div class="ruler__head">
                <div class="ruler__metric"><span class="ruler__value num">{{ travelDays }}</span><span class="ruler__unit">天行程</span></div>
                <p class="meta">{{ dateHint || '选择起止日期后自动计算跨度，周末将高亮标出' }}</p>
              </div>
              <div v-if="rulerTicks.length" class="ruler__ticks" aria-hidden="true">
                <span v-for="day in rulerTicks" :key="day" class="ruler__tick" :class="{ 'is-wk': isWeekend(day) }">
                  <span class="ruler__bar" /><span class="ruler__lbl num">{{ day }}</span>
                </span>
              </div>
            </div>
          </div>
        </section>

        <section class="panel">
          <header class="panel__head">
            <span class="panel__index num">02</span>
            <div>
              <h2 class="h3">出行方式与下榻标准</h2>
              <p class="meta">决定景点衔接节奏与每晚酒店的推荐档位</p>
            </div>
          </header>

          <div class="panel__body panel__body--lg">
            <div class="choice-group">
              <span class="field__label">城市交通方式</span>
              <div class="choice-grid" role="radiogroup" aria-label="交通方式">
                <button v-for="o in transportOptions" :key="o.value" type="button" role="radio" :aria-checked="form.transportation === o.value" class="choice-card" :class="{ 'is-on': form.transportation === o.value }" @click="form.transportation = o.value">
                  <span class="choice-card__icon"><AppIcon :name="o.icon" :size="18" /></span>
                  <span class="choice-card__title">{{ o.label }}</span>
                  <span class="choice-card__sub">{{ o.desc }}</span>
                </button>
              </div>
            </div>

            <div class="choice-group">
              <span class="field__label">酒店住宿偏好</span>
              <div class="choice-grid" role="radiogroup" aria-label="住宿偏好">
                <button v-for="o in hotelOptions" :key="o.value" type="button" role="radio" :aria-checked="form.accommodation === o.value" class="choice-card" :class="{ 'is-on': form.accommodation === o.value }" @click="form.accommodation = o.value">
                  <span class="choice-card__tier">{{ o.tier }}</span>
                  <span class="choice-card__title">{{ o.label }}</span>
                  <span class="choice-card__sub">{{ o.desc }}</span>
                </button>
              </div>
            </div>
          </div>
        </section>

        <section class="panel">
          <header class="panel__head">
            <span class="panel__index num">03</span>
            <div>
              <h2 class="h3">探索偏好与特别交代</h2>
              <p class="meta">每个偏好都会单独检索一轮高德景点，去重后按地理位置统筹排程</p>
            </div>
          </header>

          <div class="panel__body panel__body--lg">
            <div class="choice-group">
              <span class="field__label">旅行主题（可多选）</span>
              <div class="toggles" role="group">
                <label v-for="o in prefOptions" :key="o.value" class="toggle" :class="{ 'is-on': form.preferences.includes(o.value) }">
                  <input class="toggle__input" type="checkbox" :value="o.value" :checked="form.preferences.includes(o.value)" @change="togglePref(o.value)" />
                  <AppIcon :name="o.icon" :size="16" class="toggle__icon" />
                  <span>{{ o.label }}</span>
                  <span v-if="form.preferences.includes(o.value)" class="toggle__check" aria-hidden="true"><AppIcon name="check" :size="13" :stroke-width="2.4" /></span>
                </label>
              </div>
            </div>

            <div class="field">
              <label class="field__label" for="freeText">特别交代（选填）</label>
              <textarea id="freeText" v-model="form.freeText" class="textarea" rows="3" maxlength="500" placeholder="写下你的个人习惯或必去心愿，留空则由系统均衡编排" />
              <span class="textarea-count num">{{ form.freeText.length }} / 500</span>
              <p class="field__hint">例如：带老人同行节奏放缓、想看西湖日出、偏爱本地老字号、对海鲜过敏</p>
            </div>
          </div>
        </section>

        <div class="mobile-submit">
          <button type="submit" class="btn btn--solid btn--lg btn--block" :disabled="loading">
            <AppIcon :name="loading ? 'clock' : 'sparkles'" :size="17" />
            <span>{{ loading ? '正在编排您的行程…' : '生成专属行程' }}</span>
          </button>
          <div v-if="loading" class="mobile-submit__prog">
            <div class="meter" role="progressbar" :aria-valuenow="Math.round(progress)" aria-valuemin="0" aria-valuemax="100"><span class="meter__fill" :style="{ width: `${progress}%` }" /></div>
            <div class="prog-cap"><span class="meta">{{ status || '正在连接服务…' }}</span><span class="meta num">{{ Math.round(progress) }}%</span></div>
          </div>
          <div v-if="failure" class="notice notice--warn"><p class="notice__title">行程暂时未能生成</p><p>{{ failure }}</p></div>
        </div>
      </form>

      <aside class="dossier-col" aria-label="行程定制预览">
        <div class="dossier">
          <div class="dossier__head">
            <div class="dossier__top">
              <span class="dossier__eyebrow">TRIP DOSSIER</span>
              <span class="dossier__badge num">{{ travelDays > 0 ? `${travelDays} DAYS` : 'READY' }}</span>
            </div>
            <p class="dossier__city">{{ form.city.trim() || '选择您的下一站' }}</p>
            <p class="dossier__dates num">{{ formattedSpan || '待设定出发与返程日期' }}</p>
          </div>

          <div class="dossier__body">
            <dl class="dossier__specs">
              <div class="dossier__row"><dt>交通方式</dt><dd>{{ form.transportation }}</dd></div>
              <div class="dossier__row"><dt>下榻标准</dt><dd>{{ form.accommodation }}</dd></div>
              <div class="dossier__row dossier__row--stack">
                <dt>探索偏好</dt>
                <dd>
                  <div v-if="form.preferences.length" class="dossier__tags"><span v-for="p in form.preferences" :key="p" class="dossier__tag">{{ p }}</span></div>
                  <span v-else class="dossier__ph">均衡推荐经典与风物</span>
                </dd>
              </div>
              <div v-if="form.freeText.trim()" class="dossier__row dossier__row--stack">
                <dt>特别说明</dt><dd class="dossier__note">{{ form.freeText.trim() }}</dd>
              </div>
            </dl>

            <div class="dossier__action">
              <button type="button" class="btn btn--solid btn--lg btn--block" :disabled="loading" @click="handleSubmit">
                <AppIcon :name="loading ? 'clock' : 'sparkles'" :size="17" />
                <span>{{ loading ? '正在编排行程…' : '生成专属行程' }}</span>
              </button>

              <div v-if="loading" class="pipeline">
                <div class="meter" role="progressbar" :aria-valuenow="Math.round(progress)" aria-valuemin="0" aria-valuemax="100"><span class="meter__fill" :style="{ width: `${progress}%` }" /></div>
                <div class="prog-cap"><span class="pipeline__status">{{ status || '正在连接服务…' }}</span><span class="meta num">{{ Math.round(progress) }}%</span></div>
                <ol class="pipeline__steps">
                  <li v-for="s in pipelineSteps" :key="s.label" class="pipeline__step" :class="{ 'is-done': progress >= s.done, 'is-active': progress >= s.start && progress < s.done }">
                    <span class="pipeline__dot" aria-hidden="true" /><span>{{ s.label }}</span>
                  </li>
                </ol>
              </div>
              <p v-else class="meta dossier__hint">通常需要 10–15 秒，相同行程将自动命中秒级缓存。</p>
            </div>

            <div v-if="failure" class="notice notice--warn"><p class="notice__title">行程暂时未能生成</p><p>{{ failure }}</p></div>
          </div>
        </div>

        <div class="deliverables">
          <h3 class="deliverables__title">这份行程将为您交付</h3>
          <ul class="deliverables__grid">
            <li><AppIcon name="pin" :size="15" /><div><strong>实景测点</strong><span>每日 2–3 处高德真实 POI，含坐标与票价</span></div></li>
            <li><AppIcon name="route" :size="15" /><div><strong>道路实测</strong><span>相邻景点真实步行里程与耗时，非直线估算</span></div></li>
            <li><AppIcon name="sun" :size="15" /><div><strong>天气与预算</strong><span>逐日高德天气预报与四项预算汇总</span></div></li>
            <li><AppIcon name="download" :size="15" /><div><strong>编辑与导出</strong><span>支持调序重算路线，一键导出高清长图或 PDF</span></div></li>
          </ul>
        </div>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import AppIcon from '@/components/AppIcon.vue'
import type { IconName } from '@/components/AppIcon.vue'
import DateRangePicker from '@/ui/DateRangePicker.vue'
import { toast } from '@/ui/toast'
import { cacheTripPlan, streamTripPlan } from '@/services/api'
import type { TripFormData, TripPlan } from '@/types'

const router = useRouter()
const form = reactive({ city: '', startDate: '', endDate: '', transportation: '公共交通', accommodation: '经济型酒店', preferences: [] as string[], freeText: '' })
const loading = ref(false), progress = ref(0), status = ref(''), failure = ref(''), touched = ref(false)
const errors = reactive({ city: '', startDate: '', endDate: '' })
let abortController: AbortController | null = null

const curatedCities = ['杭州', '成都', '西安', '大理', '厦门', '苏州', '北京', '重庆']
const durationPresets = [{ label: '本周末 · 2 天', days: 2, weekend: true }, { label: '经典 · 3 天', days: 3, weekend: false }, { label: '深度 · 5 天', days: 5, weekend: false }]
const transportOptions: Array<{ value: string; label: string; desc: string; icon: IconName }> = [
  { value: '公共交通', label: '公共交通', desc: '地铁与公交串联', icon: 'train' },
  { value: '自驾', label: '自驾', desc: '灵活自由往返', icon: 'car' },
  { value: '步行', label: '步行', desc: '慢节奏城市漫游', icon: 'walk' },
  { value: '混合', label: '混合', desc: '步行结合打车', icon: 'route' },
]
const hotelOptions = [
  { value: '经济型酒店', label: '经济型酒店', tier: 'LITE', desc: '洁净便捷高性价比' },
  { value: '舒适型酒店', label: '舒适型酒店', tier: 'PLUS', desc: '口碑优选品质体验' },
  { value: '豪华酒店', label: '豪华酒店', tier: 'LUXE', desc: '奢华度假与景观' },
  { value: '民宿', label: '民宿', tier: 'LOCAL', desc: '在地风物与人情味' },
]
const prefOptions: Array<{ value: string; label: string; icon: IconName }> = [
  { value: '历史文化', label: '历史文化', icon: 'building' }, { value: '自然风光', label: '自然风光', icon: 'mountain' },
  { value: '美食', label: '美食', icon: 'food' }, { value: '购物', label: '购物', icon: 'shopping' },
  { value: '艺术', label: '艺术', icon: 'palette' }, { value: '休闲', label: '休闲', icon: 'coffee' },
]
const pipelineSteps = [
  { label: '解析目的地城市坐标', start: 0, done: 20 },
  { label: '并行检索高德景点、酒店与天气', start: 20, done: 70 },
  { label: '大模型按地理位置编排日程', start: 70, done: 92 },
  { label: '校验路线结构并生成档案', start: 92, done: 100 },
]

const fmtISO = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
const today = fmtISO(new Date())
const parseDate = (v: string) => { const [y, m, d] = v.split('-').map(Number); return y && m && d ? new Date(Date.UTC(y, m - 1, d, 12)) : null }
const travelDays = computed(() => {
  const a = parseDate(form.startDate), b = parseDate(form.endDate)
  return a && b ? Math.max(0, Math.round((b.getTime() - a.getTime()) / 86_400_000) + 1) : 0
})
const rulerTicks = computed(() => Array.from({ length: Math.min(travelDays.value, 30) }, (_, i) => i + 1))
const isWeekend = (idx: number) => {
  const s = parseDate(form.startDate)
  if (!s) return false
  const wd = new Date(s.getTime() + (idx - 1) * 86_400_000).getUTCDay()
  return wd === 0 || wd === 6
}
const formattedSpan = computed(() => {
  const a = parseDate(form.startDate), b = parseDate(form.endDate)
  if (!a || !b || travelDays.value <= 0) return ''
  const f = (d: Date) => `${d.getUTCMonth() + 1} 月 ${d.getUTCDate()} 日`
  return `${f(a)} — ${f(b)}`
})
const dateHint = computed(() => {
  if (!form.startDate || !form.endDate) return ''
  if (travelDays.value <= 0) return '返程日期早于出发日期，请重新选择。'
  if (travelDays.value > 30) return '单次行程最长支持 30 天，请缩短日期范围。'
  return `${formattedSpan.value}，共 ${travelDays.value} 天。`
})

function applyPreset(days: number, weekend: boolean) {
  const base = new Date()
  base.setDate(base.getDate() + (weekend ? ((6 - base.getDay() + 7) % 7 || 7) : 1))
  const end = new Date(base); end.setDate(base.getDate() + days - 1)
  form.startDate = fmtISO(base); form.endDate = fmtISO(end)
}

function togglePref(val: string) {
  form.preferences = form.preferences.includes(val) ? form.preferences.filter((v) => v !== val) : [...form.preferences, val]
}

function validate(): boolean {
  errors.city = form.city.trim() ? '' : '请填写目的地城市'
  errors.startDate = form.startDate ? '' : '请选择出发日期'
  errors.endDate = form.endDate ? '' : '请选择返程日期'
  if (!errors.startDate && !errors.endDate) {
    if (travelDays.value <= 0) errors.endDate = '返程日期不能早于出发日期'
    else if (travelDays.value > 30) errors.endDate = '单次行程最长 30 天'
  }
  return !errors.city && !errors.startDate && !errors.endDate
}

watch(() => [form.city, form.startDate, form.endDate], () => { if (touched.value) validate() })
onBeforeUnmount(() => { abortController?.abort(); abortController = null })

async function handleSubmit() {
  if (loading.value) return
  touched.value = true; failure.value = ''
  if (!validate()) { toast.warn('请先补全目的地与起止日期'); return }
  loading.value = true; progress.value = 0; status.value = '正在连接服务…'
  abortController = new AbortController()
  let plan: TripPlan | null = null
  const payload: TripFormData = {
    city: form.city.trim(), start_date: form.startDate, end_date: form.endDate,
    transportation: form.transportation, accommodation: form.accommodation,
    preferences: form.preferences, free_text_input: form.freeText.trim(),
  }
  try {
    await streamTripPlan(payload, (ev) => {
      if (ev.type === 'progress') { progress.value = Math.max(progress.value, ev.progress); status.value = ev.message }
      else if (ev.type === 'result') plan = ev.data
      else if (ev.type === 'error') throw new Error(ev.message)
    }, abortController.signal)
    if (!plan) throw new Error('后端没有返回行程数据。请检查 8000 端口服务是否正常运行。')
    progress.value = 100; status.value = '行程已就绪'
    cacheTripPlan(plan); toast.success('专属行程已生成'); router.push('/result')
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') return
    failure.value = err instanceof Error ? err.message : '生成行程时出现未知错误'
  } finally {
    abortController = null; loading.value = false
    if (failure.value) { progress.value = 0; status.value = '' }
  }
}
</script>

<style scoped>
.home { max-width: var(--page-max); margin: 0 auto; padding: var(--gap-5) var(--gap-5) 0; }
.hero { position: relative; overflow: hidden; border-radius: var(--radius-lg); min-height: 276px; display: flex; align-items: flex-end; padding: 2.5rem 2.75rem; margin-bottom: var(--gap-6); background: var(--obsidian); border: 1px solid rgba(255, 255, 255, 0.14); box-shadow: var(--shadow-lg); }
.hero__media { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; object-position: center 46%; }
.hero__scrim { position: absolute; inset: 0; background: linear-gradient(98deg, rgba(15, 24, 20, 0.88) 0%, rgba(15, 24, 20, 0.64) 48%, rgba(15, 24, 20, 0.18) 100%), linear-gradient(180deg, rgba(15, 24, 20, 0.12) 0%, rgba(15, 24, 20, 0.5) 100%); }
.hero__content { position: relative; z-index: 2; max-width: 39rem; color: var(--ink-on-dark); }
.hero__eyebrow { font-size: var(--text-xs); font-weight: 600; letter-spacing: 0.14em; color: var(--brass-light); margin-bottom: 0.65rem; }
.hero__title { margin-bottom: 0.75rem; color: #fff; }
.hero__lede { margin-bottom: 1.25rem; line-height: 1.72; color: rgba(246, 244, 239, 0.86); max-width: 34rem; }
.hero__pillars { display: flex; flex-wrap: wrap; gap: 0.55rem; }
.hero__pillars li { display: inline-flex; align-items: center; gap: 0.4rem; padding: 0.36rem 0.75rem; border-radius: var(--radius-pill); background: rgba(255, 255, 255, 0.12); border: 1px solid rgba(255, 255, 255, 0.18); backdrop-filter: blur(8px); font-size: var(--text-xs); color: rgba(255, 255, 255, 0.92); }

.workspace { display: grid; grid-template-columns: minmax(0, 1.48fr) minmax(320px, 0.86fr); gap: var(--gap-6); align-items: start; }
.composer { display: flex; flex-direction: column; gap: var(--gap-5); min-width: 0; }
.panel { background: var(--sheet); border: 1px solid var(--rule); border-radius: var(--radius-surface); padding: 1.75rem 1.875rem; box-shadow: var(--shadow-sm); }
.panel__head { display: flex; align-items: flex-start; gap: 0.9rem; padding-bottom: 1.25rem; margin-bottom: 1.35rem; border-bottom: 1px solid var(--rule); }
.panel__index { display: inline-flex; align-items: center; justify-content: center; width: 32px; height: 32px; border-radius: 9px; background: var(--brass-tint); color: var(--brass); font-family: var(--font-display); font-size: 1rem; font-weight: 600; flex-shrink: 0; margin-top: 2px; }
.panel__body { display: flex; flex-direction: column; gap: 1.25rem; }
.panel__body--lg { gap: 1.5rem; }

.presets, .dates-block__top { display: flex; align-items: center; gap: 0.65rem; flex-wrap: wrap; }
.dates-block { display: flex; flex-direction: column; gap: 0.75rem; padding-top: 0.25rem; }
.dates-block__top { justify-content: space-between; }
.presets__label { font-size: var(--text-xs); font-weight: 600; color: var(--ink-faint); flex-shrink: 0; }
.presets__chips { display: flex; flex-wrap: wrap; gap: 0.45rem; }
.chip, .quick-link { height: 30px; padding: 0 0.8rem; border-radius: var(--radius-pill); font-size: var(--text-xs); font-weight: 500; transition: background-color var(--dur-fast) var(--ease), border-color var(--dur-fast) var(--ease), color var(--dur-fast) var(--ease); }
.chip { border: 1px solid var(--rule-mid); background: var(--paper); color: var(--ink-mid); }
.chip:hover, .quick-link:hover { border-color: var(--signal); color: var(--signal); background: var(--signal-tint); }
.chip.is-active { background: var(--signal); border-color: var(--signal); color: #fff; }
.quick-link { height: auto; padding: 0.25rem 0.65rem; background: var(--sheet-subtle); color: var(--ink-mid); }

.ruler { padding: 0.9rem 1.1rem; border-radius: 12px; background: var(--paper); border: 1px solid var(--rule); }
.ruler__head { display: flex; align-items: baseline; justify-content: space-between; gap: var(--gap-3); flex-wrap: wrap; }
.ruler__metric { display: inline-flex; align-items: baseline; gap: 0.35rem; }
.ruler__value { font-family: var(--font-display); font-size: 1.75rem; font-weight: 600; line-height: 1; color: var(--signal); }
.ruler__unit { font-size: var(--text-meta); font-weight: 500; }
.ruler__ticks { display: flex; align-items: flex-end; gap: 4px; margin-top: 0.75rem; padding-top: 0.65rem; border-top: 1px solid var(--rule); }
.ruler__tick { flex: 1 1 0; min-width: 0; display: flex; flex-direction: column; align-items: center; gap: 4px; }
.ruler__bar { width: 100%; height: 6px; border-radius: 999px; background: rgba(27, 77, 62, 0.25); }
.ruler__tick.is-wk .ruler__bar { background: var(--brass); }
.ruler__lbl { font-size: 10px; line-height: 1; color: var(--ink-faint); }
.ruler__tick.is-wk .ruler__lbl { color: var(--brass); font-weight: 600; }

.choice-group { display: flex; flex-direction: column; gap: 0.65rem; }
.choice-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 0.65rem; }
.choice-card { display: flex; flex-direction: column; align-items: flex-start; gap: 0.3rem; padding: 0.9rem 0.95rem; border-radius: 12px; border: 1px solid var(--rule-mid); background: var(--sheet); text-align: left; box-shadow: var(--shadow-xs); transition: border-color var(--dur-base) var(--ease), background-color var(--dur-base) var(--ease), box-shadow var(--dur-base) var(--ease), transform var(--dur-fast) var(--ease); }
.choice-card:hover { border-color: var(--rule-strong); transform: translateY(-1px); box-shadow: var(--shadow-sm); }
.choice-card.is-on { border-color: var(--signal); background: var(--signal-tint); box-shadow: inset 0 0 0 1px rgba(27, 77, 62, 0.14); }
.choice-card__icon { display: inline-flex; align-items: center; justify-content: center; width: 32px; height: 32px; border-radius: 8px; background: var(--paper); color: var(--ink-mid); margin-bottom: 0.2rem; }
.choice-card.is-on .choice-card__icon { background: var(--signal); color: #fff; }
.choice-card__tier { font-size: 10px; font-weight: 700; letter-spacing: 0.12em; color: var(--brass); padding: 2px 6px; border-radius: 4px; background: var(--brass-tint); margin-bottom: 0.15rem; }
.choice-card.is-on .choice-card__tier { background: rgba(27, 77, 62, 0.14); color: var(--signal-dark); }
.choice-card__title { font-size: var(--text-meta); font-weight: 600; }
.choice-card__sub { font-size: var(--text-xs); line-height: 1.4; color: var(--ink-faint); }

.toggles { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.625rem; }
.toggle { position: relative; display: inline-flex; align-items: center; gap: 0.55rem; min-height: 46px; padding: 0 0.875rem; background: var(--sheet); border: 1px solid var(--rule-mid); border-radius: 12px; color: var(--ink-mid); font-size: var(--text-meta); font-weight: 500; cursor: pointer; user-select: none; box-shadow: var(--shadow-xs); transition: border-color var(--dur-base) var(--ease), background-color var(--dur-base) var(--ease), transform var(--dur-fast) var(--ease); }
.toggle:hover { border-color: var(--rule-strong); color: var(--ink); transform: translateY(-1px); }
.toggle:focus-within { outline: 2px solid var(--signal); outline-offset: 2px; }
.toggle.is-on { background: var(--signal-tint); border-color: var(--signal); color: var(--signal-dark); }
.toggle__input { position: absolute; width: 1px; height: 1px; opacity: 0; pointer-events: none; }
.toggle__icon { color: var(--ink-faint); }
.toggle.is-on .toggle__icon { color: var(--signal); }
.toggle__check { margin-left: auto; display: inline-flex; align-items: center; justify-content: center; width: 18px; height: 18px; border-radius: 50%; background: var(--signal); color: #fff; }

.dossier-col { position: sticky; top: calc(var(--header-h) + var(--gap-5)); display: flex; flex-direction: column; gap: var(--gap-4); }
.dossier { overflow: hidden; border-radius: var(--radius-surface); background: var(--sheet); border: 1px solid var(--rule); box-shadow: var(--shadow-md); }
.dossier__head { padding: 1.5rem 1.625rem 1.4rem; background: radial-gradient(circle at 100% 0%, rgba(214, 184, 136, 0.2), transparent 58%), linear-gradient(145deg, var(--obsidian) 0%, #1c2d25 100%); color: var(--ink-on-dark); }
.dossier__top { display: flex; align-items: center; justify-content: space-between; margin-bottom: 0.85rem; }
.dossier__eyebrow { font-size: 11px; font-weight: 600; letter-spacing: 0.16em; color: var(--brass-light); }
.dossier__badge { padding: 0.2rem 0.6rem; border-radius: var(--radius-pill); border: 1px solid rgba(214, 184, 136, 0.35); background: rgba(255, 255, 255, 0.06); font-size: 11px; font-weight: 600; letter-spacing: 0.08em; color: var(--brass-light); }
.dossier__city { font-family: var(--font-display); font-size: 1.875rem; font-weight: 500; line-height: 1.18; color: #fff; margin-bottom: 0.35rem; }
.dossier__dates { font-size: var(--text-meta); color: var(--ink-on-dark-muted); }
.dossier__body { padding: 1.4rem 1.625rem 1.625rem; display: flex; flex-direction: column; gap: 1.25rem; }
.dossier__specs { display: flex; flex-direction: column; gap: 0.85rem; }
.dossier__row { display: flex; align-items: baseline; justify-content: space-between; gap: var(--gap-3); padding-bottom: 0.75rem; border-bottom: 1px solid var(--rule); font-size: var(--text-meta); }
.dossier__row:last-child { padding-bottom: 0; border-bottom: none; }
.dossier__row--stack { flex-direction: column; align-items: stretch; gap: 0.45rem; }
.dossier__row dt { color: var(--ink-faint); flex-shrink: 0; }
.dossier__row dd { font-weight: 500; }
.dossier__tags { display: flex; flex-wrap: wrap; gap: 0.4rem; }
.dossier__tag { padding: 0.22rem 0.6rem; border-radius: var(--radius-pill); background: var(--signal-tint); color: var(--signal-dark); font-size: var(--text-xs); font-weight: 500; }
.dossier__ph { color: var(--ink-faint); font-weight: 400; }
.dossier__note { color: var(--ink-mid); font-weight: 400; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.dossier__action { display: flex; flex-direction: column; gap: 0.75rem; padding-top: 0.25rem; }
.dossier__hint { text-align: center; }

.pipeline { display: flex; flex-direction: column; gap: 0.65rem; padding: 0.9rem 1rem; border-radius: 12px; background: var(--paper); border: 1px solid var(--rule); }
.prog-cap { display: flex; align-items: center; justify-content: space-between; gap: var(--gap-2); }
.pipeline__status { font-size: var(--text-xs); font-weight: 600; color: var(--signal-dark); }
.pipeline__steps { display: flex; flex-direction: column; gap: 0.4rem; padding-top: 0.35rem; border-top: 1px solid var(--rule); }
.pipeline__step { display: flex; align-items: center; gap: 0.55rem; font-size: var(--text-xs); color: var(--ink-faint); }
.pipeline__dot { width: 7px; height: 7px; border-radius: 50%; background: var(--rule-mid); flex-shrink: 0; }
.pipeline__step.is-done { color: var(--signal-dark); }
.pipeline__step.is-done .pipeline__dot { background: var(--signal); }
.pipeline__step.is-active { color: var(--ink); font-weight: 600; }
.pipeline__step.is-active .pipeline__dot { background: var(--brass); box-shadow: 0 0 0 3px var(--brass-tint); }

.deliverables { padding: 1.05rem 1.25rem; border-radius: var(--radius-surface); background: rgba(255, 255, 255, 0.72); border: 1px solid var(--rule); }
.deliverables__title { font-size: var(--text-xs); font-weight: 600; letter-spacing: 0.06em; color: var(--ink-faint); margin-bottom: 0.7rem; }
.deliverables__grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.75rem 0.85rem; }
.deliverables__grid li { display: flex; align-items: flex-start; gap: 0.5rem; color: var(--signal); }
.deliverables__grid li > div { display: flex; flex-direction: column; gap: 0.1rem; min-width: 0; }
.deliverables__grid strong { font-size: var(--text-xs); font-weight: 600; color: var(--ink); }
.deliverables__grid span { font-size: 11px; line-height: 1.45; color: var(--ink-faint); }
.mobile-submit { display: none; }

@media (max-width: 1023px) {
  .workspace { grid-template-columns: 1fr; }
  .dossier-col { position: static; }
  .dossier__action { display: none; }
  .mobile-submit { display: flex; flex-direction: column; gap: 0.75rem; position: sticky; bottom: 0; z-index: 30; margin: 0 calc(var(--gap-5) * -1); padding: 0.9rem var(--gap-5) calc(0.9rem + env(safe-area-inset-bottom)); background: rgba(255, 255, 255, 0.94); backdrop-filter: blur(14px); border-top: 1px solid var(--rule-mid); box-shadow: 0 -8px 24px rgba(19, 28, 24, 0.06); }
  .mobile-submit__prog { display: flex; flex-direction: column; gap: 0.4rem; }
}
@media (max-width: 768px) {
  .home { padding: var(--gap-4) var(--gap-4) 0; }
  .hero { min-height: 236px; padding: 1.75rem 1.5rem; border-radius: var(--radius-surface); margin-bottom: var(--gap-5); }
  .hero__lede { font-size: var(--text-meta); margin-bottom: 1rem; }
  .panel { padding: 1.35rem 1.25rem; }
  .choice-grid, .toggles { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .mobile-submit { margin: 0 calc(var(--gap-4) * -1); padding: 0.85rem var(--gap-4) calc(0.85rem + env(safe-area-inset-bottom)); }
}
@media (max-width: 380px) { .ruler__lbl { display: none; } }
</style>
