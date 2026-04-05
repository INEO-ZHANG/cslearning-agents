<template>
  <section class="soft-grid two fade-in-up">
    <div class="glass-card hero-panel">
      <span class="metric-pill">学习画像</span>
      <h2 class="section-title">从进度到下一步行动，一屏看清</h2>
      <p class="section-subtitle">
        当前主题：{{ themeStore.selectedTheme.title }}。系统会基于该主题的知识图谱、最近活动和待补齐节点，为你安排最值得投入的学习动作。
      </p>

      <div class="soft-grid three metrics">
        <article class="metric-box">
          <span>已掌握</span>
          <strong>{{ masteredCount }}</strong>
        </article>
        <article class="metric-box">
          <span>正在推进</span>
          <strong>{{ inProgressCount }}</strong>
        </article>
        <article class="metric-box">
          <span>今日任务</span>
          <strong>{{
            dashboardStore.snapshot?.today_tasks.length ?? 0
          }}</strong>
        </article>
      </div>
    </div>

    <div class="glass-card task-panel">
      <div class="card-header">
        <div>
          <span class="metric-pill">今日建议</span>
          <h3>建议优先学习的知识点</h3>
        </div>
        <el-button
          type="primary"
          round
          :loading="dashboardStore.loading"
          @click="dashboardStore.load('demo-learner', themeStore.selectedThemeId)"
        >
          刷新快照
        </el-button>
      </div>

      <el-skeleton :loading="dashboardStore.loading" animated :rows="4">
        <div v-if="dashboardStore.snapshot" class="soft-grid">
          <article
            v-for="task in dashboardStore.snapshot.today_tasks"
            :key="task.id"
            class="task-item"
          >
            <div>
              <h4>{{ task.title }}</h4>
              <p>{{ task.reason }}</p>
            </div>
            <span>{{ task.estimated_minutes }} 分钟</span>
          </article>
        </div>
      </el-skeleton>
      <el-alert
        v-if="dashboardStore.error"
        :title="dashboardStore.error"
        type="error"
        show-icon
        :closable="false"
      />
    </div>
  </section>

  <section class="soft-grid two">
    <div class="glass-card panel">
      <div class="card-header">
        <div>
          <span class="metric-pill">知识图谱</span>
          <h3>当前重点知识点</h3>
        </div>
      </div>
      <div class="soft-grid">
        <article
          v-for="node in dashboardStore.focusNodes"
          :key="node.node_id"
          class="progress-row"
        >
          <div class="progress-copy">
            <strong>{{ node.title }}</strong>
            <span>{{ Math.round(node.mastery_score * 100) }}% 掌握度</span>
          </div>
          <el-progress
            :percentage="Math.round(node.mastery_score * 100)"
            color="#0f766e"
            :stroke-width="10"
          />
        </article>
      </div>
    </div>

    <div class="glass-card panel">
      <div class="card-header">
        <div>
          <span class="metric-pill">近期轨迹</span>
          <h3>最近发生了什么</h3>
        </div>
      </div>
      <div class="soft-grid">
        <article
          v-for="event in dashboardStore.snapshot?.recent_activity ?? []"
          :key="event.id"
          class="activity-item"
        >
          <div>
            <strong>{{ event.title }}</strong>
            <p>{{ event.description }}</p>
          </div>
        </article>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, watch } from "vue";

import { useDashboardStore } from "@/stores/dashboard";
import { useThemeStore } from "@/stores/theme";

const dashboardStore = useDashboardStore();
const themeStore = useThemeStore();

const masteredCount = computed(
  () =>
    Object.values(dashboardStore.snapshot?.mastery_map ?? {}).filter(
      (node) => node.status === "mastered",
    ).length,
);

const inProgressCount = computed(
  () =>
    Object.values(dashboardStore.snapshot?.mastery_map ?? {}).filter(
      (node) => node.status === "learning" || node.status === "ready",
    ).length,
);

onMounted(() => {
  if (!dashboardStore.snapshot || dashboardStore.snapshot.theme_id !== themeStore.selectedThemeId) {
    dashboardStore.load("demo-learner", themeStore.selectedThemeId);
  }
});

watch(
  () => themeStore.selectedThemeId,
  async (themeId) => {
    await dashboardStore.load("demo-learner", themeId);
  },
);
</script>

<style scoped>
.hero-panel,
.task-panel,
.panel {
  padding: 24px;
}

.metrics {
  margin-top: 22px;
}

.metric-box {
  padding: 18px;
  background: rgba(255, 255, 255, 0.74);
  border-radius: 18px;
}

.metric-box span {
  display: block;
  color: var(--muted);
  font-size: 13px;
}

.metric-box strong {
  display: block;
  margin-top: 8px;
  font-size: 30px;
  font-family: "Fraunces", "Noto Serif SC", serif;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: start;
  gap: 16px;
  margin-bottom: 18px;
}

.card-header h3 {
  margin: 12px 0 0;
  font-size: 24px;
}

.task-item,
.activity-item {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  padding: 16px 18px;
  background: rgba(255, 255, 255, 0.72);
  border-radius: 18px;
}

.task-item h4,
.activity-item strong {
  margin: 0;
}

.task-item p,
.activity-item p {
  margin: 8px 0 0;
  color: var(--muted);
  line-height: 1.6;
}

.progress-row {
  padding: 16px 18px;
  background: rgba(255, 255, 255, 0.72);
  border-radius: 18px;
}

.progress-copy {
  display: flex;
  justify-content: space-between;
  margin-bottom: 10px;
  gap: 12px;
}
</style>
