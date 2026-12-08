<template>
  <div class="shell paper-texture">
    <!-- 顶栏：通透玻璃质感，克制的精品旅行礼宾品牌标识 -->
    <header class="masthead" :class="{ 'is-scrolled': scrolled }">
      <div class="masthead__inner">
        <router-link to="/" class="masthead__brand">
          <span class="masthead__mark" aria-hidden="true">
            <AppIcon name="compass" :size="17" :stroke-width="1.65" />
          </span>
          <span class="masthead__wordmark">
            <span class="masthead__name">漫行</span>
            <span class="masthead__sub">智能旅行助手</span>
          </span>
        </router-link>

        <nav class="masthead__nav" aria-label="主导航">
          <router-link to="/" class="masthead__link" exact-active-class="is-active">
            定制行程
          </router-link>
          <router-link
            v-if="cachedCity"
            to="/result"
            class="masthead__link masthead__link--pill"
            active-class="is-active"
          >
            <AppIcon name="map" :size="14" />
            <span>{{ cachedCity }}行程</span>
          </router-link>
        </nav>

        <div class="masthead__meta">
          <span class="masthead__dot" aria-hidden="true" />
          <span class="meta">高德实景数据 · LangGraph 编排</span>
        </div>
      </div>
    </header>

    <main class="shell__main">
      <router-view />
    </main>

    <footer class="colophon">
      <div class="colophon__inner">
        <div class="colophon__brand">
          <span class="colophon__title">漫行 · VOYAGE</span>
          <span class="meta">为真实世界编排的私属行程</span>
        </div>
        <div class="colophon__notes">
          <p class="colophon__line meta">
            景点、酒店、天气与道路里程均取自高德开放平台实时接口。
          </p>
          <p class="colophon__line meta">
            行程节奏由大语言模型智能编排，出发前请以景区最新开放公告为准。
          </p>
        </div>
      </div>
    </footer>

    <ToastHost />
  </div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import AppIcon from '@/components/AppIcon.vue'
import ToastHost from '@/ui/ToastHost.vue'
import { readCachedTripPlan } from '@/services/api'

const route = useRoute()
const scrolled = ref(false)
const cachedCity = ref('')

function syncCachedPlan(): void {
  cachedCity.value = readCachedTripPlan()?.city ?? ''
}

function onScroll(): void {
  scrolled.value = window.scrollY > 12
}

onMounted(() => {
  syncCachedPlan()
  onScroll()
  window.addEventListener('scroll', onScroll, { passive: true })
})

onBeforeUnmount(() => {
  window.removeEventListener('scroll', onScroll)
})

watch(() => route.fullPath, syncCachedPlan)
</script>

<style scoped>
.shell {
  position: relative;
  display: flex;
  flex-direction: column;
  min-height: 100vh;
  min-height: 100dvh;
}

.masthead,
.shell__main,
.colophon {
  position: relative;
  z-index: 1;
}

/* ---------- 顶栏 ---------- */
.masthead {
  position: sticky;
  top: 0;
  z-index: 60;
  background-color: rgba(246, 244, 239, 0.82);
  backdrop-filter: blur(18px);
  -webkit-backdrop-filter: blur(18px);
  border-bottom: 1px solid var(--rule);
  transition:
    background-color var(--dur-base) var(--ease),
    box-shadow var(--dur-base) var(--ease),
    border-color var(--dur-base) var(--ease);
}

.masthead.is-scrolled {
  background-color: rgba(255, 255, 255, 0.9);
  border-bottom-color: var(--rule-mid);
  box-shadow: var(--shadow-xs);
}

.masthead__inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--gap-5);
  max-width: var(--page-max);
  height: var(--header-h);
  margin: 0 auto;
  padding: 0 var(--gap-5);
}

.masthead__brand {
  display: inline-flex;
  align-items: center;
  gap: 0.65rem;
  color: var(--ink);
  text-decoration: none;
  flex-shrink: 0;
}

.masthead__mark {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background-color: var(--obsidian);
  color: var(--brass-light);
  box-shadow: var(--shadow-xs);
  transition: transform var(--dur-base) var(--ease);
}

.masthead__brand:hover .masthead__mark {
  transform: rotate(-10deg);
}

.masthead__wordmark {
  display: inline-flex;
  align-items: baseline;
  gap: 0.5rem;
}

.masthead__name {
  font-family: var(--font-display);
  font-size: 1.3125rem;
  font-weight: 600;
  letter-spacing: 0.04em;
  line-height: 1;
}

.masthead__sub {
  font-size: var(--text-xs);
  color: var(--ink-faint);
  padding-left: 0.5rem;
  border-left: 1px solid var(--rule-mid);
}

.masthead__nav {
  display: flex;
  align-items: center;
  gap: var(--gap-2);
}

.masthead__link {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
  height: 34px;
  padding: 0 0.875rem;
  border-radius: var(--radius-pill);
  font-size: var(--text-meta);
  font-weight: 500;
  color: var(--ink-mid);
  text-decoration: none;
  transition:
    background-color var(--dur-fast) var(--ease),
    color var(--dur-fast) var(--ease);
}

.masthead__link:hover {
  color: var(--ink);
  background-color: rgba(21, 27, 24, 0.05);
}

.masthead__link.is-active {
  color: var(--signal);
  background-color: var(--signal-tint);
}

.masthead__link--pill {
  border: 1px solid var(--rule-mid);
}

.masthead__link--pill.is-active {
  border-color: var(--signal-border);
}

.masthead__meta {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  flex-shrink: 0;
}

.masthead__dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background-color: var(--signal);
  box-shadow: 0 0 0 3px var(--signal-tint);
}

/* ---------- 主体 ---------- */
.shell__main {
  flex: 1 1 auto;
  min-width: 0;
}

/* ---------- 版记 ---------- */
.colophon {
  border-top: 1px solid var(--rule);
  margin-top: var(--gap-8);
  background-color: rgba(255, 255, 255, 0.52);
}

.colophon__inner {
  max-width: var(--page-max);
  margin: 0 auto;
  padding: var(--gap-6) var(--gap-5) calc(var(--gap-7) + env(safe-area-inset-bottom));
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--gap-6);
  flex-wrap: wrap;
}

.colophon__brand {
  display: flex;
  flex-direction: column;
  gap: var(--gap-1);
}

.colophon__title {
  font-family: var(--font-display);
  font-size: 1.0625rem;
  font-weight: 600;
  letter-spacing: 0.08em;
  color: var(--ink);
}

.colophon__notes {
  display: flex;
  flex-direction: column;
  gap: var(--gap-1);
  text-align: right;
}

.colophon__line {
  margin: 0;
}

/* ---------- 响应式 ---------- */
@media (max-width: 900px) {
  .masthead__meta {
    display: none;
  }
}

@media (max-width: 768px) {
  .masthead__inner {
    height: 58px;
    padding: 0 var(--gap-4);
    gap: var(--gap-3);
  }

  .masthead__sub {
    display: none;
  }

  .colophon__inner {
    padding: var(--gap-5) var(--gap-4) calc(var(--gap-6) + env(safe-area-inset-bottom));
    flex-direction: column;
    gap: var(--gap-3);
  }

  .colophon__notes {
    text-align: left;
  }
}
</style>
