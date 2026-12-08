<template>
  <div class="home">
    <!-- ========== 沉浸式杂志首图 ========== -->
    <section class="hero" aria-label="产品简介">
      <img
        class="hero__media"
        src="/hero-landscape.jpg"
        alt=""
        aria-hidden="true"
      />
      <div class="hero__scrim" aria-hidden="true" />

      <div class="hero__content">
        <p class="hero__eyebrow">BESPOKE ITINERARY · 真实地理数据编排</p>
        <h1 class="display hero__title">为真实世界编排的私属旅程</h1>
        <p class="hero__lede">
          给出城市与日期，实时融合高德开放平台 POI、道路路径与逐日天气，
          为您织就一份可从容落地的每日漫游指南。
        </p>

        <ul class="hero__pillars" aria-label="核心特性">
          <li>
            <AppIcon name="pin" :size="14" />
            <span>高德真实 POI 坐标</span>
          </li>
          <li>
            <AppIcon name="route" :size="14" />
            <span>沿道路实测里程耗时</span>
          </li>
          <li>
            <AppIcon name="sparkles" :size="14" />
            <span>LangGraph 多节点协同</span>
          </li>
        </ul>
      </div>
    </section>

    <!-- ========== 主工作区：左侧表单 + 右侧实时行程档案卡 ========== -->
    <div class="workspace">
      <form
        id="trip-form"
        class="composer"
        novalidate
        @submit.prevent="handleSubmit"
      >
        <!-- ---------- 01 目的地与日程 ---------- -->
        <section class="panel">
          <header class="panel__head">
            <span class="panel__index num">01</span>
            <div class="panel__heading">
              <h2 class="h3 panel__title">目的地与日程</h2>
              <p class="meta">填城市名并选择起止日期，也可一键选用灵感预设</p>
            </div>
          </header>

          <div class="panel__body">
            <Field
              label="目的地城市"
              html-for="city"
              :error="errors.city"
            >
              <TextInput
                id="city"
                v-model="form.city"
                placeholder="输入城市名，例如杭州、成都、大理"
                autocomplete="off"
              />
            </Field>

            <!-- 热门目的地快捷填充 -->
            <div class="presets" aria-label="热门目的地灵感">
              <span class="presets__label">灵感城市</span>
              <div class="presets__chips">
                <button
                  v-for="city in curatedCities"
                  :key="city"
                  type="button"
                  class="chip"
                  :class="{ 'is-active': form.city.trim() === city }"
                  @click="selectCity(city)"
                >
                  {{ city }}
                </button>
              </div>
            </div>

            <div class="dates-block">
              <div class="dates-block__top">
                <span class="dates-block__label">起止日期</span>
                <div class="dates-block__quick">
                  <button
                    v-for="preset in durationPresets"
                    :key="preset.label"
                    type="button"
                    class="quick-link"
                    @click="applyDurationPreset(preset.days, preset.weekend)"
                  >
                    {{ preset.label }}
                  </button>
                </div>
              </div>

              <DateRangePicker
                v-model:start-date="form.startDate"
                v-model:end-date="form.endDate"
                :min="today"
                :max-days="30"
                :start-error="errors.startDate"
                :end-error="errors.endDate"
              />
            </div>

            <!-- 行程长度标尺 -->
            <div class="ruler" aria-live="polite">
              <div class="ruler__head">
                <div class="ruler__metric">
                  <span class="ruler__value num">{{ travelDays }}</span>
                  <span class="ruler__unit">天行程</span>
                </div>
                <p class="ruler__note meta">
                  {{ dateHint || '选择起止日期后自动计算跨度，周末将高亮标出' }}
                </p>
              </div>

              <div v-if="rulerTicks.length > 0" class="ruler__ticks" aria-hidden="true">
                <span
                  v-for="day in rulerTicks"
                  :key="day"
                  class="ruler__tick"
                  :class="{ 'is-weekend': isWeekend(day) }"
                >
                  <span class="ruler__bar" />
                  <span class="ruler__tick-label num">{{ day }}</span>
                </span>
              </div>
            </div>
          </div>
        </section>

        <!-- ---------- 02 出行与下榻 ---------- -->
        <section class="panel">
          <header class="panel__head">
            <span class="panel__index num">02</span>
            <div class="panel__heading">
              <h2 class="h3 panel__title">出行方式与下榻标准</h2>
              <p class="meta">决定景点衔接节奏与每晚酒店的推荐档位</p>
            </div>
          </header>

          <div class="panel__body panel__body--spacious">
            <div class="choice-group">
              <span class="choice-group__label">城市交通方式</span>
              <div class="choice-grid choice-grid--four" role="radiogroup" aria-label="交通方式">
                <button
                  v-for="opt in transportationOptions"
                  :key="opt.value"
                  type="button"
                  role="radio"
                  :aria-checked="form.transportation === opt.value"
                  class="choice-card"
                  :class="{ 'is-selected': form.transportation === opt.value }"
                  @click="form.transportation = opt.value"
                >
                  <span class="choice-card__icon">
                    <AppIcon :name="opt.icon" :size="18" />
                  </span>
                  <span class="choice-card__title">{{ opt.label }}</span>
                  <span class="choice-card__sub">{{ opt.desc }}</span>
                </button>
              </div>
            </div>

            <div class="choice-group">
              <span class="choice-group__label">酒店住宿偏好</span>
              <div class="choice-grid choice-grid--four" role="radiogroup" aria-label="住宿偏好">
                <button
                  v-for="opt in accommodationOptions"
                  :key="opt.value"
                  type="button"
                  role="radio"
                  :aria-checked="form.accommodation === opt.value"
                  class="choice-card"
                  :class="{ 'is-selected': form.accommodation === opt.value }"
                  @click="form.accommodation = opt.value"
                >
                  <span class="choice-card__tier">{{ opt.tier }}</span>
                  <span class="choice-card__title">{{ opt.label }}</span>
                  <span class="choice-card__sub">{{ opt.desc }}</span>
                </button>
              </div>
            </div>
          </div>
        </section>

        <!-- ---------- 03 探索偏好与特别说明 ---------- -->
        <section class="panel">
          <header class="panel__head">
            <span class="panel__index num">03</span>
            <div class="panel__heading">
              <h2 class="h3 panel__title">探索偏好与特别交代</h2>
              <p class="meta">每个偏好都会单独检索一轮高德景点，去重后按地理位置统筹排程</p>
            </div>
          </header>

          <div class="panel__body panel__body--spacious">
            <div class="choice-group">
              <span class="choice-group__label">旅行主题（可多选）</span>
              <ToggleGroup v-model="form.preferences" :options="preferenceOptions" />
            </div>

            <Field
              label="特别交代（选填）"
              html-for="freeText"
              hint="例如：带老人同行节奏放缓、想看西湖日出、偏爱本地老字号、对海鲜过敏"
            >
              <TextArea
                id="freeText"
                v-model="form.freeText"
                :rows="3"
                :maxlength="500"
                placeholder="写下你的个人习惯或必去心愿，留空则由系统均衡编排"
              />
            </Field>
          </div>
        </section>

        <!-- 移动端提交条（桌面端按钮位于右侧实时档案卡内） -->
        <div class="mobile-submit">
          <AppButton type="submit" variant="solid" size="lg" block :disabled="loading">
            <AppIcon :name="loading ? 'clock' : 'sparkles'" :size="17" />
            <span>{{ loading ? '正在编排您的行程…' : '生成专属行程' }}</span>
          </AppButton>

          <div v-if="loading" class="mobile-submit__progress">
            <Meter :value="progress" />
            <div class="progress-caption">
              <span class="meta">{{ status || '正在连接服务…' }}</span>
              <span class="meta num">{{ Math.round(progress) }}%</span>
            </div>
          </div>

          <Notice v-if="failure" tone="warn" title="行程暂时未能生成">
            {{ failure }}
          </Notice>
        </div>
      </form>

      <!-- ========== 右侧：实时定制行程档案卡（Sticky） ========== -->
      <aside class="dossier-col" aria-label="行程定制预览">
        <div class="dossier">
          <div class="dossier__head">
            <div class="dossier__head-top">
              <span class="dossier__eyebrow">TRIP DOSSIER</span>
              <span class="dossier__badge num">
                {{ travelDays > 0 ? `${travelDays} DAYS` : 'READY' }}
              </span>
            </div>
            <p class="dossier__city">
              {{ form.city.trim() || '选择您的下一站' }}
            </p>
            <p class="dossier__dates num">
              {{ formattedSpan || '待设定出发与返程日期' }}
            </p>
          </div>

          <div class="dossier__body">
            <dl class="dossier__specs">
              <div class="dossier__row">
                <dt>交通方式</dt>
                <dd>{{ form.transportation }}</dd>
              </div>
              <div class="dossier__row">
                <dt>下榻标准</dt>
                <dd>{{ form.accommodation }}</dd>
              </div>
              <div class="dossier__row dossier__row--stack">
                <dt>探索偏好</dt>
                <dd>
                  <div v-if="form.preferences.length > 0" class="dossier__tags">
                    <span
                      v-for="pref in form.preferences"
                      :key="pref"
                      class="dossier__tag"
                    >
                      {{ pref }}
                    </span>
                  </div>
                  <span v-else class="dossier__placeholder">均衡推荐经典与风物</span>
                </dd>
              </div>
              <div v-if="form.freeText.trim()" class="dossier__row dossier__row--stack">
                <dt>特别说明</dt>
                <dd class="dossier__note">{{ form.freeText.trim() }}</dd>
              </div>
            </dl>

            <div class="dossier__action">
              <AppButton
                type="button"
                variant="solid"
                size="lg"
                block
                :disabled="loading"
                @click="handleSubmit"
              >
                <AppIcon :name="loading ? 'clock' : 'sparkles'" :size="17" />
                <span>{{ loading ? '正在编排行程…' : '生成专属行程' }}</span>
              </AppButton>

              <div v-if="loading" class="pipeline">
                <Meter :value="progress" />
                <div class="progress-caption">
                  <span class="pipeline__status">{{ status || '正在连接服务…' }}</span>
                  <span class="meta num">{{ Math.round(progress) }}%</span>
                </div>
                <ol class="pipeline__steps">
                  <li
                    v-for="step in pipelineSteps"
                    :key="step.label"
                    class="pipeline__step"
                    :class="{
                      'is-done': progress >= step.doneAt,
                      'is-active': progress >= step.startAt && progress < step.doneAt,
                    }"
                  >
                    <span class="pipeline__dot" aria-hidden="true" />
                    <span>{{ step.label }}</span>
                  </li>
                </ol>
              </div>

              <p v-else class="dossier__hint meta">
                通常需要 10–15 秒，期间实时呈现高德检索与编排进度。
              </p>
            </div>

            <Notice v-if="failure" tone="warn" title="行程暂时未能生成">
              {{ failure }}
            </Notice>
          </div>
        </div>

        <!-- 交付内容透明说明 -->
        <div class="deliverables">
          <h3 class="deliverables__title">这份行程将为您交付</h3>
          <ul class="deliverables__grid">
            <li>
              <AppIcon name="pin" :size="15" />
              <div>
                <strong>实景测点</strong>
                <span>每日 2–3 处高德真实 POI，含坐标与票价</span>
              </div>
            </li>
            <li>
              <AppIcon name="route" :size="15" />
              <div>
                <strong>道路实测</strong>
                <span>相邻景点真实步行里程与耗时，非直线估算</span>
              </div>
            </li>
            <li>
              <AppIcon name="sun" :size="15" />
              <div>
                <strong>天气与预算</strong>
                <span>逐日高德天气预报与四项预算汇总</span>
              </div>
            </li>
            <li>
              <AppIcon name="download" :size="15" />
              <div>
                <strong>编辑与导出</strong>
                <span>支持调序重算路线，一键导出高清长图或 PDF</span>
              </div>
            </li>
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
import AppButton from '@/ui/AppButton.vue'
import DateRangePicker from '@/ui/DateRangePicker.vue'
import Field from '@/ui/Field.vue'
import Meter from '@/ui/Meter.vue'
import Notice from '@/ui/Notice.vue'
import TextArea from '@/ui/TextArea.vue'
import TextInput from '@/ui/TextInput.vue'
import ToggleGroup from '@/ui/ToggleGroup.vue'
import { toast } from '@/ui/toast'
import { cacheTripPlan, streamTripPlan } from '@/services/api'
import type { TripFormData, TripPlan } from '@/types'

