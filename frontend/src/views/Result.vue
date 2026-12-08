<template>
  <div class="result">
    <!-- ========== 无数据空状态 ========== -->
    <div v-if="!tripPlan" class="empty-card">
      <div class="empty-card__icon" aria-hidden="true">
        <AppIcon name="compass" :size="28" />
      </div>
      <p class="eyebrow">NO ITINERARY FOUND</p>
      <h1 class="h1 empty-card__title">还没有生成的行程档案</h1>
      <p class="prose empty-card__text">
        这里会呈现您最近一次规划的专属行程、实时道路路线与逐日预算。先回到首页填一份行程单吧。
      </p>
      <AppButton variant="solid" size="lg" @click="goBack">
        <AppIcon name="sparkles" :size="16" />
        <span>开始定制行程</span>
      </AppButton>
    </div>

    <!-- ========== 有数据：完整行程档案 ========== -->
    <div v-else class="dossier-export" data-export-root>
      <!-- 顶部深邃杂志抬头 + 四格摘要 -->
      <section class="masthead-card">
        <div class="masthead-card__hero">
          <div class="masthead-card__top">
            <button type="button" class="back-btn" @click="goBack">
              <AppIcon name="back" :size="15" />
              <span>重新规划</span>
            </button>

            <div class="masthead-card__actions">
              <template v-if="!editMode">
                <button type="button" class="ghost-btn" @click="toggleEditMode">
                  <AppIcon name="edit" :size="14" />
                  <span>编辑行程</span>
                </button>
                <button type="button" class="ghost-btn" @click="exportAsImage">
                  <AppIcon name="download" :size="14" />
                  <span>导出图片</span>
                </button>
                <button type="button" class="ghost-btn ghost-btn--accent" @click="exportAsPdf">
                  <AppIcon name="download" :size="14" />
                  <span>导出 PDF</span>
                </button>
              </template>

              <template v-else>
                <button type="button" class="ghost-btn" @click="cancelEdit">
                  取消修改
                </button>
                <button
                  type="button"
                  class="ghost-btn ghost-btn--save"
                  @click="saveChanges"
                >
                  <AppIcon name="check" :size="14" />
                  <span>保存修改</span>
                </button>
              </template>
            </div>
          </div>

          <div class="masthead-card__main">
            <p class="masthead-card__eyebrow">BESPOKE ITINERARY DOSSIER</p>
            <h1 class="display masthead-card__title">{{ tripPlan.city }}</h1>
            <p class="masthead-card__dates num">
              <AppIcon name="calendar" :size="15" />
              <span>
                {{ formatDate(tripPlan.start_date) }} — {{ formatDate(tripPlan.end_date) }}
                · 共 {{ tripPlan.days.length }} 天
              </span>
            </p>
          </div>
        </div>

        <!-- 四格核心指标 -->
        <dl class="summary">
          <div class="summary__cell">
            <dt class="summary__label">精选测点</dt>
            <dd class="summary__value num">
              {{ totalAttractions }}<span class="summary__unit">处</span>
            </dd>
          </div>
          <div class="summary__cell">
            <dt class="summary__label">行程跨度</dt>
            <dd class="summary__value num">
              {{ tripPlan.days.length }}<span class="summary__unit">天</span>
            </dd>
          </div>
          <div class="summary__cell">
            <dt class="summary__label">预估总预算</dt>
            <dd class="summary__value num">
              {{ tripPlan.budget ? `¥${tripPlan.budget.total}` : '—' }}
              <span v-if="dailyBudgetAvg" class="summary__sub">
                日均 ¥{{ dailyBudgetAvg }}
              </span>
            </dd>
          </div>
          <div class="summary__cell">
            <dt class="summary__label">数据来源</dt>
            <dd class="summary__value summary__value--text">
              {{ metaSource }}
            </dd>
          </div>
        </dl>
      </section>

      <!-- 吸顶按天与区块快速导航栏 -->
      <nav class="day-nav" aria-label="行程天数导航">
        <div class="day-nav__scroll">
          <button
            v-for="(day, dayIndex) in tripPlan.days"
            :key="day.date"
            type="button"
            class="day-pill"
            :class="{ 'is-active': dayIndex === selectedDayIndex }"
            @click="selectDay(dayIndex, true)"
          >
            <span class="day-pill__num num">D{{ day.day_index + 1 }}</span>
            <span class="day-pill__label">第 {{ day.day_index + 1 }} 天</span>
            <span class="day-pill__date num">{{ shortDate(day.date) }}</span>
          </button>

          <span v-if="tripPlan.budget || tripPlan.weather_info.length > 0" class="day-nav__sep" />

          <button
            v-if="tripPlan.budget"
            type="button"
            class="day-pill day-pill--sec"
            @click="scrollToSection('budget')"
          >
            <AppIcon name="wallet" :size="14" />
            <span>预算明细</span>
          </button>

          <button
            v-if="tripPlan.weather_info.length > 0"
            type="button"
            class="day-pill day-pill--sec"
            @click="scrollToSection('weather')"
          >
            <AppIcon name="sun" :size="14" />
            <span>行程天气</span>
          </button>
        </div>
      </nav>

      <!-- 正文区域 -->
      <div class="sheet-body">
        <Notice v-if="warnings.length > 0" tone="note" title="行程生成说明" class="warnings">
          <ul>
            <li v-for="(warning, index) in warnings" :key="index">{{ warning }}</li>
          </ul>
        </Notice>

        <div class="layout">
          <!-- ================= 左侧：逐日行程章节 ================= -->
          <div class="days">
            <section
              v-for="(day, dayIndex) in tripPlan.days"
              :id="`day-${dayIndex}`"
              :key="day.date"
              :ref="(el) => setDayRef(el as HTMLElement | null, dayIndex)"
              class="day"
              :class="{ 'is-current': dayIndex === selectedDayIndex }"
            >
              <!-- 当天章节抬头 -->
              <header class="day__head">
                <div class="day__head-main">
                  <span class="day__tag num">DAY {{ pad2(day.day_index + 1) }}</span>
                  <h2 class="h2 day__title">第 {{ day.day_index + 1 }} 天</h2>
                  <span class="day__date meta num">{{ formatDate(day.date) }}</span>
                </div>

                <div class="day__head-meta">
                  <span v-if="weatherForDate(day.date)" class="day__chip day__chip--weather">
                    <AppIcon
                      :name="weatherIcon(weatherForDate(day.date)!.day_weather)"
                      :size="14"
                    />
                    <span class="num">
                      {{ weatherForDate(day.date)!.day_weather }}
                      {{ weatherForDate(day.date)!.night_temp }}°–{{ weatherForDate(day.date)!.day_temp }}°
                    </span>
                  </span>

                  <span v-if="day.transportation" class="day__chip">
                    {{ day.transportation }}
                  </span>

                  <button
                    v-if="dayIndex !== selectedDayIndex"
                    type="button"
                    class="day__focus"
                    @click="selectDay(dayIndex, false)"
                  >
                    <AppIcon name="map" :size="13" />
                    <span>在地图查看</span>
                  </button>
                  <span v-else class="day__active-indicator">
                    <span class="day__active-dot" aria-hidden="true" />
                    <span>地图同步中</span>
                  </span>
                </div>
              </header>

              <p v-if="day.description" class="day__desc prose">
                {{ day.description }}
              </p>

              <!-- ---------- 导线（景点时间轴） ---------- -->
              <ol class="traverse">
                <template
                  v-for="(attraction, attrIndex) in day.attractions"
                  :key="`${day.date}-${attrIndex}-${attraction.name}`"
                >
                  <li class="station">
                    <div class="station__rail" aria-hidden="true">
                      <span class="station__marker num">{{ pad2(attrIndex + 1) }}</span>
                      <span
                        v-if="attrIndex < day.attractions.length - 1"
                        class="station__line"
                      />
                    </div>

                    <article class="station__card">
                      <div class="station__card-inner">
                        <div class="station__content">
                          <div class="station__head">
                            <h3 class="station__name">{{ attraction.name }}</h3>
                            <span
                              v-if="attraction.ticket_price > 0"
                              class="station__price num"
                            >
                              ¥{{ attraction.ticket_price }}
                            </span>
                            <span v-else class="station__price station__price--free">
                              免费开放
                            </span>
                          </div>

                          <p class="station__addr meta">
                            <AppIcon name="pin" :size="13" />
                            <span>{{ attraction.address }}</span>
                          </p>

                          <div class="station__facts">
                            <span class="fact-chip num">
                              <AppIcon name="clock" :size="13" />
                              <span>游览 {{ attraction.visit_duration }} 分钟</span>
                            </span>
                            <span v-if="attraction.rating" class="fact-chip fact-chip--brass num">
                              <AppIcon name="star" :size="13" />
                              <span>评分 {{ attraction.rating }}</span>
                            </span>
                            <span v-if="coordsOf(attraction)" class="fact-chip fact-chip--subtle num">
                              <AppIcon name="compass" :size="13" />
                              <span>{{ coordsOf(attraction) }}</span>
                            </span>
                          </div>

                          <p v-if="attraction.description" class="station__desc">
                            {{ attraction.description }}
                          </p>
                        </div>

                        <figure
                          v-if="photoOf(attraction)"
                          class="station__photo"
                        >
                          <img
                            :src="photoOf(attraction)!"
                            :alt="attraction.name"
                            loading="lazy"
                            @error="markPhotoBroken(photoOf(attraction)!)"
                          />
                        </figure>
                      </div>

                      <!-- 编辑模式 -->
                      <div v-if="editMode" class="station__edit">
                        <Field label="地址" :html-for="`addr-${dayIndex}-${attrIndex}`">
                          <TextInput
                            :id="`addr-${dayIndex}-${attrIndex}`"
                            v-model="attraction.address"
                          />
                        </Field>
                        <Field
                          label="游览时长"
                          :html-for="`dur-${dayIndex}-${attrIndex}`"
                        >
                          <NumberField
                            :id="`dur-${dayIndex}-${attrIndex}`"
                            v-model="attraction.visit_duration"
                            :min="10"
                            :max="480"
                            unit="分钟"
                          />
                        </Field>
                        <Field label="景点说明" :html-for="`desc-${dayIndex}-${attrIndex}`" wide>
                          <TextArea
                            :id="`desc-${dayIndex}-${attrIndex}`"
                            v-model="attraction.description"
                            :rows="2"
                          />
                        </Field>

                        <div class="station__tools">
                          <AppButton
                            variant="line"
                            :disabled="attrIndex === 0"
                            @click="moveAttraction(dayIndex, attrIndex, 'up')"
                          >
                            <AppIcon name="up" :size="14" />
                            <span>上移</span>
                          </AppButton>
                          <AppButton
                            variant="line"
                            :disabled="attrIndex === day.attractions.length - 1"
                            @click="moveAttraction(dayIndex, attrIndex, 'down')"
                          >
                            <AppIcon name="down" :size="14" />
                            <span>下移</span>
                          </AppButton>
                          <AppButton
                            variant="quiet"
                            class="station__delete"
                            :disabled="day.attractions.length <= 1"
                            @click="deleteAttraction(dayIndex, attrIndex)"
                          >
                            <AppIcon name="trash" :size="14" />
                            <span>删除测点</span>
                          </AppButton>
                        </div>
                      </div>
                    </article>
                  </li>

                  <!-- 相邻路段实测距离 -->
                  <li
                    v-if="attrIndex < day.attractions.length - 1"
                    class="leg"
                    aria-hidden="true"
                  >
                    <span class="leg__rail">
                      <span class="leg__line" />
                    </span>
                    <div class="leg__pill num">
                      <AppIcon name="walk" :size="13" />
                      <span>{{ legText(dayIndex, attrIndex) }}</span>
                    </div>
                  </li>
                </template>
              </ol>

              <!-- ---------- 当晚住宿 ---------- -->
              <div v-if="day.hotel" class="lodging">
                <div class="subhead">
                  <AppIcon name="bed" :size="15" />
                  <span>当晚下榻</span>
                </div>
                <div class="lodging__card">
                  <div class="lodging__top">
                    <h3 class="lodging__name">{{ day.hotel.name }}</h3>
                    <span v-if="day.hotel.estimated_cost" class="lodging__cost num">
                      约 ¥{{ day.hotel.estimated_cost }} / 晚
                    </span>
                  </div>
                  <p class="lodging__addr meta">
                    <AppIcon name="pin" :size="13" />
                    <span>{{ day.hotel.address }}</span>
                  </p>
                  <div class="lodging__facts">
                    <span v-if="day.hotel.price_range" class="fact-chip">
                      {{ day.hotel.price_range }}
                    </span>
                    <span v-if="day.hotel.rating" class="fact-chip fact-chip--brass num">
                      <AppIcon name="star" :size="12" />
                      <span>评分 {{ day.hotel.rating }}</span>
                    </span>
                    <span v-if="day.hotel.type" class="fact-chip fact-chip--subtle">
                      {{ day.hotel.type }}
                    </span>
                  </div>
                </div>
              </div>

              <!-- ---------- 风味三餐 ---------- -->
              <div v-if="day.meals.length > 0" class="meals">
                <div class="subhead">
                  <AppIcon name="food" :size="15" />
                  <span>风味三餐</span>
                </div>
                <div class="meals__grid">
                  <article v-for="meal in day.meals" :key="meal.type" class="meal-card">
                    <div class="meal-card__top">
                      <span class="meal-card__type">{{ mealLabel(meal.type) }}</span>
                      <span v-if="meal.estimated_cost" class="meal-card__cost num">
                        ¥{{ meal.estimated_cost }}
                      </span>
                    </div>
                    <p class="meal-card__name">{{ meal.name }}</p>
                    <p v-if="meal.description" class="meal-card__desc meta">
                      {{ meal.description }}
                    </p>
                  </article>
                </div>
              </div>

              <!-- ---------- 当天贴士 ---------- -->
              <div v-if="day.tips && day.tips.length > 0" class="tips">
                <div class="subhead">
                  <AppIcon name="info" :size="15" />
                  <span>当天贴士</span>
                </div>
                <ul class="tips__list">
                  <li v-for="(tip, tipIndex) in day.tips" :key="tipIndex">{{ tip }}</li>
                </ul>
              </div>
            </section>

            <!-- ---------- 预算明细（含可视化构成条） ---------- -->
            <section v-if="tripPlan.budget" id="budget" class="editorial-card budget">
              <div class="editorial-card__head">
                <div>
                  <p class="eyebrow">BUDGET BREAKDOWN</p>
                  <h2 class="h2 editorial-card__title">预算明细</h2>
                </div>
                <div class="budget__total-box">
                  <span class="meta">预估合计</span>
                  <strong class="budget__total-val num">¥{{ tripPlan.budget.total }}</strong>
                </div>
              </div>

              <!-- 比例构成条 -->
              <div v-if="activeBudgetSegments.length > 0" class="budget__bar" aria-hidden="true">
                <span
                  v-for="seg in activeBudgetSegments"
                  :key="seg.key"
                  class="budget__seg"
                  :style="{ width: `${seg.pct}%`, backgroundColor: seg.color }"
                  :title="`${seg.label} ¥${seg.amount}`"
                />
              </div>

              <dl class="budget__grid">
                <div v-for="seg in budgetSegments" :key="seg.key" class="budget__item">
                  <dt class="budget__label">
                    <span class="budget__dot" :style="{ backgroundColor: seg.color }" />
                    <span>{{ seg.label }}</span>
                  </dt>
                  <dd class="budget__amount num">
                    <strong>¥{{ seg.amount }}</strong>
                    <span class="meta">{{ seg.pct }}%</span>
                  </dd>
                </div>
              </dl>

              <p class="budget__note meta">
                计价单位：{{ tripPlan.budget.currency || 'CNY' }}。
                门票、餐饮与住宿均为参考区间估值，实际以现场消费为准。
              </p>
            </section>

            <!-- ---------- 整体建议 ---------- -->
            <section v-if="tripPlan.overall_suggestions" class="editorial-card advice">
              <p class="eyebrow">CONCIERGE NOTE</p>
              <h2 class="h2 editorial-card__title">整体出行建议</h2>
              <blockquote class="advice__quote">
                {{ tripPlan.overall_suggestions }}
              </blockquote>
            </section>

            <!-- ---------- 行程天气 ---------- -->
            <section
              v-if="tripPlan.weather_info.length > 0"
              id="weather"
              class="editorial-card weather"
            >
              <p class="eyebrow">WEATHER FORECAST</p>
              <h2 class="h2 editorial-card__title">行程天气预报</h2>

              <div class="weather__wrap">
                <table class="weather__table">
                  <thead>
                    <tr>
                      <th scope="col">日期</th>
                      <th scope="col">白天</th>
                      <th scope="col">夜间</th>
                      <th scope="col">风向风力</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="item in tripPlan.weather_info" :key="item.date">
                      <td class="weather__date num">{{ formatDate(item.date) }}</td>
                      <td>
                        <span class="weather__cell">
                          <AppIcon :name="weatherIcon(item.day_weather)" :size="16" class="weather__ico" />
                          <span>{{ item.day_weather }}</span>
                          <span class="weather__temp weather__temp--high num">{{ item.day_temp }}°</span>
                        </span>
                      </td>
                      <td>
                        <span class="weather__cell">
                          <AppIcon :name="weatherIcon(item.night_weather)" :size="16" class="weather__ico" />
                          <span>{{ item.night_weather }}</span>
                          <span class="weather__temp num">{{ item.night_temp }}°</span>
                        </span>
                      </td>
                      <td class="meta">{{ item.wind_direction }} {{ item.wind_power }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>
          </div>

          <!-- ================= 右侧：吸顶交互地图图版 ================= -->
          <aside class="plate" aria-label="当天路线图">
            <div class="plate__card">
              <header class="plate__head">
                <div class="plate__head-info">
                  <span class="plate__eyebrow num">
                    DAY {{ pad2(selectedDayIndex + 1) }} ROUTE
                  </span>
                  <h2 class="plate__title">第 {{ selectedDayIndex + 1 }} 天路线图</h2>
                  <p class="plate__note meta">{{ plateNote }}</p>
                </div>

                <div v-if="tripPlan.days.length > 1" class="plate__pager">
                  <button
                    type="button"
                    class="pager-btn"
                    aria-label="上一天"
                    :disabled="selectedDayIndex === 0"
                    @click="selectDay(selectedDayIndex - 1, true)"
                  >
                    <AppIcon name="chevron-left" :size="15" />
                  </button>
                  <button
                    type="button"
                    class="pager-btn"
                    aria-label="下一天"
                    :disabled="selectedDayIndex >= tripPlan.days.length - 1"
                    @click="selectDay(selectedDayIndex + 1, true)"
                  >
                    <AppIcon name="chevron-right" :size="15" />
                  </button>
                </div>
              </header>

              <div class="plate__map">
                <div id="amap-container" class="plate__canvas" />
                <div v-if="mapLoading" class="plate__overlay">
                  <Skeleton :lines="3" />
                </div>
                <p v-if="mapError" class="plate__error">{{ mapError }}</p>
              </div>

              <div class="plate__foot">
                <div v-if="routeLoading" class="plate__loading meta">
                  正在向高德请求当天真实道路路径…
                </div>
                <dl v-else-if="routeSummary" class="plate__facts">
                  <div class="plate__fact">
                    <dt class="meta">当天实测里程</dt>
                    <dd class="num">{{ routeSummary }}</dd>
                  </div>
                  <div v-if="routeDegraded" class="plate__fact plate__fact--warn">
                    <dt>路径提示</dt>
                    <dd>部分路段未规划成功，地图虚线为示意连线</dd>
                  </div>
                </dl>
                <p v-else class="meta">点击左侧任意天数或地图标记查看测点详情</p>
              </div>
            </div>
          </aside>
        </div>
      </div>
    </div>

    <!-- 回到顶部 -->
    <Transition name="fade-up">
      <button
        v-if="showBackTop"
        type="button"
        class="back-top"
        aria-label="回到顶部"
        @click="scrollToTop"
      >
        <AppIcon name="arrow-up" :size="18" />
      </button>
    </Transition>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import AppIcon from '@/components/AppIcon.vue'
import type { IconName } from '@/components/AppIcon.vue'
import AppButton from '@/ui/AppButton.vue'
import Field from '@/ui/Field.vue'
import NumberField from '@/ui/NumberField.vue'
import Notice from '@/ui/Notice.vue'
import Skeleton from '@/ui/Skeleton.vue'
import TextArea from '@/ui/TextArea.vue'
import TextInput from '@/ui/TextInput.vue'
import { toast } from '@/ui/toast'
import { cacheTripPlan, fetchDayRoute, readCachedTripPlan } from '@/services/api'
import { describeAMapError, loadAMap } from '@/utils/amap'
import { exportPlanAsImage, exportPlanAsPdf } from '@/utils/exportPlan'
import type { Attraction, DayRouteInfo, TripPlan, WeatherInfo } from '@/types'

const router = useRouter()

const tripPlan = ref<TripPlan | null>(null)
const editMode = ref(false)
const originalPlan = ref<TripPlan | null>(null)
const selectedDayIndex = ref(0)

const mapLoading = ref(false)
const mapError = ref('')
const routeLoading = ref(false)
const routeDegraded = ref(false)
const routeSummary = ref('')
const showBackTop = ref(false)

/** 记录加载失败的景点图片 URL，避免展示破损占位图标 */
const brokenPhotos = reactive<Record<string, boolean>>({})

let map: any = null
let amapNs: any = null
let dayMarkers: any[] = []
let dayPolyline: any = null

const dayRouteCache = new Map<number, DayRouteInfo | null>()
let routeAbort: AbortController | null = null
let routeRequestSeq = 0

const dayRefs: HTMLElement[] = []
let observer: IntersectionObserver | null = null

const warnings = computed(() => tripPlan.value?.meta?.warnings ?? [])

const totalAttractions = computed(
  () =>
    tripPlan.value?.days.reduce((sum, day) => sum + day.attractions.length, 0) ?? 0,
)

const dailyBudgetAvg = computed(() => {
  const total = tripPlan.value?.budget?.total
  const days = tripPlan.value?.days.length ?? 0
  if (!total || days <= 0) return 0
  return Math.round(total / days)
})

const metaSource = computed(() => {
  const meta = tripPlan.value?.meta
  if (!meta || meta.attractions_available === undefined) return '高德开放平台实时数据'
  const parts = [
    `高德检索 ${meta.attractions_available} 景点`,
    `${meta.hotels_available ?? 0} 酒店`,
  ]
  if (meta.weather_days) parts.push(`${meta.weather_days} 天天气`)
  if (meta.elapsed_ms) parts.push(`${(meta.elapsed_ms / 1000).toFixed(1)}s`)
  return parts.join(' · ')
})

const plateNote = computed(() => {
  const day = tripPlan.value?.days[selectedDayIndex.value]
  if (!day) return ''
  return `${day.attractions.length} 处测点 · 按游览先后顺序连线`
})

const budgetSegments = computed(() => {
  const budget = tripPlan.value?.budget
  if (!budget) return []
  const items = [
    { key: 'hotels', label: '酒店住宿', amount: budget.total_hotels, color: '#1b4d3e' },
    { key: 'meals', label: '餐饮美食', amount: budget.total_meals, color: '#967244' },
    { key: 'attractions', label: '景点门票', amount: budget.total_attractions, color: '#3b7a67' },
    { key: 'transportation', label: '城市交通', amount: budget.total_transportation, color: '#8d877b' },
  ]
  const sum = items.reduce((acc, cur) => acc + Math.max(0, cur.amount), 0) || 1
  return items.map((item) => ({
    ...item,
    pct: Math.round((Math.max(0, item.amount) / sum) * 100),
  }))
})

const activeBudgetSegments = computed(() =>
  budgetSegments.value.filter((seg) => seg.amount > 0),
)

/* ----------------------------------------------------------------------------
   格式化与数据辅助
   ---------------------------------------------------------------------------- */

function pad2(value: number): string {
  return String(value).padStart(2, '0')
}

function formatDate(value: string): string {
  const parts = value.split('-')
  if (parts.length !== 3) return value
  return `${Number(parts[1])} 月 ${Number(parts[2])} 日`
}

function shortDate(value: string): string {
  const parts = value.split('-')
  if (parts.length !== 3) return value
  return `${Number(parts[1])}/${Number(parts[2])}`
}

function weatherForDate(date: string): WeatherInfo | null {
  return tripPlan.value?.weather_info.find((item) => item.date === date) ?? null
}

function photoOf(attraction: Attraction): string | null {
  const candidate = attraction.image_url || attraction.photos?.[0] || null
  if (!candidate || brokenPhotos[candidate]) return null
  return candidate
}

function markPhotoBroken(url: string): void {
  brokenPhotos[url] = true
}

function coordsOf(attraction: Attraction): string {
  const lng = attraction.location?.longitude
  const lat = attraction.location?.latitude
  if (!isValidLngLat(lng, lat)) return ''
  return `${lng.toFixed(4)}, ${lat.toFixed(4)}`
}

function mealLabel(type: string): string {
  const labels: Record<string, string> = {
    breakfast: '早餐',
    lunch: '午餐',
    dinner: '晚餐',
    snack: '小吃',
  }
  return labels[type] ?? type
}

function weatherIcon(text: string): IconName {
  if (!text) return 'thermometer'
  if (/雷/.test(text)) return 'thunder'
  if (/雪|冰|霜/.test(text)) return 'snow'
  if (/雨/.test(text)) return 'rain'
  if (/雾|霾|沙|尘/.test(text)) return 'fog'
  if (/阴|多云/.test(text)) return 'cloud'
  if (/晴/.test(text)) return 'sun'
  return 'thermometer'
}

function legText(dayIndex: number, attrIndex: number): string {
  const route = dayRouteCache.get(dayIndex)
  if (!route) return '等待加载路线里程'
  const segment = route.segments[attrIndex]
  if (!segment) return '该段路径未规划'
  const km = (segment.distance / 1000).toFixed(1)
  const minutes = Math.round(segment.duration / 60)
  return `步行 ${km} 公里 · 约 ${minutes} 分钟`
}

/* ----------------------------------------------------------------------------
   编辑模式
   ---------------------------------------------------------------------------- */

function toRawPlan(plan: TripPlan): TripPlan {
  return JSON.parse(JSON.stringify(plan)) as TripPlan
}

function toggleEditMode(): void {
  if (!tripPlan.value) return
  originalPlan.value = toRawPlan(tripPlan.value)
  editMode.value = true
  toast.info('已进入编辑模式，可调整地址、游览时长与景点顺序')
}

function saveChanges(): void {
  editMode.value = false
  if (tripPlan.value) cacheTripPlan(tripPlan.value)
  dayRouteCache.clear()
  void renderDayOnMap(selectedDayIndex.value)
  toast.success('修改已保存并更新路线')
}

function cancelEdit(): void {
  if (originalPlan.value) tripPlan.value = toRawPlan(originalPlan.value)
  editMode.value = false
  toast.info('已撤销未保存修改')
}

function deleteAttraction(dayIndex: number, attrIndex: number): void {
  const day = tripPlan.value?.days[dayIndex]
  if (!day) return
  if (day.attractions.length <= 1) {
    toast.warn('每天至少保留一个景点')
    return
  }
  day.attractions.splice(attrIndex, 1)
  refreshDayRoute(dayIndex)
  toast.success('已删除该测点')
}

function moveAttraction(
  dayIndex: number,
  attrIndex: number,
  direction: 'up' | 'down',
): void {
  const attractions = tripPlan.value?.days[dayIndex]?.attractions
  if (!attractions) return

  if (direction === 'up' && attrIndex > 0) {
    ;[attractions[attrIndex], attractions[attrIndex - 1]] = [
      attractions[attrIndex - 1],
      attractions[attrIndex],
    ]
  } else if (direction === 'down' && attrIndex < attractions.length - 1) {
    ;[attractions[attrIndex], attractions[attrIndex + 1]] = [
      attractions[attrIndex + 1],
      attractions[attrIndex],
    ]
  } else {
    return
  }

  refreshDayRoute(dayIndex)
}

function refreshDayRoute(dayIndex: number): void {
  dayRouteCache.delete(dayIndex)
  if (dayIndex === selectedDayIndex.value) void renderDayOnMap(dayIndex)
}

/* ----------------------------------------------------------------------------
   导出
   ---------------------------------------------------------------------------- */

async function exportAsImage(): Promise<void> {
  if (!tripPlan.value) return
  const id = toast.info('正在生成高清长图…', 0)
  try {
    await exportPlanAsImage(tripPlan.value.city)
    toast.dismiss(id)
    toast.success('高清行程图已下载')
  } catch (error) {
    toast.dismiss(id)
    toast.warn(error instanceof Error ? error.message : '导出图片失败')
  }
}

async function exportAsPdf(): Promise<void> {
  if (!tripPlan.value) return
  const id = toast.info('正在排版 PDF 档案…', 0)
  try {
    await exportPlanAsPdf(tripPlan.value.city)
    toast.dismiss(id)
    toast.success('PDF 行程档案已下载')
  } catch (error) {
    toast.dismiss(id)
    toast.warn(error instanceof Error ? error.message : '导出 PDF 失败')
  }
}

/* ----------------------------------------------------------------------------
   高德地图与当天路线
   ---------------------------------------------------------------------------- */

function isValidLngLat(lng: unknown, lat: unknown): lng is number {
  return (
    typeof lng === 'number' &&
    typeof lat === 'number' &&
    Number.isFinite(lng) &&
    Number.isFinite(lat) &&
    Math.abs(lng) <= 180 &&
    Math.abs(lat) <= 90
  )
}

function getDayAttractions(
  dayIndex: number,
): Array<Attraction & { attrIndex: number }> {
  const day = tripPlan.value?.days?.[dayIndex]
  if (!day) return []
  return day.attractions
    .map((attraction, attrIndex) => ({ ...attraction, attrIndex }))
    .filter((item) => isValidLngLat(item.location?.longitude, item.location?.latitude))
}

function resolveMapCenter(): [number, number] {
  const first = getDayAttractions(selectedDayIndex.value)[0]
  if (first) return [first.location.longitude, first.location.latitude]

  const global = tripPlan.value?.days
    .flatMap((day) => day.attractions)
    .find((item) => isValidLngLat(item.location?.longitude, item.location?.latitude))

  if (global) return [global.location.longitude, global.location.latitude]
  return [116.397128, 39.916527]
}

function destroyMap(): void {
  routeAbort?.abort()
  routeAbort = null
  dayMarkers = []
  dayPolyline = null
  if (map) {
    map.destroy()
    map = null
  }
}

async function initMap(): Promise<void> {
  mapLoading.value = true
  mapError.value = ''

  try {
    amapNs = await loadAMap()

    const container = document.getElementById('amap-container')
    if (!container || container.clientWidth === 0 || container.clientHeight === 0) {
      throw new Error('地图容器尺寸为 0，无法初始化地图')
    }

    map = new amapNs.Map('amap-container', {
      zoom: 12,
      center: resolveMapCenter(),
      viewMode: '3D',
      features: ['bg', 'road', 'building'],
    })

    if (amapNs.Scale) map.addControl(new amapNs.Scale())
    if (amapNs.ToolBar) map.addControl(new amapNs.ToolBar({ position: 'RB' }))

    await renderDayOnMap(selectedDayIndex.value)
  } catch (error) {
    mapError.value = describeAMapError(error)
  } finally {
    mapLoading.value = false
  }
}

function clearDayOverlays(): void {
  if (!map) {
    dayMarkers = []
    dayPolyline = null
    return
  }
  if (dayMarkers.length > 0) {
    map.remove(dayMarkers)
    dayMarkers = []
  }
  if (dayPolyline) {
    map.remove(dayPolyline)
    dayPolyline = null
  }
}

function renderDayMarkers(AMap: any, dayIndex: number): any[] {
  if (!map) return []

  const markers: any[] = []
  getDayAttractions(dayIndex).forEach((attraction, order) => {
    const markerHtml = `
      <div style="display:flex;flex-direction:column;align-items:center;transform:translate(-50%,-100%);pointer-events:auto;">
        <div style="background:#1b4d3e;color:#f6f4ef;min-width:28px;height:28px;line-height:24px;border-radius:999px;text-align:center;font-size:12px;font-weight:700;padding:0 7px;box-shadow:0 4px 12px rgba(19,28,24,0.3);border:2px solid #ffffff;font-family:'Plus Jakarta Sans','Noto Sans SC',sans-serif;font-variant-numeric:tabular-nums;">${pad2(
          order + 1,
        )}</div>
        <div style="width:0;height:0;border-left:5px solid transparent;border-right:5px solid transparent;border-top:6px solid #1b4d3e;margin-top:-1px;filter:drop-shadow(0 2px 2px rgba(19,28,24,0.2));"></div>
      </div>
    `
    const marker = new AMap.Marker({
      position: [attraction.location.longitude, attraction.location.latitude],
      title: attraction.name,
      content: markerHtml,
      offset: new AMap.Pixel(0, 0),
    })

    const infoWindow = new AMap.InfoWindow({
      content: `
        <div style="padding:12px 14px;max-width:250px;font-family:'Plus Jakarta Sans','Noto Sans SC','PingFang SC','Microsoft YaHei',sans-serif;">
          <p style="margin:0 0 4px;font-size:11px;font-weight:600;letter-spacing:0.08em;color:#967244;">DAY ${pad2(
            dayIndex + 1,
          )} · STOP ${pad2(order + 1)}</p>
          <p style="margin:0 0 6px;font-size:15px;color:#151b18;font-weight:600;">${attraction.name}</p>
          <p style="margin:2px 0;font-size:12px;color:#4e5752;line-height:1.5;">${attraction.address}</p>
          <p style="margin:6px 0 0;font-size:12px;color:#1b4d3e;font-weight:500;">建议游览 ${attraction.visit_duration} 分钟</p>
        </div>
      `,
      offset: new AMap.Pixel(0, -36),
    })

    marker.on('click', () => {
      infoWindow.open(map, marker.getPosition())
    })

    markers.push(marker)
  })

  if (markers.length > 0) {
    map.add(markers)
    fitView(markers)
  }

  return markers
}

function fitView(overlays: any[]): void {
  const container = document.getElementById('amap-container')
  if (!container || container.clientWidth === 0 || container.clientHeight === 0) return
  if (!map || overlays.length === 0) return
  map.setFitView(overlays)
}

function drawDayRoute(AMap: any, route: DayRouteInfo): void {
  if (!map || route.polyline.length < 2) return

  dayPolyline = new AMap.Polyline({
    path: route.polyline,
    strokeColor: route.degraded ? '#9b343e' : '#1b4d3e',
    strokeWeight: 4,
    strokeOpacity: 0.92,
    strokeStyle: route.degraded ? 'dashed' : 'solid',
    showDir: true,
    zIndex: 60,
  })

  map.add(dayPolyline)
  fitView([dayPolyline, ...dayMarkers])
}

async function renderDayOnMap(dayIndex: number): Promise<void> {
  if (!map || !amapNs) return

  clearDayOverlays()
  dayMarkers = renderDayMarkers(amapNs, dayIndex)

  const attractions = getDayAttractions(dayIndex)
  if (attractions.length < 2) {
    routeSummary.value = attractions.length === 1 ? '当天仅安排 1 处测点' : ''
    routeDegraded.value = false
    return
  }

  const cached = dayRouteCache.get(dayIndex)
  if (cached !== undefined) {
    if (cached) {
      drawDayRoute(amapNs, cached)
      routeSummary.value = cached.description
      routeDegraded.value = cached.degraded
    } else {
      routeSummary.value = '路线未能规划'
      routeDegraded.value = false
    }
    return
  }

  routeAbort?.abort()
  const controller = new AbortController()
  routeAbort = controller
  const seq = ++routeRequestSeq

  routeLoading.value = true
  routeSummary.value = ''

  try {
    const route = await fetchDayRoute(
      attractions.map((item) => ({
        longitude: item.location.longitude,
        latitude: item.location.latitude,
      })),
      'walking',
      controller.signal,
    )

    if (seq !== routeRequestSeq) return
    dayRouteCache.set(dayIndex, route)

    if (!route) {
      routeSummary.value = '路线未能规划'
      routeDegraded.value = false
      return
    }

    drawDayRoute(amapNs, route)
    routeSummary.value = route.description
    routeDegraded.value = route.degraded
  } catch (error) {
    const name = (error as Error)?.name
    if (name === 'CanceledError' || name === 'AbortError') return
    if (seq !== routeRequestSeq) return
    dayRouteCache.set(dayIndex, null)
    routeSummary.value = '路线规划失败'
    routeDegraded.value = false
  } finally {
    if (seq === routeRequestSeq) routeLoading.value = false
  }
}

/* ----------------------------------------------------------------------------
   当天选择与滚动联动
   ---------------------------------------------------------------------------- */

function selectDay(dayIndex: number, scroll = true): void {
  if (!tripPlan.value?.days?.[dayIndex]) return
  const changed = selectedDayIndex.value !== dayIndex
  selectedDayIndex.value = dayIndex
  if (changed) void renderDayOnMap(dayIndex)
  if (scroll) {
    const element = dayRefs[dayIndex]
    element?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
}

function scrollToSection(id: string): void {
  const el = document.getElementById(id)
  el?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

function observeDays(): void {
  observer?.disconnect()
  if (typeof IntersectionObserver === 'undefined') return

  observer = new IntersectionObserver(
    (entries) => {
      const visible = entries
        .filter((entry) => entry.isIntersecting)
        .sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)
      if (visible.length === 0) return

      const index = dayRefs.indexOf(visible[0].target as HTMLElement)
      if (index >= 0 && index !== selectedDayIndex.value) {
        selectedDayIndex.value = index
        void renderDayOnMap(index)
      }
    },
    { rootMargin: '-160px 0px -55% 0px', threshold: 0 },
  )

  dayRefs.forEach((element) => {
    if (element) observer?.observe(element)
  })
}

function setDayRef(element: HTMLElement | null, index: number): void {
  if (element) dayRefs[index] = element
}

function goBack(): void {
  router.push('/')
}

function scrollToTop(): void {
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

function handleScroll(): void {
  showBackTop.value = window.scrollY > 560
}

onMounted(async () => {
  tripPlan.value = readCachedTripPlan()
  window.addEventListener('scroll', handleScroll, { passive: true })

  if (!tripPlan.value) return

  await nextTick()
  observeDays()
  await initMap()
})

onBeforeUnmount(() => {
  observer?.disconnect()
  observer = null
  window.removeEventListener('scroll', handleScroll)
  destroyMap()
})

watch(editMode, (value) => {
  if (value) observer?.disconnect()
  else observeDays()
})
</script>

<style scoped>
.result {
  max-width: var(--page-max);
  margin: 0 auto;
  padding: var(--gap-5) var(--gap-5) 0;
}

/* ============================================================================
   空状态
   ============================================================================ */
.empty-card {
  max-width: 34rem;
  margin: 3rem auto;
  padding: 3rem 2.5rem;
  border-radius: var(--radius-lg);
  background-color: var(--sheet);
  border: 1px solid var(--rule);
  box-shadow: var(--shadow-md);
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 0.9rem;
}

.empty-card__icon {
  width: 58px;
  height: 58px;
  border-radius: 16px;
  background-color: var(--obsidian);
  color: var(--brass-light);
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 0.35rem;
}

.empty-card__title {
  margin: 0;
}

.empty-card__text {
  margin: 0 0 0.75rem;
}

/* ============================================================================
   目的地杂志抬头卡 + 四格指标
   ============================================================================ */
.masthead-card {
  overflow: hidden;
  border-radius: var(--radius-lg);
  background-color: var(--sheet);
  border: 1px solid var(--rule);
  box-shadow: var(--shadow-md);
  margin-bottom: var(--gap-5);
}

.masthead-card__hero {
  padding: 1.5rem 2.25rem 2rem;
  background:
    radial-gradient(circle at 92% 10%, rgba(214, 184, 136, 0.2), transparent 46%),
    radial-gradient(circle at 12% 100%, rgba(45, 122, 98, 0.25), transparent 52%),
    linear-gradient(135deg, var(--obsidian) 0%, #182922 100%);
  color: var(--ink-on-dark);
}

.masthead-card__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-3);
  flex-wrap: wrap;
  margin-bottom: 1.5rem;
}

.back-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  height: 36px;
  padding: 0 0.85rem;
  border-radius: var(--radius-pill);
  background-color: rgba(255, 255, 255, 0.08);
  border: 1px solid rgba(255, 255, 255, 0.14);
  color: var(--ink-on-dark);
  font-size: var(--text-meta);
  font-weight: 500;
  transition: background-color var(--dur-fast) var(--ease);
}

.back-btn:hover {
  background-color: rgba(255, 255, 255, 0.16);
}

.masthead-card__actions {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex-wrap: wrap;
}

.ghost-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  height: 36px;
  padding: 0 0.9rem;
  border-radius: 10px;
  background-color: rgba(255, 255, 255, 0.09);
  border: 1px solid rgba(255, 255, 255, 0.16);
  color: var(--ink-on-dark);
  font-size: var(--text-meta);
  font-weight: 500;
  transition:
    background-color var(--dur-fast) var(--ease),
    border-color var(--dur-fast) var(--ease);
}

