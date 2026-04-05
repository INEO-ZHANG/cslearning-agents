<template>
  <div class="app-shell">
    <header class="topbar glass-card fade-in-up">
      <div class="hero-copy">
        <p class="eyebrow">LangGraph 驱动的系统智能学习伙伴</p>
        <h1>计算机科学与编程学习中枢</h1>
        <p class="tagline">
          根据学习进度推荐资源、生成练习题、答疑解惑；现在支持按主题切换并分别保存学习进度。
        </p>
      </div>
      <div class="theme-switcher">
        <span class="metric-pill">当前主题</span>
        <el-select v-model="themeStore.selectedThemeId" size="large" @change="handleThemeChange">
          <el-option
            v-for="theme in themeStore.themes"
            :key="theme.id"
            :label="theme.title"
            :value="theme.id"
          />
        </el-select>
        <p class="theme-description">{{ themeStore.selectedTheme.description }}</p>
      </div>
      <nav class="nav-grid">
        <RouterLink v-for="item in navItems" :key="item.to" :to="item.to" class="nav-card" :class="{ active: route.path === item.to }">
          <span class="nav-title">{{ item.label }}</span>
          <span class="nav-desc">{{ item.description }}</span>
        </RouterLink>
      </nav>
    </header>

    <main class="page-shell">
      <RouterView />
    </main>
  </div>
</template>

<script setup lang="ts">
import { onMounted } from "vue";
import { RouterLink, RouterView, useRoute } from "vue-router";

import { useDashboardStore } from "@/stores/dashboard";
import { useExerciseStore } from "@/stores/exercise";
import { useRecommendationStore } from "@/stores/recommendation";
import { useThemeStore } from "@/stores/theme";
import { useTutorStore } from "@/stores/tutor";

const route = useRoute();
const themeStore = useThemeStore();
const dashboardStore = useDashboardStore();
const recommendationStore = useRecommendationStore();
const exerciseStore = useExerciseStore();
const tutorStore = useTutorStore();
const navItems = [
  { to: "/", label: "学习仪表盘", description: "查看知识图谱、今日任务与活动记录" },
  { to: "/recommendations", label: "资源推荐", description: "根据掌握度推送下一步学习材料" },
  { to: "/exercises", label: "练习工作台", description: "生成练习题并获取 AI 点评" },
  { to: "/tutor", label: "导师问答", description: "基于资料引用进行流式答疑" }
];

async function handleThemeChange() {
  recommendationStore.bundle = null;
  exerciseStore.currentPack = null;
  exerciseStore.feedback = null;
  tutorStore.status = [];
  tutorStore.chunks = [];
  tutorStore.finalAnswer = null;
  await dashboardStore.load("demo-learner", themeStore.selectedThemeId);
}

onMounted(async () => {
  if (!dashboardStore.snapshot || dashboardStore.snapshot.theme_id !== themeStore.selectedThemeId) {
    await dashboardStore.load("demo-learner", themeStore.selectedThemeId);
  }
});
</script>

<style scoped>
.app-shell {
  min-height: 100vh;
}

.topbar {
  margin: 20px;
  padding: 28px;
  display: grid;
  gap: 24px;
  background:
    linear-gradient(135deg, rgba(15, 118, 110, 0.08), rgba(192, 132, 26, 0.08)),
    rgba(255, 255, 255, 0.82);
}

.hero-copy {
  display: grid;
  gap: 0;
}

.eyebrow {
  margin: 0 0 8px;
  color: var(--brand);
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

h1 {
  margin: 0;
  font-family: "Fraunces", "Noto Serif SC", serif;
  font-size: clamp(32px, 4vw, 52px);
  line-height: 1.05;
}

.tagline {
  max-width: 780px;
  margin: 12px 0 0;
  color: var(--muted);
  line-height: 1.7;
}

.theme-switcher {
  display: grid;
  gap: 10px;
  max-width: 420px;
}

.theme-description {
  margin: 0;
  color: var(--muted);
  line-height: 1.6;
}

.nav-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}

.nav-card {
  display: grid;
  gap: 6px;
  padding: 16px;
  background: rgba(255, 255, 255, 0.72);
  border-radius: 18px;
  border: 1px solid transparent;
  transition: transform 0.2s ease, border-color 0.2s ease, background 0.2s ease;
}

.nav-card:hover,
.nav-card.active {
  transform: translateY(-2px);
  border-color: rgba(15, 118, 110, 0.28);
  background: rgba(255, 255, 255, 0.94);
}

.nav-title {
  font-weight: 700;
}

.nav-desc {
  color: var(--muted);
  font-size: 13px;
  line-height: 1.5;
}

@media (max-width: 960px) {
  .topbar {
    margin: 12px;
    padding: 20px;
  }

  .nav-grid {
    grid-template-columns: 1fr;
  }
}
</style>
