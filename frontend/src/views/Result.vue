<template>
  <div class="result">
    <div v-if="!tripPlan" class="empty-card">
      <div class="empty-card__icon" aria-hidden="true"><AppIcon name="compass" :size="28" /></div>
      <p class="eyebrow">NO ITINERARY FOUND</p>
      <h1 class="h1">还没有生成的行程档案</h1>
      <p class="prose empty-card__text">这里会呈现您最近一次规划的专属行程、实时道路路线与逐日预算。先回到首页填一份行程单吧。</p>
      <button type="button" class="btn btn--solid btn--lg" @click="goBack"><AppIcon name="sparkles" :size="16" /><span>开始定制行程</span></button>
    </div>

    <div v-else class="dossier-export" data-export-root>
      <section class="masthead-card">
        <div class="masthead-card__hero">
          <div class="masthead-card__top">
            <button type="button" class="back-btn" @click="goBack"><AppIcon name="back" :size="15" /><span>重新规划</span></button>
            <div class="masthead-card__actions">
              <template v-if="!editMode">
                <button type="button" class="ghost-btn" @click="toggleEditMode"><AppIcon name="edit" :size="14" /><span>编辑行程</span></button>
                <button type="button" class="ghost-btn" @click="exportPlan('image')"><AppIcon name="download" :size="14" /><span>导出图片</span></button>
                <button type="button" class="ghost-btn ghost-btn--accent" @click="exportPlan('pdf')"><AppIcon name="download" :size="14" /><span>导出 PDF</span></button>
              </template>
              <template v-else>
                <button type="button" class="ghost-btn" @click="cancelEdit">取消修改</button>
                <button type="button" class="ghost-btn ghost-btn--save" @click="saveChanges"><AppIcon name="check" :size="14" /><span>保存修改</span></button>
              </template>
            </div>
          </div>

          <p class="masthead-card__eyebrow">BESPOKE ITINERARY DOSSIER</p>
          <h1 class="display masthead-card__title">{{ tripPlan.city }}</h1>
          <p class="masthead-card__dates num">
            <AppIcon name="calendar" :size="15" />
            <span>{{ formatDate(tripPlan.start_date) }} — {{ formatDate(tripPlan.end_date) }} · 共 {{ tripPlan.days.length }} 天</span>
          </p>
        </div>

        <dl class="summary">
          <div class="summary__cell"><dt class="summary__label">精选测点</dt><dd class="summary__value num">{{ totalAttractions }}<span class="summary__unit">处</span></dd></div>
          <div class="summary__cell"><dt class="summary__label">行程跨度</dt><dd class="summary__value num">{{ tripPlan.days.length }}<span class="summary__unit">天</span></dd></div>
          <div class="summary__cell">
            <dt class="summary__label">预估总预算</dt>
            <dd class="summary__value num">
              {{ tripPlan.budget ? `¥${tripPlan.budget.total}` : '—' }}
              <span v-if="dailyBudgetAvg" class="summary__sub">日均 ¥{{ dailyBudgetAvg }}</span>
            </dd>
          </div>
          <div class="summary__cell"><dt class="summary__label">数据来源</dt><dd class="summary__value summary__value--text">{{ metaSource }}</dd></div>
        </dl>
      </section>

      <nav class="day-nav" aria-label="行程天数导航">
        <div class="day-nav__scroll">
          <button v-for="(day, di) in tripPlan.days" :key="day.date" type="button" class="day-pill" :class="{ 'is-active': di === selectedDayIndex }" @click="selectDay(di, true)">
            <span class="day-pill__num num">D{{ day.day_index + 1 }}</span><span>第 {{ day.day_index + 1 }} 天</span><span class="day-pill__date num">{{ shortDate(day.date) }}</span>
          </button>
          <span v-if="tripPlan.budget || tripPlan.weather_info.length" class="day-nav__sep" />
          <button v-if="tripPlan.budget" type="button" class="day-pill day-pill--sec" @click="scrollToSection('budget')"><AppIcon name="wallet" :size="14" /><span>预算明细</span></button>
          <button v-if="tripPlan.weather_info.length" type="button" class="day-pill day-pill--sec" @click="scrollToSection('weather')"><AppIcon name="sun" :size="14" /><span>行程天气</span></button>
        </div>
      </nav>

      <div class="sheet-body">
        <div v-if="warnings.length" class="notice notice--note">
          <p class="notice__title">行程生成说明</p>
          <ul><li v-for="(w, i) in warnings" :key="i">{{ w }}</li></ul>
        </div>

        <div class="layout">
          <div class="days">
            <section v-for="(day, di) in tripPlan.days" :id="`day-${di}`" :key="day.date" :ref="(el) => setDayRef(el as HTMLElement | null, di)" class="day" :class="{ 'is-current': di === selectedDayIndex }">
              <header class="day__head">
                <div class="day__head-main">
                  <span class="day__tag num">DAY {{ pad2(day.day_index + 1) }}</span>
                  <h2 class="h2">第 {{ day.day_index + 1 }} 天</h2>
                  <span class="meta num">{{ formatDate(day.date) }}</span>
                </div>
                <div class="day__head-meta">
                  <span v-if="weatherForDate(day.date)" class="day__chip day__chip--w">
                    <AppIcon :name="weatherIcon(weatherForDate(day.date)!.day_weather)" :size="14" />
                    <span class="num">{{ weatherForDate(day.date)!.day_weather }} {{ weatherForDate(day.date)!.night_temp }}°–{{ weatherForDate(day.date)!.day_temp }}°</span>
                  </span>
                  <span v-if="day.transportation" class="day__chip">{{ day.transportation }}</span>
                  <button v-if="di !== selectedDayIndex" type="button" class="day__focus" @click="selectDay(di, false)"><AppIcon name="map" :size="13" /><span>在地图查看</span></button>
                  <span v-else class="day__active"><span class="day__active-dot" aria-hidden="true" /><span>地图同步中</span></span>
                </div>
              </header>

              <p v-if="day.description" class="day__desc prose">{{ day.description }}</p>

              <ol class="traverse">
                <template v-for="(attr, ai) in day.attractions" :key="`${day.date}-${ai}-${attr.name}`">
                  <li class="station">
                    <div class="station__rail" aria-hidden="true">
                      <span class="station__marker num">{{ pad2(ai + 1) }}</span>
                      <span v-if="ai < day.attractions.length - 1" class="station__line" />
                    </div>

                    <article class="station__card">
                      <div class="station__inner">
                        <div class="station__content">
                          <div class="station__head">
                            <h3 class="station__name">{{ attr.name }}</h3>
                            <span v-if="attr.ticket_price > 0" class="station__price num">¥{{ attr.ticket_price }}</span>
                            <span v-else class="station__price station__price--free">免费开放</span>
                          </div>
                          <p class="station__addr meta"><AppIcon name="pin" :size="13" /><span>{{ attr.address }}</span></p>
                          <div class="station__facts">
                            <span class="fact-chip num"><AppIcon name="clock" :size="13" /><span>游览 {{ attr.visit_duration }} 分钟</span></span>
                            <span v-if="attr.rating" class="fact-chip fact-chip--brass num"><AppIcon name="star" :size="13" /><span>评分 {{ attr.rating }}</span></span>
                            <span v-if="coordsOf(attr)" class="fact-chip fact-chip--sub num"><AppIcon name="compass" :size="13" /><span>{{ coordsOf(attr) }}</span></span>
                          </div>
                          <p v-if="attr.description" class="station__desc">{{ attr.description }}</p>
                        </div>
                        <figure v-if="photoOf(attr)" class="station__photo">
                          <img :src="photoOf(attr)!" :alt="attr.name" loading="lazy" decoding="async" @error="brokenPhotos[photoOf(attr)!] = true" />
                        </figure>
                      </div>

                      <div v-if="editMode" class="station__edit">
                        <div class="field">
                          <label class="field__label" :for="`addr-${di}-${ai}`">地址</label>
                          <input :id="`addr-${di}-${ai}`" v-model="attr.address" class="input" type="text" />
                        </div>
                        <div class="field">
                          <label class="field__label" :for="`dur-${di}-${ai}`">游览时长</label>
                          <div class="input-row">
                            <input :id="`dur-${di}-${ai}`" v-model.number="attr.visit_duration" class="input num" type="number" inputmode="numeric" min="10" max="480" />
                            <span class="meta">分钟</span>
                          </div>
                        </div>
                        <div class="field field--wide">
                          <label class="field__label" :for="`desc-${di}-${ai}`">景点说明</label>
                          <textarea :id="`desc-${di}-${ai}`" v-model="attr.description" class="textarea" rows="2" />
                        </div>
                        <div class="station__tools">
                          <button type="button" class="btn btn--line" :disabled="ai === 0" @click="moveAttraction(di, ai, -1)"><AppIcon name="up" :size="14" /><span>上移</span></button>
                          <button type="button" class="btn btn--line" :disabled="ai === day.attractions.length - 1" @click="moveAttraction(di, ai, 1)"><AppIcon name="down" :size="14" /><span>下移</span></button>
                          <button type="button" class="btn btn--quiet station__del" :disabled="day.attractions.length <= 1" @click="deleteAttraction(di, ai)"><AppIcon name="trash" :size="14" /><span>删除测点</span></button>
                        </div>
                      </div>
                    </article>
                  </li>

                  <li v-if="ai < day.attractions.length - 1" class="leg" aria-hidden="true">
                    <span class="leg__rail"><span class="leg__line" /></span>
                    <div class="leg__pill num"><AppIcon name="walk" :size="13" /><span>{{ legText(di, ai) }}</span></div>
                  </li>
                </template>
              </ol>

              <div v-if="day.hotel" class="subblock">
                <div class="subhead"><AppIcon name="bed" :size="15" /><span>当晚下榻</span></div>
                <div class="lodging__card">
                  <div class="lodging__top">
                    <h3 class="lodging__name">{{ day.hotel.name }}</h3>
                    <span v-if="day.hotel.estimated_cost" class="lodging__cost num">约 ¥{{ day.hotel.estimated_cost }} / 晚</span>
                  </div>
                  <p class="lodging__addr meta"><AppIcon name="pin" :size="13" /><span>{{ day.hotel.address }}</span></p>
                  <div class="station__facts">
                    <span v-if="day.hotel.price_range" class="fact-chip">{{ day.hotel.price_range }}</span>
                    <span v-if="day.hotel.rating" class="fact-chip fact-chip--brass num"><AppIcon name="star" :size="12" /><span>评分 {{ day.hotel.rating }}</span></span>
                    <span v-if="day.hotel.type" class="fact-chip fact-chip--sub">{{ day.hotel.type }}</span>
                  </div>
                </div>
              </div>

              <div v-if="day.meals.length" class="subblock">
                <div class="subhead"><AppIcon name="food" :size="15" /><span>风味三餐</span></div>
                <div class="meals__grid">
                  <article v-for="meal in day.meals" :key="meal.type" class="meal-card">
                    <div class="meal-card__top">
                      <span class="meal-card__type">{{ mealLabel(meal.type) }}</span>
                      <span v-if="meal.estimated_cost" class="meal-card__cost num">¥{{ meal.estimated_cost }}</span>
                    </div>
                    <p class="meal-card__name">{{ meal.name }}</p>
                    <p v-if="meal.description" class="meal-card__desc meta">{{ meal.description }}</p>
                  </article>
                </div>
              </div>

              <div v-if="day.tips?.length" class="subblock">
                <div class="subhead"><AppIcon name="info" :size="15" /><span>当天贴士</span></div>
                <ul class="tips__list"><li v-for="(tip, ti) in day.tips" :key="ti">{{ tip }}</li></ul>
              </div>
            </section>

            <section v-if="tripPlan.budget" id="budget" class="editorial-card">
              <div class="editorial-card__head">
                <div><p class="eyebrow">BUDGET BREAKDOWN</p><h2 class="h2 editorial-card__title">预算明细</h2></div>
                <div class="budget__total"><span class="meta">预估合计</span><strong class="budget__val num">¥{{ tripPlan.budget.total }}</strong></div>
              </div>
              <div v-if="activeBudgetSegments.length" class="budget__bar" aria-hidden="true">
                <span v-for="s in activeBudgetSegments" :key="s.key" class="budget__seg" :style="{ width: `${s.pct}%`, backgroundColor: s.color }" :title="`${s.label} ¥${s.amount}`" />
              </div>
              <dl class="budget__grid">
                <div v-for="s in budgetSegments" :key="s.key" class="budget__item">
                  <dt class="budget__label"><span class="budget__dot" :style="{ backgroundColor: s.color }" /><span>{{ s.label }}</span></dt>
                  <dd class="budget__amount num"><strong>¥{{ s.amount }}</strong><span class="meta">{{ s.pct }}%</span></dd>
                </div>
              </dl>
              <p class="meta">计价单位：{{ tripPlan.budget.currency || 'CNY' }}。门票、餐饮与住宿均为参考区间估值，实际以现场消费为准。</p>
            </section>

            <section v-if="tripPlan.overall_suggestions" class="editorial-card">
              <p class="eyebrow">CONCIERGE NOTE</p>
              <h2 class="h2 editorial-card__title">整体出行建议</h2>
              <blockquote class="advice__quote">{{ tripPlan.overall_suggestions }}</blockquote>
            </section>

            <section v-if="tripPlan.weather_info.length" id="weather" class="editorial-card">
              <p class="eyebrow">WEATHER FORECAST</p>
              <h2 class="h2 editorial-card__title">行程天气预报</h2>
              <div class="weather__wrap">
                <table class="weather__table">
                  <thead><tr><th>日期</th><th>白天</th><th>夜间</th><th>风向风力</th></tr></thead>
                  <tbody>
                    <tr v-for="item in tripPlan.weather_info" :key="item.date">
                      <td class="weather__date num">{{ formatDate(item.date) }}</td>
                      <td><span class="weather__cell"><AppIcon :name="weatherIcon(item.day_weather)" :size="16" class="weather__ico" /><span>{{ item.day_weather }}</span><span class="weather__temp weather__temp--hi num">{{ item.day_temp }}°</span></span></td>
                      <td><span class="weather__cell"><AppIcon :name="weatherIcon(item.night_weather)" :size="16" class="weather__ico" /><span>{{ item.night_weather }}</span><span class="weather__temp num">{{ item.night_temp }}°</span></span></td>
                      <td class="meta">{{ item.wind_direction }} {{ item.wind_power }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>
          </div>

          <aside class="plate" aria-label="当天路线图">
            <div class="plate__card">
              <header class="plate__head">
                <div>
                  <span class="plate__eyebrow num">DAY {{ pad2(selectedDayIndex + 1) }} ROUTE</span>
                  <h2 class="plate__title">第 {{ selectedDayIndex + 1 }} 天路线图</h2>
                  <p class="meta">{{ plateNote }}</p>
                </div>
                <div v-if="tripPlan.days.length > 1" class="plate__pager">
                  <button type="button" class="pager-btn" aria-label="上一天" :disabled="selectedDayIndex === 0" @click="selectDay(selectedDayIndex - 1, true)"><AppIcon name="chevron-left" :size="15" /></button>
                  <button type="button" class="pager-btn" aria-label="下一天" :disabled="selectedDayIndex >= tripPlan.days.length - 1" @click="selectDay(selectedDayIndex + 1, true)"><AppIcon name="chevron-right" :size="15" /></button>
                </div>
              </header>

              <div class="plate__map">
                <div id="amap-container" class="plate__canvas" />
                <div v-if="mapLoading" class="plate__overlay"><div class="skeleton" aria-hidden="true"><span class="skeleton__line" /><span class="skeleton__line" /><span class="skeleton__line" style="width: 62%" /></div></div>
                <p v-if="mapError" class="plate__error">{{ mapError }}</p>
              </div>

              <div class="plate__foot">
                <div v-if="routeLoading" class="meta">正在向高德请求当天真实道路路径…</div>
                <dl v-else-if="routeSummary" class="plate__facts">
                  <div class="plate__fact"><dt class="meta">当天实测里程</dt><dd class="num">{{ routeSummary }}</dd></div>
                  <div v-if="routeDegraded" class="plate__fact plate__fact--warn"><dt>路径提示</dt><dd>部分路段未规划成功，地图虚线为示意连线</dd></div>
                </dl>
                <p v-else class="meta">点击左侧任意天数或地图标记查看测点详情</p>
              </div>
            </div>
          </aside>
        </div>
      </div>
    </div>

    <Transition name="fade-up">
      <button v-if="showBackTop" type="button" class="back-top" aria-label="回到顶部" @click="scrollToTop"><AppIcon name="arrow-up" :size="18" /></button>
    </Transition>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import AppIcon from '@/components/AppIcon.vue'
import type { IconName } from '@/components/AppIcon.vue'
import { toast } from '@/ui/toast'
import { cacheTripPlan, fetchDayRoute, readCachedTripPlan } from '@/services/api'
import { describeAMapError, loadAMap } from '@/utils/amap'
import type { Attraction, DayRouteInfo, TripPlan } from '@/types'

const router = useRouter()
const tripPlan = ref<TripPlan | null>(null)
const editMode = ref(false), originalPlan = ref<TripPlan | null>(null), selectedDayIndex = ref(0)
const mapLoading = ref(false), mapError = ref(''), routeLoading = ref(false), routeDegraded = ref(false), routeSummary = ref(''), showBackTop = ref(false)
const brokenPhotos = reactive<Record<string, boolean>>({})

let map: any = null, amapNs: any = null, dayMarkers: any[] = [], dayPolyline: any = null
const dayRouteCache = new Map<number, DayRouteInfo | null>()
let routeAbort: AbortController | null = null, routeReqSeq = 0
const dayRefs: HTMLElement[] = []
let observer: IntersectionObserver | null = null

const warnings = computed(() => tripPlan.value?.meta?.warnings ?? [])
const totalAttractions = computed(() => tripPlan.value?.days.reduce((s, d) => s + d.attractions.length, 0) ?? 0)
const dailyBudgetAvg = computed(() => {
  const total = tripPlan.value?.budget?.total, days = tripPlan.value?.days.length ?? 0
  return total && days > 0 ? Math.round(total / days) : 0
})
const metaSource = computed(() => {
  const m = tripPlan.value?.meta
  if (!m || m.attractions_available === undefined) return '高德开放平台实时数据'
  const parts = [`高德检索 ${m.attractions_available} 景点`, `${m.hotels_available ?? 0} 酒店`]
  if (m.weather_days) parts.push(`${m.weather_days} 天天气`)
  if (m.elapsed_ms !== undefined) parts.push(m.cache_hit ? '缓存秒开' : `${(m.elapsed_ms / 1000).toFixed(1)}s`)
  return parts.join(' · ')
})
const plateNote = computed(() => {
  const d = tripPlan.value?.days[selectedDayIndex.value]
  return d ? `${d.attractions.length} 处测点 · 按游览先后顺序连线` : ''
})
const budgetSegments = computed(() => {
  const b = tripPlan.value?.budget
  if (!b) return []
  const items = [
    { key: 'hotels', label: '酒店住宿', amount: b.total_hotels, color: '#1b4d3e' },
    { key: 'meals', label: '餐饮美食', amount: b.total_meals, color: '#967244' },
    { key: 'attractions', label: '景点门票', amount: b.total_attractions, color: '#3b7a67' },
    { key: 'transportation', label: '城市交通', amount: b.total_transportation, color: '#8d877b' },
  ]
  const sum = items.reduce((acc, i) => acc + Math.max(0, i.amount), 0) || 1
  return items.map((i) => ({ ...i, pct: Math.round((Math.max(0, i.amount) / sum) * 100) }))
})
const activeBudgetSegments = computed(() => budgetSegments.value.filter((s) => s.amount > 0))

const pad2 = (v: number) => String(v).padStart(2, '0')
const formatDate = (v: string) => { const p = v.split('-'); return p.length === 3 ? `${Number(p[1])} 月 ${Number(p[2])} 日` : v }
const shortDate = (v: string) => { const p = v.split('-'); return p.length === 3 ? `${Number(p[1])}/${Number(p[2])}` : v }
const weatherForDate = (date: string) => tripPlan.value?.weather_info.find((w) => w.date === date) ?? null
const photoOf = (a: Attraction) => { const u = a.image_url || a.photos?.[0] || null; return u && !brokenPhotos[u] ? u : null }
const isValidLngLat = (lng: unknown, lat: unknown): lng is number =>
  typeof lng === 'number' && typeof lat === 'number' && Number.isFinite(lng) && Number.isFinite(lat) && Math.abs(lng) <= 180 && Math.abs(lat) <= 90
const coordsOf = (a: Attraction) => isValidLngLat(a.location?.longitude, a.location?.latitude) ? `${a.location.longitude.toFixed(4)}, ${a.location.latitude.toFixed(4)}` : ''
const mealLabel = (t: string) => ({ breakfast: '早餐', lunch: '午餐', dinner: '晚餐', snack: '小吃' }[t] ?? t)
const weatherIcon = (t: string): IconName =>
  /雷/.test(t) ? 'thunder' : /雪|冰|霜/.test(t) ? 'snow' : /雨/.test(t) ? 'rain' : /雾|霾|沙|尘/.test(t) ? 'fog' : /阴|多云/.test(t) ? 'cloud' : /晴/.test(t) ? 'sun' : 'thermometer'
const legText = (di: number, ai: number) => {
  const seg = dayRouteCache.get(di)?.segments[ai]
  if (!dayRouteCache.has(di)) return '等待加载路线里程'
  return seg ? `步行 ${(seg.distance / 1000).toFixed(1)} 公里 · 约 ${Math.round(seg.duration / 60)} 分钟` : '该段路径未规划'
}

const toRawPlan = (p: TripPlan) => JSON.parse(JSON.stringify(p)) as TripPlan
function toggleEditMode() { if (!tripPlan.value) return; originalPlan.value = toRawPlan(tripPlan.value); editMode.value = true; toast.info('已进入编辑模式，可调整地址、游览时长与顺序') }
function saveChanges() { editMode.value = false; if (tripPlan.value) cacheTripPlan(tripPlan.value); dayRouteCache.clear(); void renderDayOnMap(selectedDayIndex.value); toast.success('修改已保存并更新路线') }
function cancelEdit() { if (originalPlan.value) tripPlan.value = toRawPlan(originalPlan.value); editMode.value = false; toast.info('已撤销未保存修改') }
function deleteAttraction(di: number, ai: number) {
  const day = tripPlan.value?.days[di]
  if (!day) return
  if (day.attractions.length <= 1) { toast.warn('每天至少保留一个景点'); return }
  day.attractions.splice(ai, 1); dayRouteCache.delete(di)
  if (di === selectedDayIndex.value) void renderDayOnMap(di)
  toast.success('已删除该测点')
}
function moveAttraction(di: number, ai: number, delta: -1 | 1) {
  const list = tripPlan.value?.days[di]?.attractions
  const target = ai + delta
  if (!list || target < 0 || target >= list.length) return
  ;[list[ai], list[target]] = [list[target], list[ai]]
  dayRouteCache.delete(di)
  if (di === selectedDayIndex.value) void renderDayOnMap(di)
}

/** 按需动态加载导出依赖（html2canvas + jspdf 共 ~773KB，不拖慢结果页首屏） */
async function exportPlan(kind: 'image' | 'pdf') {
  if (!tripPlan.value) return
  const label = kind === 'image' ? '高清长图' : 'PDF 档案'
  const id = toast.info(`正在生成${label}…`, 0)
  try {
    const mod = await import('@/utils/exportPlan')
    if (kind === 'image') await mod.exportPlanAsImage(tripPlan.value.city)
    else await mod.exportPlanAsPdf(tripPlan.value.city)
    toast.dismiss(id); toast.success(`${label}已下载`)
  } catch (err) {
    toast.dismiss(id); toast.warn(err instanceof Error ? err.message : `导出${label}失败`)
  }
}

const getDayAttractions = (di: number) =>
  (tripPlan.value?.days?.[di]?.attractions ?? []).filter((a) => isValidLngLat(a.location?.longitude, a.location?.latitude))

function resolveMapCenter(): [number, number] {
  const first = getDayAttractions(selectedDayIndex.value)[0] ?? tripPlan.value?.days.flatMap((d) => d.attractions).find((a) => isValidLngLat(a.location?.longitude, a.location?.latitude))
  return first ? [first.location.longitude, first.location.latitude] : [116.397128, 39.916527]
}

function fitView(overlays: any[]) {
  const el = document.getElementById('amap-container')
  if (map && el && el.clientWidth > 0 && el.clientHeight > 0 && overlays.length) map.setFitView(overlays)
}

function drawDayRoute(AMap: any, route: DayRouteInfo) {
  if (!map || route.polyline.length < 2) return
  dayPolyline = new AMap.Polyline({ path: route.polyline, strokeColor: route.degraded ? '#9b343e' : '#1b4d3e', strokeWeight: 4, strokeOpacity: 0.92, strokeStyle: route.degraded ? 'dashed' : 'solid', showDir: true, zIndex: 60 })
  map.add(dayPolyline); fitView([dayPolyline, ...dayMarkers])
}

async function renderDayOnMap(di: number) {
  if (!map || !amapNs) return
  if (dayMarkers.length) { map.remove(dayMarkers); dayMarkers = [] }
  if (dayPolyline) { map.remove(dayPolyline); dayPolyline = null }

  const list = getDayAttractions(di)
  dayMarkers = list.map((a, order) => {
    const html = `<div style="display:flex;flex-direction:column;align-items:center;transform:translate(-50%,-100%);pointer-events:auto;"><div style="background:#1b4d3e;color:#f6f4ef;min-width:28px;height:28px;line-height:24px;border-radius:999px;text-align:center;font-size:12px;font-weight:700;padding:0 7px;box-shadow:0 4px 12px rgba(19,28,24,0.3);border:2px solid #fff;font-family:'Plus Jakarta Sans','Noto Sans SC',sans-serif;font-variant-numeric:tabular-nums;">${pad2(order + 1)}</div><div style="width:0;height:0;border-left:5px solid transparent;border-right:5px solid transparent;border-top:6px solid #1b4d3e;margin-top:-1px;"></div></div>`
    const marker = new amapNs.Marker({ position: [a.location.longitude, a.location.latitude], title: a.name, content: html, offset: new amapNs.Pixel(0, 0) })
    const iw = new amapNs.InfoWindow({
      content: `<div style="padding:12px 14px;max-width:250px;font-family:'Plus Jakarta Sans','Noto Sans SC','PingFang SC',sans-serif;"><p style="margin:0 0 4px;font-size:11px;font-weight:600;letter-spacing:0.08em;color:#967244;">DAY ${pad2(di + 1)} · STOP ${pad2(order + 1)}</p><p style="margin:0 0 6px;font-size:15px;color:#151b18;font-weight:600;">${a.name}</p><p style="margin:2px 0;font-size:12px;color:#4e5752;line-height:1.5;">${a.address}</p><p style="margin:6px 0 0;font-size:12px;color:#1b4d3e;font-weight:500;">建议游览 ${a.visit_duration} 分钟</p></div>`,
      offset: new amapNs.Pixel(0, -36),
    })
    marker.on('click', () => iw.open(map, marker.getPosition()))
    return marker
  })
  if (dayMarkers.length) { map.add(dayMarkers); fitView(dayMarkers) }

  if (list.length < 2) { routeSummary.value = list.length === 1 ? '当天仅安排 1 处测点' : ''; routeDegraded.value = false; return }
  const cached = dayRouteCache.get(di)
  if (cached !== undefined) {
    if (cached) { drawDayRoute(amapNs, cached); routeSummary.value = cached.description; routeDegraded.value = cached.degraded }
    else { routeSummary.value = '路线未能规划'; routeDegraded.value = false }
    return
  }

  routeAbort?.abort()
  const ctrl = new AbortController(); routeAbort = ctrl
  const seq = ++routeReqSeq
  routeLoading.value = true; routeSummary.value = ''
  try {
    const route = await fetchDayRoute(list.map((i) => ({ longitude: i.location.longitude, latitude: i.location.latitude })), 'walking', ctrl.signal)
    if (seq !== routeReqSeq) return
    dayRouteCache.set(di, route)
    if (!route) { routeSummary.value = '路线未能规划'; routeDegraded.value = false; return }
    drawDayRoute(amapNs, route); routeSummary.value = route.description; routeDegraded.value = route.degraded
  } catch (err) {
    if (['CanceledError', 'AbortError'].includes((err as Error)?.name) || seq !== routeReqSeq) return
    dayRouteCache.set(di, null); routeSummary.value = '路线规划失败'; routeDegraded.value = false
  } finally {
    if (seq === routeReqSeq) routeLoading.value = false
  }
}

async function initMap() {
  mapLoading.value = true; mapError.value = ''
  // 与高德 SDK 下载并行预取第 1 天路线，消除串行等待
  const day0 = getDayAttractions(0)
  const prefetch = day0.length >= 2
    ? fetchDayRoute(day0.map((i) => ({ longitude: i.location.longitude, latitude: i.location.latitude })), 'walking').then((r) => dayRouteCache.set(0, r)).catch(() => undefined)
    : Promise.resolve()
  try {
    amapNs = await loadAMap()
    const el = document.getElementById('amap-container')
    if (!el || !el.clientWidth || !el.clientHeight) throw new Error('地图容器尺寸为 0，无法初始化地图')
    map = new amapNs.Map('amap-container', { zoom: 12, center: resolveMapCenter(), viewMode: '3D', features: ['bg', 'road', 'building'] })
    if (amapNs.Scale) map.addControl(new amapNs.Scale())
    if (amapNs.ToolBar) map.addControl(new amapNs.ToolBar({ position: 'RB' }))
    await prefetch
    await renderDayOnMap(selectedDayIndex.value)
  } catch (err) {
    mapError.value = describeAMapError(err)
  } finally {
    mapLoading.value = false
  }
}

function selectDay(di: number, scroll = true) {
  if (!tripPlan.value?.days?.[di]) return
  const changed = selectedDayIndex.value !== di
  selectedDayIndex.value = di
  if (changed) void renderDayOnMap(di)
  if (scroll) dayRefs[di]?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
const scrollToSection = (id: string) => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
const setDayRef = (el: HTMLElement | null, idx: number) => { if (el) dayRefs[idx] = el }
const goBack = () => router.push('/')
const scrollToTop = () => window.scrollTo({ top: 0, behavior: 'smooth' })
const handleScroll = () => {
  showBackTop.value = window.scrollY > 560
  if (window.scrollY < 120 && selectedDayIndex.value !== 0) { selectedDayIndex.value = 0; void renderDayOnMap(0) }
}

function observeDays() {
  observer?.disconnect()
  if (typeof IntersectionObserver === 'undefined') return
  observer = new IntersectionObserver((entries) => {
    const top = entries.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)[0]
    const idx = top ? dayRefs.indexOf(top.target as HTMLElement) : -1
    if (idx >= 0 && idx !== selectedDayIndex.value) { selectedDayIndex.value = idx; void renderDayOnMap(idx) }
  }, { rootMargin: '-160px 0px -55% 0px', threshold: 0 })
  dayRefs.forEach((el) => el && observer?.observe(el))
}

onMounted(async () => {
  tripPlan.value = readCachedTripPlan()
  window.addEventListener('scroll', handleScroll, { passive: true })
  if (!tripPlan.value) return
  await nextTick(); observeDays(); await initMap()
})
onBeforeUnmount(() => {
  observer?.disconnect(); window.removeEventListener('scroll', handleScroll)
  routeAbort?.abort(); map?.destroy(); map = null
})
watch(editMode, (v) => (v ? observer?.disconnect() : observeDays()))
</script>

<style scoped>
.result { max-width: var(--page-max); margin: 0 auto; padding: var(--gap-5) var(--gap-5) 0; }
.empty-card { max-width: 34rem; margin: 3rem auto; padding: 3rem 2.5rem; border-radius: var(--radius-lg); background: var(--sheet); border: 1px solid var(--rule); box-shadow: var(--shadow-md); text-align: center; display: flex; flex-direction: column; align-items: center; gap: 0.9rem; }
.empty-card__icon { width: 58px; height: 58px; border-radius: 16px; background: var(--obsidian); color: var(--brass-light); display: flex; align-items: center; justify-content: center; margin-bottom: 0.35rem; }
.empty-card__text { margin-bottom: 0.75rem; }

.masthead-card { overflow: hidden; border-radius: var(--radius-lg); background: var(--sheet); border: 1px solid var(--rule); box-shadow: var(--shadow-md); margin-bottom: var(--gap-5); }
.masthead-card__hero { padding: 1.5rem 2.25rem 2rem; background: radial-gradient(circle at 92% 10%, rgba(214, 184, 136, 0.2), transparent 46%), radial-gradient(circle at 12% 100%, rgba(45, 122, 98, 0.25), transparent 52%), linear-gradient(135deg, var(--obsidian) 0%, #182922 100%); color: var(--ink-on-dark); }
.masthead-card__top { display: flex; align-items: center; justify-content: space-between; gap: var(--gap-3); flex-wrap: wrap; margin-bottom: 1.5rem; }
.back-btn, .ghost-btn { display: inline-flex; align-items: center; gap: 0.4rem; height: 36px; padding: 0 0.9rem; border-radius: 10px; background: rgba(255, 255, 255, 0.09); border: 1px solid rgba(255, 255, 255, 0.16); color: var(--ink-on-dark); font-size: var(--text-meta); font-weight: 500; transition: background-color var(--dur-fast) var(--ease); }
.back-btn { border-radius: var(--radius-pill); }
.back-btn:hover, .ghost-btn:hover { background: rgba(255, 255, 255, 0.18); }
.masthead-card__actions { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
.ghost-btn--accent { background: rgba(214, 184, 136, 0.18); border-color: rgba(214, 184, 136, 0.42); color: #f9efdf; }
.ghost-btn--save { background: var(--signal); border-color: var(--signal); color: #fff; }
.masthead-card__eyebrow { font-size: 11px; font-weight: 600; letter-spacing: 0.16em; color: var(--brass-light); margin-bottom: 0.45rem; }
.masthead-card__title { margin-bottom: 0.6rem; color: #fff; }
.masthead-card__dates { display: inline-flex; align-items: center; gap: 0.45rem; color: var(--ink-on-dark-muted); }

.summary { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); }
.summary__cell { padding: 1.2rem 1.5rem; border-right: 1px solid var(--rule); min-width: 0; }
.summary__cell:last-child { border-right: none; }
.summary__label { font-size: var(--text-xs); font-weight: 600; color: var(--ink-faint); margin-bottom: 0.35rem; }
.summary__value { font-family: var(--font-display); font-size: 1.5rem; font-weight: 600; line-height: 1.2; display: flex; align-items: baseline; gap: 0.35rem; flex-wrap: wrap; }
.summary__unit { font-family: var(--font-body); font-size: var(--text-xs); font-weight: 500; color: var(--ink-faint); }
.summary__sub { font-family: var(--font-body); font-size: var(--text-xs); font-weight: 500; color: var(--signal); background: var(--signal-tint); padding: 0.1rem 0.45rem; border-radius: var(--radius-pill); }
.summary__value--text { font-family: var(--font-body); font-size: var(--text-meta); font-weight: 500; line-height: 1.5; color: var(--ink-mid); }

.day-nav { position: sticky; top: var(--header-h); z-index: 45; margin: 0 calc(var(--gap-5) * -1) var(--gap-5); padding: 0.7rem var(--gap-5); background: rgba(246, 244, 239, 0.88); backdrop-filter: blur(14px); border-bottom: 1px solid var(--rule); }
.day-nav__scroll { display: flex; align-items: center; gap: 0.5rem; overflow-x: auto; scrollbar-width: none; }
.day-nav__scroll::-webkit-scrollbar { display: none; }
.day-pill { display: inline-flex; align-items: center; gap: 0.45rem; height: 36px; padding: 0 0.85rem; border-radius: var(--radius-pill); border: 1px solid var(--rule-mid); background: var(--sheet); color: var(--ink-mid); font-size: var(--text-meta); font-weight: 500; white-space: nowrap; flex-shrink: 0; box-shadow: var(--shadow-xs); }
.day-pill:hover { border-color: var(--signal); color: var(--signal); }
.day-pill.is-active { background: var(--signal); border-color: var(--signal); color: #fff; }
.day-pill__num { font-size: 11px; font-weight: 700; color: var(--brass); }
.day-pill.is-active .day-pill__num { color: var(--brass-light); }
.day-pill__date { font-size: var(--text-xs); opacity: 0.72; }
.day-pill--sec { background: transparent; box-shadow: none; }
.day-nav__sep { width: 1px; height: 18px; background: var(--rule-mid); margin: 0 0.2rem; flex-shrink: 0; }

.sheet-body { display: flex; flex-direction: column; gap: var(--gap-5); }
.layout { display: grid; grid-template-columns: minmax(0, 1fr) 432px; gap: var(--gap-6); align-items: start; }
.days { display: flex; flex-direction: column; gap: var(--gap-6); min-width: 0; }
.day { padding-bottom: var(--gap-6); border-bottom: 1px solid var(--rule); scroll-margin-top: calc(var(--header-h) + 74px); }
.day__head { display: flex; align-items: center; justify-content: space-between; gap: var(--gap-3); flex-wrap: wrap; margin-bottom: var(--gap-3); }
.day__head-main, .day__head-meta { display: flex; align-items: center; gap: 0.55rem; flex-wrap: wrap; }
.day__tag { padding: 0.2rem 0.55rem; border-radius: 6px; background: var(--brass-tint); color: var(--brass); font-size: 11px; font-weight: 700; letter-spacing: 0.1em; }
.day.is-current .day__tag { background: var(--signal); color: #fff; }
.day__chip { display: inline-flex; align-items: center; gap: 0.35rem; padding: 0.25rem 0.65rem; border-radius: var(--radius-pill); background: var(--sheet); border: 1px solid var(--rule); font-size: var(--text-xs); color: var(--ink-mid); }
.day__chip--w { background: var(--brass-tint); border-color: rgba(150, 114, 68, 0.22); color: #6d502b; }
.day__focus { display: inline-flex; align-items: center; gap: 0.3rem; padding: 0.25rem 0.7rem; border-radius: var(--radius-pill); border: 1px solid var(--signal-border); background: var(--signal-tint); color: var(--signal-dark); font-size: var(--text-xs); font-weight: 600; }
.day__focus:hover { background: var(--signal); color: #fff; }
.day__active { display: inline-flex; align-items: center; gap: 0.35rem; font-size: var(--text-xs); font-weight: 600; color: var(--signal); }
.day__active-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--signal); }
.day__desc { margin-bottom: var(--gap-5); }

.traverse { display: flex; flex-direction: column; }
.station, .leg { display: grid; grid-template-columns: 38px minmax(0, 1fr); gap: 0.9rem; }
.station__rail { display: flex; flex-direction: column; align-items: center; }
.station__marker { width: 34px; height: 34px; border-radius: 50%; background: var(--signal); color: #fff; font-size: 12px; font-weight: 700; display: flex; align-items: center; justify-content: center; box-shadow: 0 0 0 4px var(--paper), 0 4px 10px rgba(27, 77, 62, 0.22); margin-top: 0.35rem; flex-shrink: 0; }
.station__line { width: 2px; flex: 1; min-height: 18px; margin-top: 6px; background: linear-gradient(180deg, rgba(27, 77, 62, 0.45), rgba(27, 77, 62, 0.18)); }
.station__card { background: var(--sheet); border: 1px solid var(--rule); border-radius: var(--radius-surface); padding: 1.25rem 1.4rem; box-shadow: var(--shadow-sm); transition: box-shadow var(--dur-base) var(--ease), border-color var(--dur-base) var(--ease); }
.station__card:hover { border-color: var(--rule-mid); box-shadow: var(--shadow-md); }
.station__inner { display: flex; align-items: flex-start; justify-content: space-between; gap: 1.25rem; }
.station__content { flex: 1; min-width: 0; }
.station__head { display: flex; align-items: center; justify-content: space-between; gap: var(--gap-3); flex-wrap: wrap; }
.station__name { font-family: var(--font-display); font-size: 1.25rem; font-weight: 600; line-height: 1.3; }
.station__price { padding: 0.2rem 0.65rem; border-radius: var(--radius-pill); background: var(--brass-tint); color: #70522a; font-size: var(--text-xs); font-weight: 600; }
.station__price--free { background: var(--signal-tint); color: var(--signal-dark); }
.station__addr { display: flex; align-items: flex-start; gap: 0.35rem; margin-top: 0.4rem; }
.station__facts { display: flex; flex-wrap: wrap; gap: 0.45rem; margin-top: 0.75rem; }
.fact-chip { display: inline-flex; align-items: center; gap: 0.3rem; padding: 0.22rem 0.6rem; border-radius: 7px; background: var(--paper); color: var(--ink-mid); font-size: var(--text-xs); font-weight: 500; }
.fact-chip--brass { background: var(--brass-tint); color: #70522a; }
.fact-chip--sub { color: var(--ink-faint); }
.station__desc { margin-top: 0.85rem; font-size: var(--text-meta); line-height: var(--leading-relaxed); color: var(--ink-mid); }
.station__photo { flex: 0 0 132px; width: 132px; height: 102px; border-radius: 12px; overflow: hidden; border: 1px solid var(--rule); background: var(--sheet-subtle); }
.station__photo img { width: 100%; height: 100%; object-fit: cover; }
.station__edit { display: grid; grid-template-columns: 1fr 1fr; gap: var(--gap-3); margin-top: 1.1rem; padding: 1rem; border-radius: 12px; background: var(--paper); border: 1px solid var(--rule-mid); }
.station__tools { grid-column: 1 / -1; display: flex; flex-wrap: wrap; gap: var(--gap-2); padding-top: var(--gap-2); border-top: 1px solid var(--rule); }
.station__del { margin-left: auto; color: var(--rust); }

.leg { align-items: center; min-height: 44px; }
.leg__rail { display: flex; justify-content: center; height: 100%; }
.leg__line { width: 2px; height: 100%; background: repeating-linear-gradient(180deg, rgba(27, 77, 62, 0.35) 0 4px, transparent 4px 8px); }
.leg__pill { justify-self: start; display: inline-flex; align-items: center; gap: 0.4rem; padding: 0.28rem 0.75rem; border-radius: var(--radius-pill); background: var(--sheet-subtle); color: var(--ink-mid); font-size: var(--text-xs); font-weight: 500; }

.subblock { margin-top: var(--gap-5); }
.subhead { display: inline-flex; align-items: center; gap: 0.4rem; font-size: var(--text-xs); font-weight: 700; letter-spacing: 0.06em; color: var(--ink-faint); margin-bottom: 0.7rem; }
.lodging__card { padding: 1.15rem 1.35rem; border-radius: 14px; background: var(--sheet); border: 1px solid var(--rule); border-left: 3px solid var(--brass); box-shadow: var(--shadow-xs); }
.lodging__top { display: flex; align-items: baseline; justify-content: space-between; gap: var(--gap-3); flex-wrap: wrap; }
.lodging__name { font-family: var(--font-display); font-size: 1.15rem; font-weight: 600; }
.lodging__cost { font-size: var(--text-meta); font-weight: 600; color: var(--signal); }
.lodging__addr { display: flex; align-items: center; gap: 0.35rem; margin-top: 0.3rem; }
.meals__grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.75rem; }
.meal-card { display: flex; flex-direction: column; gap: 0.35rem; padding: 1rem 1.1rem; border-radius: 14px; background: var(--sheet); border: 1px solid var(--rule); box-shadow: var(--shadow-xs); }
.meal-card__top { display: flex; align-items: center; justify-content: space-between; }
.meal-card__type { font-size: var(--text-xs); font-weight: 700; color: var(--brass); }
.meal-card__cost, .meal-card__desc { font-size: var(--text-xs); }
.meal-card__name { font-size: var(--text-meta); font-weight: 600; }
.tips__list { display: flex; flex-direction: column; gap: 0.45rem; padding: 1rem 1.25rem; border-radius: 14px; background: var(--sheet-subtle); font-size: var(--text-meta); line-height: var(--leading-relaxed); color: var(--ink-mid); }
.tips__list li { position: relative; padding-left: 1rem; }
.tips__list li::before { content: ''; position: absolute; left: 0; top: 0.72em; width: 5px; height: 5px; border-radius: 50%; background: var(--brass); }

.editorial-card { padding: 1.75rem 1.875rem; border-radius: var(--radius-surface); background: var(--sheet); border: 1px solid var(--rule); box-shadow: var(--shadow-sm); scroll-margin-top: calc(var(--header-h) + 74px); }
.editorial-card__head { display: flex; align-items: flex-end; justify-content: space-between; gap: var(--gap-4); flex-wrap: wrap; margin-bottom: 1.25rem; }
.editorial-card__title { margin-top: 0.25rem; }
.budget__total { display: flex; flex-direction: column; align-items: flex-end; }
.budget__val { font-family: var(--font-display); font-size: 1.875rem; font-weight: 600; line-height: 1.1; color: var(--signal); }
.budget__bar { display: flex; height: 10px; border-radius: var(--radius-pill); overflow: hidden; gap: 2px; background: var(--sheet-subtle); margin-bottom: 1.25rem; }
.budget__seg { height: 100%; min-width: 4px; transition: width var(--dur-slow) var(--ease); }
.budget__grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.75rem 1.5rem; margin-bottom: 1rem; }
.budget__item { display: flex; align-items: center; justify-content: space-between; padding: 0.7rem 0.9rem; border-radius: 10px; background: var(--paper); font-size: var(--text-meta); }
.budget__label { display: inline-flex; align-items: center; gap: 0.5rem; color: var(--ink-mid); }
.budget__dot { width: 8px; height: 8px; border-radius: 50%; }
.budget__amount { display: inline-flex; align-items: baseline; gap: 0.45rem; }
.advice__quote { margin-top: 1rem; padding: 1rem 1.25rem; border-left: 3px solid var(--brass); border-radius: 0 12px 12px 0; background: var(--paper); color: var(--ink-mid); line-height: var(--leading-relaxed); }

.weather__wrap { margin-top: 1.1rem; overflow-x: auto; }
.weather__table { width: 100%; border-collapse: collapse; font-size: var(--text-meta); }
.weather__table th, .weather__table td { padding: 0.8rem 0.75rem 0.8rem 0; text-align: left; border-bottom: 1px solid var(--rule); }
.weather__table th { font-size: var(--text-xs); font-weight: 600; color: var(--ink-faint); border-bottom-color: var(--rule-mid); }
.weather__table tbody tr:last-child td { border-bottom: none; }
.weather__date { font-weight: 600; white-space: nowrap; }
.weather__cell { display: inline-flex; align-items: center; gap: 0.4rem; white-space: nowrap; }
.weather__ico { color: var(--brass); }
.weather__temp { font-weight: 600; color: var(--ink-mid); }
.weather__temp--hi { color: var(--signal); }

.plate { position: sticky; top: calc(var(--header-h) + 76px); }
.plate__card { overflow: hidden; border-radius: 18px; background: var(--sheet); border: 1px solid var(--rule); box-shadow: var(--shadow-md); }
.plate__head { display: flex; align-items: center; justify-content: space-between; gap: var(--gap-3); padding: 1.1rem 1.25rem; border-bottom: 1px solid var(--rule); }
.plate__eyebrow { display: block; font-size: 10px; font-weight: 700; letter-spacing: 0.14em; color: var(--brass); margin-bottom: 0.15rem; }
.plate__title { font-family: var(--font-display); font-size: 1.2rem; font-weight: 600; }
.plate__pager { display: inline-flex; gap: 0.35rem; flex-shrink: 0; }
.pager-btn { display: inline-flex; align-items: center; justify-content: center; width: 34px; height: 34px; border-radius: 9px; border: 1px solid var(--rule-mid); background: var(--paper); }
.pager-btn:hover:not(:disabled) { background: var(--signal-tint); border-color: var(--signal); color: var(--signal); }
.pager-btn:disabled { opacity: 0.35; cursor: not-allowed; }
.plate__map { position: relative; height: clamp(320px, calc(100vh - 300px), 430px); background: var(--sheet-subtle); }
.plate__canvas { width: 100%; height: 100%; }
.plate__overlay { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; padding: var(--gap-5); background: var(--sheet); }
.plate__error { position: absolute; left: 12px; right: 12px; bottom: 12px; padding: 0.7rem 0.9rem; border-radius: 10px; background: var(--rust-tint); border: 1px solid var(--rust-border); color: var(--rust); font-size: var(--text-xs); }
.plate__foot { padding: 0.95rem 1.25rem; background: var(--paper); border-top: 1px solid var(--rule); }
.plate__facts { display: flex; flex-direction: column; gap: 0.35rem; }
.plate__fact { display: flex; align-items: baseline; justify-content: space-between; gap: var(--gap-3); font-size: var(--text-meta); }
.plate__fact dd { font-weight: 600; }
.plate__fact--warn, .plate__fact--warn dd { color: var(--rust); font-size: var(--text-xs); font-weight: 500; }

.back-top { position: fixed; right: var(--gap-5); bottom: var(--gap-5); z-index: 80; display: flex; align-items: center; justify-content: center; width: 46px; height: 46px; border-radius: 50%; background: var(--obsidian); color: var(--brass-light); box-shadow: var(--shadow-lg); transition: transform var(--dur-base) var(--ease), background-color var(--dur-base) var(--ease); }
.back-top:hover { background: var(--signal); color: #fff; transform: translateY(-2px); }
.fade-up-enter-active, .fade-up-leave-active { transition: opacity var(--dur-base) var(--ease), transform var(--dur-base) var(--ease); }
.fade-up-enter-from, .fade-up-leave-to { opacity: 0; transform: translateY(10px); }

@media (max-width: 1080px) {
  .layout { grid-template-columns: 1fr; }
  .plate { position: static; order: -1; }
  .plate__map { height: 360px; }
  .summary { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .summary__cell:nth-child(2n) { border-right: none; }
  .summary__cell:nth-child(-n + 2) { border-bottom: 1px solid var(--rule); }
}
@media (max-width: 768px) {
  .result { padding: var(--gap-4) var(--gap-4) 0; }
  .masthead-card__hero { padding: 1.25rem 1.35rem 1.5rem; }
  .day-nav { top: 58px; margin: 0 calc(var(--gap-4) * -1) var(--gap-4); padding: 0.6rem var(--gap-4); }
  .day-nav__scroll { gap: 0.4rem; padding-right: var(--gap-4); -webkit-mask-image: linear-gradient(90deg, #000 0%, #000 90%, transparent 100%); mask-image: linear-gradient(90deg, #000 0%, #000 90%, transparent 100%); }
  .day-pill { height: 34px; padding: 0 0.7rem; font-size: var(--text-xs); }
  .station, .leg { grid-template-columns: 30px minmax(0, 1fr); gap: 0.65rem; }
  .station__marker { width: 28px; height: 28px; font-size: 11px; }
  .station__card { padding: 1.05rem 1.1rem; }
  .station__inner { flex-direction: column; }
  .station__photo { width: 100%; height: 160px; flex: none; }
  .station__edit, .meals__grid, .budget__grid { grid-template-columns: 1fr; }
  .editorial-card { padding: 1.35rem 1.25rem; }
  .weather__table { min-width: 440px; }
  .back-top { right: var(--gap-4); bottom: calc(var(--gap-4) + env(safe-area-inset-bottom)); }
}
@media (max-width: 340px) {
  .summary { grid-template-columns: 1fr; }
  .summary__cell { border-right: none; border-bottom: 1px solid var(--rule); }
  .summary__cell:last-child { border-bottom: none; }
}
</style>