const router = useRouter()

const form = reactive({
  city: '',
  startDate: '',
  endDate: '',
  transportation: '公共交通',
  accommodation: '经济型酒店',
  preferences: [] as string[],
  freeText: '',
})

const loading = ref(false)
const progress = ref(0)
const status = ref('')
const failure = ref('')
const touched = ref(false)

const errors = reactive({ city: '', startDate: '', endDate: '' })

let abortController: AbortController | null = null

const curatedCities = ['杭州', '成都', '西安', '大理', '厦门', '苏州', '北京', '重庆']

const durationPresets = [
  { label: '本周末 · 2 天', days: 2, weekend: true },
  { label: '经典 · 3 天', days: 3, weekend: false },
  { label: '深度 · 5 天', days: 5, weekend: false },
]

const transportationOptions: Array<{
  value: string
  label: string
  desc: string
  icon: IconName
}> = [
  { value: '公共交通', label: '公共交通', desc: '地铁与公交串联', icon: 'train' },
  { value: '自驾', label: '自驾', desc: '灵活自由往返', icon: 'car' },
  { value: '步行', label: '步行', desc: '慢节奏城市漫游', icon: 'walk' },
  { value: '混合', label: '混合', desc: '步行结合打车', icon: 'route' },
]

const accommodationOptions = [
  { value: '经济型酒店', label: '经济型酒店', tier: 'LITE', desc: '洁净便捷高性价比' },
  { value: '舒适型酒店', label: '舒适型酒店', tier: 'PLUS', desc: '口碑优选品质体验' },
  { value: '豪华酒店', label: '豪华酒店', tier: 'LUXE', desc: '奢华度假与景观' },
  { value: '民宿', label: '民宿', tier: 'LOCAL', desc: '在地风物与人情味' },
]