.ghost-btn:hover {
  background-color: rgba(255, 255, 255, 0.18);
  border-color: rgba(255, 255, 255, 0.28);
}

.ghost-btn--accent {
  background-color: rgba(214, 184, 136, 0.18);
  border-color: rgba(214, 184, 136, 0.42);
  color: #f9efdf;
}

.ghost-btn--accent:hover {
  background-color: rgba(214, 184, 136, 0.28);
}

.ghost-btn--save {
  background-color: var(--signal);
  border-color: var(--signal);
  color: #ffffff;
}

.ghost-btn--save:hover {
  background-color: #246451;
}

.masthead-card__eyebrow {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.16em;
  color: var(--brass-light);
  margin-bottom: 0.45rem;
}

.masthead-card__title {
  margin: 0 0 0.6rem;
  color: #ffffff;
}

.masthead-card__dates {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  font-size: var(--text-body);
  color: var(--ink-on-dark-muted);
}

/* ---------- 四格核心指标 ---------- */
.summary {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  background-color: var(--sheet);
}

.summary__cell {
  padding: 1.2rem 1.5rem;
  border-right: 1px solid var(--rule);
  min-width: 0;
}

.summary__cell:last-child {
  border-right: none;
}

.summary__label {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--ink-faint);
  margin-bottom: 0.35rem;
}