const preferenceOptions: Array<{ value: string; label: string; icon: IconName }> = [
  { value: '历史文化', label: '历史文化', icon: 'building' },
  { value: '自然风光', label: '自然风光', icon: 'mountain' },
  { value: '美食', label: '美食', icon: 'food' },
  { value: '购物', label: '购物', icon: 'shopping' },
  { value: '艺术', label: '艺术', icon: 'palette' },
  { value: '休闲', label: '休闲', icon: 'coffee' },
]

const pipelineSteps = [
  { label: '解析目的地城市坐标', startAt: 0, doneAt: 20 },
  { label: '并行检索高德景点、酒店与天气', startAt: 20, doneAt: 70 },
  { label: '大模型按地理位置编排日程', startAt: 70, doneAt: 92 },
  { label: '校验路线结构并生成档案', startAt: 92, doneAt: 100 },
]

/* ----------------------------------------------------------------------------
   日期计算与快捷选择
   ---------------------------------------------------------------------------- */

function formatISODate(date: Date): string {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

const today = formatISODate(new Date())

function parseDate(value: string): Date | null {
  if (!value) return null
  const [year, month, day] = value.split('-').map(Number)
  if (!year || !month || !day) return null
  const date = new Date(Date.UTC(year, month - 1, day, 12))
  return Number.isNaN(date.getTime()) ? null : date
}

function daysBetween(start: string, end: string): number {
  const a = parseDate(start)
  const b = parseDate(end)
  if (!a || !b) return 0
  return Math.round((b.getTime() - a.getTime()) / 86_400_000) + 1
}

function selectCity(city: string): void {
  form.city = city
}

function applyDurationPreset(days: number, weekend: boolean): void {
  const base = new Date()
  if (weekend) {
    const weekday = base.getDay()
    const daysUntilSaturday = (6 - weekday + 7) % 7 || 7
    base.setDate(base.getDate() + daysUntilSaturday)
  } else {
    base.setDate(base.getDate() + 1)
  }
  const end = new Date(base)
  end.setDate(base.getDate() + days - 1)
  form.startDate = formatISODate(base)
  form.endDate = formatISODate(end)
}

const travelDays = computed(() => {
  const days = daysBetween(form.startDate, form.endDate)
  return days > 0 ? days : 0
})

const rulerTicks = computed(() => {
  const days = travelDays.value
  if (days <= 0) return []
  return Array.from({ length: Math.min(days, 30) }, (_, index) => index + 1)
})

function isWeekend(dayIndex: number): boolean {
  const start = parseDate(form.startDate)
  if (!start) return false
  const date = new Date(start.getTime() + (dayIndex - 1) * 86_400_000)
  const weekday = date.getUTCDay()
  return weekday === 0 || weekday === 6
}

const formattedSpan = computed(() => {
  const start = parseDate(form.startDate)
  const end = parseDate(form.endDate)
  if (!start || !end || travelDays.value <= 0) return ''
  const fmt = (date: Date) => `${date.getUTCMonth() + 1} 月 ${date.getUTCDate()} 日`
  return `${fmt(start)} — ${fmt(end)}`
})

const dateHint = computed(() => {
  if (!form.startDate || !form.endDate) return ''
  const days = travelDays.value
  if (days <= 0) return '返程日期早于出发日期，请重新选择。'
  if (days > 30) return '单次行程最长支持 30 天，请缩短日期范围。'
  return `${formattedSpan.value}，共 ${days} 天。`
})

/* ----------------------------------------------------------------------------
   校验与提交
   ---------------------------------------------------------------------------- */

function validate(): boolean {
  errors.city = form.city.trim() ? '' : '请填写目的地城市'
  errors.startDate = form.startDate ? '' : '请选择出发日期'
  errors.endDate = form.endDate ? '' : '请选择返程日期'

  if (!errors.startDate && !errors.endDate) {
    const days = travelDays.value
    if (days <= 0) {
      errors.endDate = '返程日期不能早于出发日期'
    } else if (days > 30) {
      errors.endDate = '单次行程最长 30 天'
    }
  }

  return !errors.city && !errors.startDate && !errors.endDate
}

watch(
  () => [form.city, form.startDate, form.endDate],
  () => {
    if (touched.value) validate()
  },
)

onBeforeUnmount(() => {
  abortController?.abort()
  abortController = null
})

async function handleSubmit(): Promise<void> {
  if (loading.value) return
  touched.value = true
  failure.value = ''
  if (!validate()) {
    toast.warn('请先补全目的地与起止日期')
    return
  }

  loading.value = true
  progress.value = 0
  status.value = '正在连接服务…'

  abortController = new AbortController()
  let plan: TripPlan | null = null

  const payload: TripFormData = {
    city: form.city.trim(),
    start_date: form.startDate,
    end_date: form.endDate,
    transportation: form.transportation,
    accommodation: form.accommodation,
    preferences: form.preferences,
    free_text_input: form.freeText.trim(),
  }

  try {
    await streamTripPlan(
      payload,
      (event) => {
        if (event.type === 'progress') {
          progress.value = Math.max(progress.value, event.progress)
          status.value = event.message
        } else if (event.type === 'result') {
          plan = event.data
        } else if (event.type === 'error') {
          throw new Error(event.message)
        }
      },
      abortController.signal,
    )

    if (!plan) {
      throw new Error('后端没有返回行程数据。请检查 8000 端口服务是否正常运行。')
    }

    progress.value = 100
    status.value = '行程已就绪'
    cacheTripPlan(plan)
    toast.success('专属行程已生成')
    router.push('/result')
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') return
    failure.value =
      error instanceof Error ? error.message : '生成行程时出现未知错误'
  } finally {
    abortController = null
    loading.value = false
    if (failure.value) {
      progress.value = 0
      status.value = ''
    }
  }
}
</script>

<style scoped>
.home {
  max-width: var(--page-max);
  margin: 0 auto;
  padding: var(--gap-5) var(--gap-5) 0;
}

/* ============================================================================
   沉浸式杂志首图
   ============================================================================ */
.hero {
  position: relative;
  overflow: hidden;
  border-radius: var(--radius-lg);
  min-height: 276px;
  display: flex;
  align-items: flex-end;
  padding: 2.5rem 2.75rem;
  margin-bottom: var(--gap-6);
  background-color: var(--obsidian);
  border: 1px solid rgba(255, 255, 255, 0.14);
  box-shadow: var(--shadow-lg);
}

.hero__media {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: center 46%;
  transform: scale(1.01);
}

.hero__scrim {
  position: absolute;
  inset: 0;
  background:
    linear-gradient(
      98deg,
      rgba(15, 24, 20, 0.88) 0%,
      rgba(15, 24, 20, 0.64) 48%,
      rgba(15, 24, 20, 0.18) 100%
    ),
    linear-gradient(
      180deg,
      rgba(15, 24, 20, 0.12) 0%,
      rgba(15, 24, 20, 0.5) 100%
    );
}

.hero__content {
  position: relative;
  z-index: 2;
  max-width: 39rem;
  color: var(--ink-on-dark);
}

.hero__eyebrow {
  font-size: var(--text-xs);
  font-weight: 600;
  letter-spacing: 0.14em;
  color: var(--brass-light);
  margin-bottom: 0.65rem;
}

.hero__title {
  margin: 0 0 0.75rem;
  color: #ffffff;
  letter-spacing: 0.01em;
}

.hero__lede {
  margin: 0 0 1.25rem;
  font-size: var(--text-body);
  line-height: 1.72;
  color: rgba(246, 244, 239, 0.86);
  max-width: 34rem;
}

.hero__pillars {
  display: flex;
  flex-wrap: wrap;
  gap: 0.55rem;
}

.hero__pillars li {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.36rem 0.75rem;
  border-radius: var(--radius-pill);
  background-color: rgba(255, 255, 255, 0.12);
  border: 1px solid rgba(255, 255, 255, 0.18);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
  font-size: var(--text-xs);
  color: rgba(255, 255, 255, 0.92);
}

/* ============================================================================
   双栏工作区
   ============================================================================ */
.workspace {
  display: grid;
  grid-template-columns: minmax(0, 1.48fr) minmax(320px, 0.86fr);
  gap: var(--gap-6);
  align-items: start;
}

.composer {
  display: flex;
  flex-direction: column;
  gap: var(--gap-5);
  min-width: 0;
}

/* ---------- 表单卡片 ---------- */
.panel {
  background-color: var(--sheet);
  border: 1px solid var(--rule);
  border-radius: var(--radius-surface);
  padding: 1.75rem 1.875rem;
  box-shadow: var(--shadow-sm);
}

.panel__head {
  display: flex;
  align-items: flex-start;
  gap: 0.9rem;
  padding-bottom: 1.25rem;
  margin-bottom: 1.35rem;
  border-bottom: 1px solid var(--rule);
}

.panel__index {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  border-radius: 9px;
  background-color: var(--brass-tint);
  color: var(--brass);
  font-family: var(--font-display);
  font-size: 1rem;
  font-weight: 600;
  flex-shrink: 0;
  margin-top: 2px;
}

.panel__heading {
  display: flex;
  flex-direction: column;
  gap: 0.2rem;
}

.panel__title {
  margin: 0;
  color: var(--ink);
}

.panel__body {
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
}

.panel__body--spacious {
  gap: 1.5rem;
}

/* ---------- 灵感城市快捷标签 ---------- */
.presets {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  flex-wrap: wrap;
}

.presets__label {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--ink-faint);
  flex-shrink: 0;
}