.summary__value {
  font-family: var(--font-display);
  font-size: 1.5rem;
  font-weight: 600;
  line-height: 1.2;
  color: var(--ink);
  display: flex;
  align-items: baseline;
  gap: 0.35rem;
  flex-wrap: wrap;
}

.summary__unit {
  font-family: var(--font-body);
  font-size: var(--text-xs);
  font-weight: 500;
  color: var(--ink-faint);
}

.summary__sub {
  font-family: var(--font-body);
  font-size: var(--text-xs);
  font-weight: 500;
  color: var(--signal);
  background-color: var(--signal-tint);
  padding: 0.1rem 0.45rem;
  border-radius: var(--radius-pill);
}

.summary__value--text {
  font-family: var(--font-body);
  font-size: var(--text-meta);
  font-weight: 500;
  line-height: 1.5;
  color: var(--ink-mid);
}

/* ============================================================================
   吸顶按天快速导航
   ============================================================================ */
.day-nav {
  position: sticky;
  top: var(--header-h);
  z-index: 45;
  margin: 0 calc(var(--gap-5) * -1) var(--gap-5);
  padding: 0.7rem var(--gap-5);
  background-color: rgba(246, 244, 239, 0.88);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  border-bottom: 1px solid var(--rule);
}

.day-nav__scroll {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  overflow-x: auto;
  scrollbar-width: none;
}

.day-nav__scroll::-webkit-scrollbar {
  display: none;
}

.day-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  height: 36px;
  padding: 0 0.85rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--rule-mid);
  background-color: var(--sheet);
  color: var(--ink-mid);
  font-size: var(--text-meta);
  font-weight: 500;
  white-space: nowrap;
  flex-shrink: 0;
  box-shadow: var(--shadow-xs);
  transition:
    background-color var(--dur-fast) var(--ease),
    border-color var(--dur-fast) var(--ease),
    color var(--dur-fast) var(--ease);
}

.day-pill:hover {
  border-color: var(--signal);
  color: var(--signal);
}

.day-pill.is-active {
  background-color: var(--signal);
  border-color: var(--signal);
  color: #ffffff;
}

.day-pill__num {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.04em;
  color: var(--brass);
}

.day-pill.is-active .day-pill__num {
  color: var(--brass-light);
}

.day-pill__date {
  font-size: var(--text-xs);
  opacity: 0.72;
}

.day-pill--sec {
  background-color: transparent;
  box-shadow: none;
}

.day-nav__sep {
  width: 1px;
  height: 18px;
  background-color: var(--rule-mid);
  margin: 0 0.2rem;
  flex-shrink: 0;
}

/* ============================================================================
   主体双栏布局
   ============================================================================ */