.presets__chips {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
}

.chip {
  height: 30px;
  padding: 0 0.8rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--rule-mid);
  background-color: var(--paper);
  color: var(--ink-mid);
  font-size: var(--text-xs);
  font-weight: 500;
  transition:
    background-color var(--dur-fast) var(--ease),
    border-color var(--dur-fast) var(--ease),
    color var(--dur-fast) var(--ease),
    transform var(--dur-fast) var(--ease);
}

.chip:hover {
  border-color: var(--signal);
  color: var(--signal);
  background-color: var(--signal-tint);
}

.chip.is-active {
  background-color: var(--signal);
  border-color: var(--signal);
  color: #ffffff;
}

/* ---------- 日期区 ---------- */
.dates-block {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  padding-top: 0.25rem;
}

.dates-block__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-3);
  flex-wrap: wrap;
}

.dates-block__label {
  font-size: var(--text-xs);
  font-weight: 600;
  letter-spacing: 0.04em;
  color: var(--ink-faint);
}

.dates-block__quick {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
}

.quick-link {
  padding: 0.25rem 0.65rem;
  border-radius: var(--radius-pill);
  background-color: var(--sheet-subtle);
  color: var(--ink-mid);
  font-size: var(--text-xs);
  font-weight: 500;
  transition:
    background-color var(--dur-fast) var(--ease),
    color var(--dur-fast) var(--ease);
}

.quick-link:hover {
  background-color: var(--signal-tint);
  color: var(--signal);
}

.grid {
  display: grid;
  gap: var(--gap-4);
}

.grid--two {
  grid-template-columns: 1fr 1fr;
}

/* ---------- 行程标尺 ---------- */
.ruler {
  padding: 0.9rem 1.1rem;
  border-radius: 12px;
  background-color: var(--paper);
  border: 1px solid var(--rule);
}

.ruler__head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--gap-3);
  flex-wrap: wrap;
}

.ruler__metric {
  display: inline-flex;
  align-items: baseline;
  gap: 0.35rem;
}

.ruler__value {
  font-family: var(--font-display);
  font-size: 1.75rem;
  font-weight: 600;
  line-height: 1;
  color: var(--signal);
}

.ruler__unit {
  font-size: var(--text-meta);
  font-weight: 500;
  color: var(--ink);
}

.ruler__note {
  margin: 0;
}

.ruler__ticks {
  display: flex;
  align-items: flex-end;
  gap: 4px;
  margin-top: 0.75rem;
  padding-top: 0.65rem;
  border-top: 1px solid var(--rule);
}

.ruler__tick {
  flex: 1 1 0;
  min-width: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}

.ruler__bar {
  width: 100%;
  height: 6px;
  border-radius: 999px;
  background-color: rgba(27, 77, 62, 0.25);
}