.sheet-body {
  display: flex;
  flex-direction: column;
  gap: var(--gap-5);
}

.warnings {
  margin-bottom: 0;
}

.layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 432px;
  gap: var(--gap-6);
  align-items: start;
}

.days {
  display: flex;
  flex-direction: column;
  gap: var(--gap-6);
  min-width: 0;
}

/* ============================================================================
   单日行程章节
   ============================================================================ */
.day {
  padding-bottom: var(--gap-6);
  border-bottom: 1px solid var(--rule);
  scroll-margin-top: calc(var(--header-h) + 74px);
}

.day__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-3);
  flex-wrap: wrap;
  margin-bottom: var(--gap-3);
}

.day__head-main {
  display: flex;
  align-items: baseline;
  gap: 0.7rem;
  flex-wrap: wrap;
}

.day__tag {
  display: inline-flex;
  align-items: center;
  padding: 0.2rem 0.55rem;
  border-radius: 6px;
  background-color: var(--brass-tint);
  color: var(--brass);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.1em;
}

.day.is-current .day__tag {
  background-color: var(--signal);
  color: #ffffff;
}

.day__title {
  margin: 0;
}

.day__head-meta {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex-wrap: wrap;
}

.day__chip {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.25rem 0.65rem;
  border-radius: var(--radius-pill);
  background-color: var(--sheet);
  border: 1px solid var(--rule);
  font-size: var(--text-xs);
  color: var(--ink-mid);
}

.day__chip--weather {
  background-color: var(--brass-tint);
  border-color: rgba(150, 114, 68, 0.22);
  color: #6d502b;
}

.day__focus {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  padding: 0.25rem 0.7rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--signal-border);
  background-color: var(--signal-tint);
  color: var(--signal-dark);
  font-size: var(--text-xs);
  font-weight: 600;
  transition: background-color var(--dur-fast) var(--ease);
}

.day__focus:hover {
  background-color: var(--signal);
  color: #ffffff;
}

.day__active-indicator {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--signal);
}

.day__active-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background-color: var(--signal);
}

.day__desc {
  margin: 0 0 var(--gap-5);
}

/* ============================================================================
   导线与精装景点卡片
   ============================================================================ */
.traverse {
  display: flex;
  flex-direction: column;
}

.station {
  display: grid;
  grid-template-columns: 38px minmax(0, 1fr);
  gap: 0.9rem;
}

.station__rail {
  display: flex;
  flex-direction: column;
  align-items: center;
}

.station__marker {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background-color: var(--signal);
  color: #ffffff;
  font-size: 12px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 0 0 4px var(--paper), 0 4px 10px rgba(27, 77, 62, 0.22);
  flex-shrink: 0;
  margin-top: 0.35rem;
}

.station__line {
  width: 2px;
  flex: 1 1 auto;
  min-height: 18px;
  margin-top: 6px;
  background: linear-gradient(180deg, rgba(27, 77, 62, 0.45), rgba(27, 77, 62, 0.18));
}