.ruler__tick.is-weekend .ruler__bar {
  background-color: var(--brass);
}

.ruler__tick-label {
  font-size: 10px;
  line-height: 1;
  color: var(--ink-faint);
}

.ruler__tick.is-weekend .ruler__tick-label {
  color: var(--brass);
  font-weight: 600;
}

/* ---------- 交通与住宿选择卡片 ---------- */
.choice-group {
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
}

.choice-group__label {
  font-size: var(--text-meta);
  font-weight: 500;
  color: var(--ink);
}

.choice-grid {
  display: grid;
  gap: 0.65rem;
}

.choice-grid--four {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.choice-card {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 0.3rem;
  padding: 0.9rem 0.95rem;
  border-radius: 12px;
  border: 1px solid var(--rule-mid);
  background-color: var(--sheet);
  text-align: left;
  box-shadow: var(--shadow-xs);
  transition:
    border-color var(--dur-base) var(--ease),
    background-color var(--dur-base) var(--ease),
    box-shadow var(--dur-base) var(--ease),
    transform var(--dur-fast) var(--ease);
}

.choice-card:hover {
  border-color: var(--rule-strong);
  transform: translateY(-1px);
  box-shadow: var(--shadow-sm);
}

.choice-card.is-selected {
  border-color: var(--signal);
  background-color: var(--signal-tint);
  box-shadow: inset 0 0 0 1px rgba(27, 77, 62, 0.14);
}

.choice-card__icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  border-radius: 8px;
  background-color: var(--paper);
  color: var(--ink-mid);
  margin-bottom: 0.2rem;
  transition:
    background-color var(--dur-fast) var(--ease),
    color var(--dur-fast) var(--ease);
}

.choice-card.is-selected .choice-card__icon {
  background-color: var(--signal);
  color: #ffffff;
}

.choice-card__tier {
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.12em;
  color: var(--brass);
  padding: 2px 6px;
  border-radius: 4px;
  background-color: var(--brass-tint);
  margin-bottom: 0.15rem;
}

.choice-card.is-selected .choice-card__tier {
  background-color: rgba(27, 77, 62, 0.14);
  color: var(--signal-dark);
}

.choice-card__title {
  font-size: var(--text-meta);
  font-weight: 600;
  color: var(--ink);
}

.choice-card__sub {
  font-size: var(--text-xs);
  line-height: 1.4;
  color: var(--ink-faint);
}

/* ============================================================================
   右侧实时行程档案卡
   ============================================================================ */
.dossier-col {
  position: sticky;
  top: calc(var(--header-h) + var(--gap-5));
  display: flex;
  flex-direction: column;
  gap: var(--gap-4);
}

.dossier {
  overflow: hidden;
  border-radius: var(--radius-surface);
  background-color: var(--sheet);
  border: 1px solid var(--rule);
  box-shadow: var(--shadow-md);
}

.dossier__head {
  padding: 1.5rem 1.625rem 1.4rem;
  background:
    radial-gradient(circle at 100% 0%, rgba(214, 184, 136, 0.2), transparent 58%),
    linear-gradient(145deg, var(--obsidian) 0%, #1c2d25 100%);
  color: var(--ink-on-dark);
}

.dossier__head-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-2);
  margin-bottom: 0.85rem;
}

.dossier__eyebrow {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.16em;
  color: var(--brass-light);
}

.dossier__badge {
  padding: 0.2rem 0.6rem;
  border-radius: var(--radius-pill);
  border: 1px solid rgba(214, 184, 136, 0.35);
  background-color: rgba(255, 255, 255, 0.06);
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.08em;
  color: var(--brass-light);
}

.dossier__city {
  font-family: var(--font-display);
  font-size: 1.875rem;
  font-weight: 500;
  line-height: 1.18;
  color: #ffffff;
  margin-bottom: 0.35rem;
}

.dossier__dates {
  font-size: var(--text-meta);
  color: var(--ink-on-dark-muted);
}

.dossier__body {
  padding: 1.4rem 1.625rem 1.625rem;
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
}

.dossier__specs {
  display: flex;
  flex-direction: column;
  gap: 0.85rem;
}

.dossier__row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--gap-3);
  padding-bottom: 0.75rem;
  border-bottom: 1px solid var(--rule);
  font-size: var(--text-meta);
}

.dossier__row:last-child {
  padding-bottom: 0;
  border-bottom: none;
}

.dossier__row--stack {
  flex-direction: column;
  align-items: stretch;
  gap: 0.45rem;
}

.dossier__row dt {
  color: var(--ink-faint);
  flex-shrink: 0;
}