.station__card {
  background-color: var(--sheet);
  border: 1px solid var(--rule);
  border-radius: var(--radius-surface);
  padding: 1.25rem 1.4rem;
  box-shadow: var(--shadow-sm);
  transition:
    box-shadow var(--dur-base) var(--ease),
    border-color var(--dur-base) var(--ease);
}

.station__card:hover {
  border-color: var(--rule-mid);
  box-shadow: var(--shadow-md);
}

.station__card-inner {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 1.25rem;
}

.station__content {
  flex: 1 1 auto;
  min-width: 0;
}

.station__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-3);
  flex-wrap: wrap;
}

.station__name {
  margin: 0;
  font-family: var(--font-display);
  font-size: 1.25rem;
  font-weight: 600;
  line-height: 1.3;
  color: var(--ink);
}

.station__price {
  padding: 0.2rem 0.65rem;
  border-radius: var(--radius-pill);
  background-color: var(--brass-tint);
  color: #70522a;
  font-size: var(--text-xs);
  font-weight: 600;
  flex-shrink: 0;
}

.station__price--free {
  background-color: var(--signal-tint);
  color: var(--signal-dark);
}

.station__addr {
  display: flex;
  align-items: flex-start;
  gap: 0.35rem;
  margin: 0.4rem 0 0;
}

.station__addr :deep(.icon) {
  margin-top: 3px;
  color: var(--ink-faint);
}

.station__facts {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
  margin-top: 0.75rem;
}

.fact-chip {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  padding: 0.22rem 0.6rem;
  border-radius: 7px;
  background-color: var(--paper);
  color: var(--ink-mid);
  font-size: var(--text-xs);
  font-weight: 500;
}

.fact-chip--brass {
  background-color: var(--brass-tint);
  color: #70522a;
}

.fact-chip--subtle {
  color: var(--ink-faint);
}

.station__desc {
  margin: 0.85rem 0 0;
  font-size: var(--text-meta);
  line-height: var(--leading-relaxed);
  color: var(--ink-mid);
}

.station__photo {
  flex: 0 0 132px;
  width: 132px;
  height: 102px;
  border-radius: 12px;
  overflow: hidden;
  border: 1px solid var(--rule);
  background-color: var(--sheet-subtle);
}

.station__photo img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

/* 编辑态 */
.station__edit {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--gap-3);
  margin-top: 1.1rem;
  padding: 1rem;
  border-radius: 12px;
  background-color: var(--paper);
  border: 1px solid var(--rule-mid);
}

.station__tools {
  grid-column: 1 / -1;
  display: flex;
  flex-wrap: wrap;
  gap: var(--gap-2);
  padding-top: var(--gap-2);
  border-top: 1px solid var(--rule);
}

.station__delete {
  margin-left: auto;
  color: var(--rust);
}

/* 相邻路段实测距离胶囊 */
.leg {
  display: grid;
  grid-template-columns: 38px minmax(0, 1fr);
  gap: 0.9rem;
  align-items: center;
  min-height: 44px;
}

.leg__rail {
  display: flex;
  justify-content: center;
  height: 100%;
}

.leg__line {
  width: 2px;
  height: 100%;
  background: repeating-linear-gradient(
    180deg,
    rgba(27, 77, 62, 0.35) 0 4px,
    transparent 4px 8px
  );
}

.leg__pill {
  justify-self: start;
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.28rem 0.75rem;
  border-radius: var(--radius-pill);
  background-color: var(--sheet-subtle);
  color: var(--ink-mid);
  font-size: var(--text-xs);
  font-weight: 500;
}

/* ============================================================================
   住宿 / 三餐 / 贴士
   ============================================================================ */
.lodging,
.meals,
.tips {
  margin-top: var(--gap-5);
}

.subhead {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  font-size: var(--text-xs);
  font-weight: 700;
  letter-spacing: 0.06em;
  color: var(--ink-faint);
  margin-bottom: 0.7rem;
}

.lodging__card {
  padding: 1.15rem 1.35rem;
  border-radius: 14px;
  background-color: var(--sheet);
  border: 1px solid var(--rule);
  border-left: 3px solid var(--brass);
  box-shadow: var(--shadow-xs);
}

.lodging__top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--gap-3);
  flex-wrap: wrap;
}

.lodging__name {
  margin: 0;
  font-family: var(--font-display);
  font-size: 1.15rem;
  font-weight: 600;
  color: var(--ink);
}

.lodging__cost {
  font-size: var(--text-meta);
  font-weight: 600;
  color: var(--signal);
}

.lodging__addr {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  margin: 0.3rem 0 0;
}

.lodging__facts {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
  margin-top: 0.7rem;
}

.meals__grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.75rem;
}

.meal-card {
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
  padding: 1rem 1.1rem;
  border-radius: 14px;
  background-color: var(--sheet);
  border: 1px solid var(--rule);
  box-shadow: var(--shadow-xs);
}

.meal-card__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-2);
}

.meal-card__type {
  font-size: var(--text-xs);
  font-weight: 700;
  color: var(--brass);
}

.meal-card__cost {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--ink-mid);
}

.meal-card__name {
  font-size: var(--text-meta);
  font-weight: 600;
  color: var(--ink);
}

.meal-card__desc {
  margin: 0;
  font-size: var(--text-xs);
  line-height: 1.55;
}

.tips__list {
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
  padding: 1rem 1.25rem;
  border-radius: 14px;
  background-color: var(--sheet-subtle);
  font-size: var(--text-meta);
  line-height: var(--leading-relaxed);
  color: var(--ink-mid);
}

.tips__list li {
  position: relative;
  padding-left: 1rem;
}

.tips__list li::before {
  content: '';
  position: absolute;
  left: 0;
  top: 0.72em;
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background-color: var(--brass);
}

/* ============================================================================
   预算 / 整体建议 / 天气 精装卡片
   ============================================================================ */
.editorial-card {
  padding: 1.75rem 1.875rem;
  border-radius: var(--radius-surface);
  background-color: var(--sheet);
  border: 1px solid var(--rule);
  box-shadow: var(--shadow-sm);
  scroll-margin-top: calc(var(--header-h) + 74px);
}

.editorial-card__head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--gap-4);
  flex-wrap: wrap;
  margin-bottom: 1.25rem;
}

.editorial-card__title {
  margin: 0.25rem 0 0;
}

.budget__total-box {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
}

.budget__total-val {
  font-family: var(--font-display);
  font-size: 1.875rem;
  font-weight: 600;
  line-height: 1.1;
  color: var(--signal);
}

.budget__bar {
  display: flex;
  height: 10px;
  border-radius: var(--radius-pill);
  overflow: hidden;
  gap: 2px;
  background-color: var(--sheet-subtle);
  margin-bottom: 1.25rem;
}

.budget__seg {
  height: 100%;
  min-width: 4px;
  transition: width var(--dur-slow) var(--ease);
}

.budget__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.75rem 1.5rem;
  margin: 0 0 1rem;
}

.budget__item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-2);
  padding: 0.7rem 0.9rem;
  border-radius: 10px;
  background-color: var(--paper);
}

.budget__label {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  font-size: var(--text-meta);
  color: var(--ink-mid);
}

.budget__dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}

.budget__amount {
  display: inline-flex;
  align-items: baseline;
  gap: 0.45rem;
  font-size: var(--text-meta);
}

.budget__amount strong {
  color: var(--ink);
  font-weight: 600;
}

.budget__note {
  margin: 0;
}

.advice__quote {
  margin: 1rem 0 0;
  padding: 1rem 1.25rem;
  border-left: 3px solid var(--brass);
  border-radius: 0 12px 12px 0;
  background-color: var(--paper);
  color: var(--ink-mid);
  line-height: var(--leading-relaxed);
}

.weather__wrap {
  margin-top: 1.1rem;
  overflow-x: auto;
}

.weather__table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-meta);
}

.weather__table th,
.weather__table td {
  padding: 0.8rem 0.75rem 0.8rem 0;
  text-align: left;
  border-bottom: 1px solid var(--rule);
  vertical-align: middle;
}

.weather__table th {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--ink-faint);
  border-bottom-color: var(--rule-mid);
}

.weather__table tbody tr:last-child td {
  border-bottom: none;
}

.weather__date {
  font-weight: 600;
  color: var(--ink);
  white-space: nowrap;
}

.weather__cell {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  white-space: nowrap;
}

.weather__ico {
  color: var(--brass);
}

.weather__temp {
  font-weight: 600;
  color: var(--ink-mid);
}

.weather__temp--high {
  color: var(--signal);
}

/* ============================================================================
   右侧吸顶地图图版
   ============================================================================ */
.plate {
  position: sticky;
  top: calc(var(--header-h) + 76px);
}

.plate__card {
  overflow: hidden;
  border-radius: 18px;
  background-color: var(--sheet);
  border: 1px solid var(--rule);
  box-shadow: var(--shadow-md);
}

.plate__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-3);
  padding: 1.1rem 1.25rem;
  border-bottom: 1px solid var(--rule);
}

.plate__eyebrow {
  display: block;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.14em;
  color: var(--brass);
  margin-bottom: 0.15rem;
}

.plate__title {
  margin: 0;
  font-family: var(--font-display);
  font-size: 1.2rem;
  font-weight: 600;
  color: var(--ink);
}

.plate__note {
  margin: 0.15rem 0 0;
}

.plate__pager {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  flex-shrink: 0;
}

.pager-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  border-radius: 9px;
  border: 1px solid var(--rule-mid);
  background-color: var(--paper);
  color: var(--ink);
  transition:
    background-color var(--dur-fast) var(--ease),
    border-color var(--dur-fast) var(--ease);
}

.pager-btn:hover:not(:disabled) {
  background-color: var(--signal-tint);
  border-color: var(--signal);
  color: var(--signal);
}

.pager-btn:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}

.plate__map {
  position: relative;
  height: clamp(320px, calc(100vh - 300px), 430px);
  background-color: var(--sheet-subtle);
}

.plate__canvas {
  width: 100%;
  height: 100%;
}

.plate__overlay {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--gap-5);
  background-color: var(--sheet);
}

.plate__error {
  position: absolute;
  left: 12px;
  right: 12px;
  bottom: 12px;
  margin: 0;
  padding: 0.7rem 0.9rem;
  border-radius: 10px;
  background-color: var(--rust-tint);
  border: 1px solid var(--rust-border);
  color: var(--rust);
  font-size: var(--text-xs);
  line-height: 1.5;
}

.plate__foot {
  padding: 0.95rem 1.25rem;
  background-color: var(--paper);
  border-top: 1px solid var(--rule);
}

.plate__facts {
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
  margin: 0;
}

.plate__fact {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--gap-3);
  font-size: var(--text-meta);
}

.plate__fact dd {
  font-weight: 600;
  color: var(--ink);
}

.plate__fact--warn {
  color: var(--rust);
  font-size: var(--text-xs);
}

.plate__fact--warn dd {
  color: var(--rust);
  font-weight: 500;
}

/* ============================================================================
   回到顶部
   ============================================================================ */
.back-top {
  position: fixed;
  right: var(--gap-5);
  bottom: var(--gap-5);
  z-index: 80;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 46px;
  height: 46px;
  border-radius: 50%;
  background-color: var(--obsidian);
  color: var(--brass-light);
  box-shadow: var(--shadow-lg);
  transition:
    transform var(--dur-base) var(--ease),
    background-color var(--dur-base) var(--ease);
}

.back-top:hover {
  background-color: var(--signal);
  color: #ffffff;
  transform: translateY(-2px);
}

.fade-up-enter-active,
.fade-up-leave-active {
  transition: opacity var(--dur-base) var(--ease), transform var(--dur-base) var(--ease);
}

.fade-up-enter-from,
.fade-up-leave-to {
  opacity: 0;
  transform: translateY(10px);
}

/* ============================================================================
   响应式
   ============================================================================ */
@media (max-width: 1080px) {
  .layout {
    grid-template-columns: 1fr;
  }

  .plate {
    position: static;
    order: -1;
  }

  .plate__map {
    height: 360px;
  }

  .summary {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .summary__cell:nth-child(2n) {
    border-right: none;
  }

  .summary__cell:nth-child(-n + 2) {
    border-bottom: 1px solid var(--rule);
  }
}

@media (max-width: 768px) {
  .result {
    padding: var(--gap-4) var(--gap-4) 0;
  }

  .masthead-card__hero {
    padding: 1.25rem 1.35rem 1.5rem;
  }

  .day-nav {
    top: 58px;
    margin: 0 calc(var(--gap-4) * -1) var(--gap-4);
    padding: 0.6rem var(--gap-4);
  }

  .day-nav__scroll {
    gap: 0.4rem;
    padding-right: var(--gap-4);
    -webkit-mask-image: linear-gradient(90deg, #000 0%, #000 90%, transparent 100%);
    mask-image: linear-gradient(90deg, #000 0%, #000 90%, transparent 100%);
  }

  .day-pill {
    height: 34px;
    padding: 0 0.7rem;
    font-size: var(--text-xs);
  }

  .station,
  .leg {
    grid-template-columns: 30px minmax(0, 1fr);
    gap: 0.65rem;
  }

  .station__marker {
    width: 28px;
    height: 28px;
    font-size: 11px;
  }

  .station__card {
    padding: 1.05rem 1.1rem;
  }

  .station__card-inner {
    flex-direction: column;
  }

  .station__photo {
    width: 100%;
    height: 160px;
    flex: none;
  }

  .station__edit {
    grid-template-columns: 1fr;
  }

  .meals__grid,
  .budget__grid {
    grid-template-columns: 1fr;
  }

  .editorial-card {
    padding: 1.35rem 1.25rem;
  }

  .weather__table {
    min-width: 440px;
  }

  .back-top {
    right: var(--gap-4);
    bottom: calc(var(--gap-4) + env(safe-area-inset-bottom));
  }
}

@media (max-width: 340px) {
  .summary {
    grid-template-columns: 1fr;
  }

  .summary__cell {
    border-right: none;
    border-bottom: 1px solid var(--rule);
  }

  .summary__cell:last-child {
    border-bottom: none;
  }
}
</style>