.dossier__row dd {
  color: var(--ink);
  font-weight: 500;
}

.dossier__tags {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
}

.dossier__tag {
  padding: 0.22rem 0.6rem;
  border-radius: var(--radius-pill);
  background-color: var(--signal-tint);
  color: var(--signal-dark);
  font-size: var(--text-xs);
  font-weight: 500;
}

.dossier__placeholder {
  color: var(--ink-faint);
  font-weight: 400;
}

.dossier__note {
  color: var(--ink-mid);
  font-weight: 400;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.dossier__action {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  padding-top: 0.25rem;
}

.dossier__hint {
  margin: 0;
  text-align: center;
}

/* ---------- 实时编排管线进度 ---------- */
.pipeline {
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
  padding: 0.9rem 1rem;
  border-radius: 12px;
  background-color: var(--paper);
  border: 1px solid var(--rule);
}

.progress-caption {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-2);
}

.pipeline__status {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--signal-dark);
}

.pipeline__steps {
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
  padding-top: 0.35rem;
  border-top: 1px solid var(--rule);
}

.pipeline__step {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  font-size: var(--text-xs);
  color: var(--ink-faint);
}

.pipeline__dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background-color: var(--rule-mid);
  flex-shrink: 0;
}

.pipeline__step.is-done {
  color: var(--signal-dark);
}

.pipeline__step.is-done .pipeline__dot {
  background-color: var(--signal);
}

.pipeline__step.is-active {
  color: var(--ink);
  font-weight: 600;
}

.pipeline__step.is-active .pipeline__dot {
  background-color: var(--brass);
  box-shadow: 0 0 0 3px var(--brass-tint);
}

/* ---------- 交付清单 ---------- */
.deliverables {
  padding: 1.05rem 1.25rem;
  border-radius: var(--radius-surface);
  background-color: rgba(255, 255, 255, 0.72);
  border: 1px solid var(--rule);
}

.deliverables__title {
  font-family: var(--font-body);
  font-size: var(--text-xs);
  font-weight: 600;
  letter-spacing: 0.06em;
  color: var(--ink-faint);
  margin-bottom: 0.7rem;
}

.deliverables__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.75rem 0.85rem;
}

.deliverables__grid li {
  display: flex;
  align-items: flex-start;
  gap: 0.5rem;
  color: var(--signal);
}

.deliverables__grid li > div {
  display: flex;
  flex-direction: column;
  gap: 0.1rem;
  min-width: 0;
}

.deliverables__grid strong {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--ink);
}

.deliverables__grid span {
  font-size: 11px;
  line-height: 1.45;
  color: var(--ink-faint);
}

/* 移动端提交条默认隐藏 */
.mobile-submit {
  display: none;
}

/* ============================================================================
   响应式
   ============================================================================ */
@media (max-width: 1023px) {
  .workspace {
    grid-template-columns: 1fr;
  }

  .dossier-col {
    position: static;
  }

  .dossier__action {
    display: none;
  }

  .mobile-submit {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
    position: sticky;
    bottom: 0;
    z-index: 30;
    margin: 0 calc(var(--gap-5) * -1);
    padding: 0.9rem var(--gap-5) calc(0.9rem + env(safe-area-inset-bottom));
    background-color: rgba(255, 255, 255, 0.94);
    backdrop-filter: blur(14px);
    -webkit-backdrop-filter: blur(14px);
    border-top: 1px solid var(--rule-mid);
    box-shadow: 0 -8px 24px rgba(19, 28, 24, 0.06);
  }

  .mobile-submit__progress {
    display: flex;
    flex-direction: column;
    gap: 0.4rem;
  }
}

@media (max-width: 768px) {
  .home {
    padding: var(--gap-4) var(--gap-4) 0;
  }

  .hero {
    min-height: 236px;
    padding: 1.75rem 1.5rem;
    border-radius: var(--radius-surface);
    margin-bottom: var(--gap-5);
  }

  .hero__lede {
    font-size: var(--text-meta);
    margin-bottom: 1rem;
  }

  .panel {
    padding: 1.35rem 1.25rem;
  }

  .grid--two {
    grid-template-columns: 1fr;
  }

  .choice-grid--four {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .mobile-submit {
    margin: 0 calc(var(--gap-4) * -1);
    padding: 0.85rem var(--gap-4) calc(0.85rem + env(safe-area-inset-bottom));
  }
}

@media (max-width: 380px) {
  .ruler__tick-label {
    display: none;
  }
}
</style>
