<template>
  <section class="glass-card recommendation-page fade-in-up">
    <div class="card-header">
      <div>
        <h2 class="section-title">根据学习进度推荐学习资源</h2>
        <p class="section-subtitle">
          推荐逻辑会优先挑选前置条件已满足、掌握度偏低的知识点，并给出匹配资源与推荐理由。
        </p>
      </div>
      <el-button
        type="primary"
        size="large"
        round
        :loading="recommendationStore.loading"
        @click="handleGenerate"
      >
        生成推荐
      </el-button>
    </div>

    <el-alert
      v-if="recommendationStore.error"
      :title="recommendationStore.error"
      type="error"
      show-icon
      :closable="false"
    />

    <div v-if="recommendationStore.bundle" class="bundle-meta">
      <el-tag
        v-for="nodeId in recommendationStore.bundle.target_nodes"
        :key="nodeId"
        round
        type="success"
        effect="plain"
      >
        聚焦 {{ nodeMap[nodeId] }}
      </el-tag>
      <p>{{ recommendationStore.bundle.next_action }}</p>
    </div>

    <section v-if="recommendationStore.bundle" class="discovery-panel">
      <div class="discovery-header">
        <div>
          <span class="metric-pill discovery-pill">Web Discovery</span>
          <h3>
            {{
              recommendationStore.bundle.discovered_resource_count
                ? `本次联网新发现 ${recommendationStore.bundle.discovered_resource_count} 条资源`
                : "本次没有发现新的联网资源"
            }}
          </h3>
        </div>
        <el-tag
          :type="
            recommendationStore.bundle.discovered_resource_count
              ? 'success'
              : 'info'
          "
          effect="plain"
          round
        >
          {{
            recommendationStore.bundle.discovered_resource_count
              ? "已补充资料库"
              : "继续使用已有资料库"
          }}
        </el-tag>
      </div>
      <p class="discovery-copy">
        {{ recommendationStore.bundle.discovery_message }}
      </p>
      <div
        v-if="recommendationStore.bundle.discovered_resource_titles.length"
        class="discovery-tags"
      >
        <el-tag
          v-for="title in recommendationStore.bundle.discovered_resource_titles"
          :key="title"
          type="warning"
          effect="light"
          round
        >
          {{ title }}
        </el-tag>
      </div>
    </section>

    <div class="soft-grid two">
      <article
        v-for="item in recommendationStore.bundle?.items ?? []"
        :key="item.id"
        class="resource-card"
      >
        <div class="resource-topline">
          <el-tag type="warning" effect="plain">{{ item.type }}</el-tag>
          <span>{{ item.estimated_minutes }} 分钟</span>
        </div>
        <h3>{{ item.title }}</h3>
        <p>{{ item.reason }}</p>
        <div class="resource-footer">
          <span>知识点：{{ nodeMap[item.node_id] }}</span>
          <a :href="item.url" target="_blank" rel="noreferrer">查看资源</a>
        </div>
      </article>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, watch } from "vue";
import { KNOWLEDGE_NODES } from "@cslearning/shared-types";

import { useDashboardStore } from "@/stores/dashboard";
import { useRecommendationStore } from "@/stores/recommendation";
import { useThemeStore } from "@/stores/theme";

const recommendationStore = useRecommendationStore();
const dashboardStore = useDashboardStore();
const themeStore = useThemeStore();
const nodeMap = Object.fromEntries(
  KNOWLEDGE_NODES.map((node) => [node.id, node.title]),
);

async function handleGenerate() {
  await recommendationStore.generate("demo-learner", themeStore.selectedThemeId);
  await dashboardStore.load("demo-learner", themeStore.selectedThemeId);
}

onMounted(() => {
  if (!dashboardStore.snapshot || dashboardStore.snapshot.theme_id !== themeStore.selectedThemeId) {
    dashboardStore.load("demo-learner", themeStore.selectedThemeId);
  }
});

watch(
  () => themeStore.selectedThemeId,
  async () => {
    recommendationStore.bundle = null;
  },
);
</script>

<style scoped>
.recommendation-page {
  padding: 24px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  gap: 20px;
  align-items: flex-start;
  margin-bottom: 24px;
}

.bundle-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  margin-bottom: 20px;
}

.bundle-meta p {
  margin: 0;
  color: var(--muted);
}

.discovery-panel {
  margin-bottom: 24px;
  padding: 18px 20px;
  border-radius: 22px;
  background:
    radial-gradient(
      circle at top left,
      rgba(232, 145, 28, 0.16),
      transparent 40%
    ),
    rgba(255, 248, 236, 0.92);
  border: 1px solid rgba(232, 145, 28, 0.18);
}

.discovery-header {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: flex-start;
}

.discovery-pill {
  background: rgba(255, 152, 55, 0.16);
}

.discovery-header h3 {
  margin: 10px 0 8px;
}

.discovery-copy {
  margin: 0 0 14px;
  color: var(--muted);
  line-height: 1.6;
}

.discovery-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.resource-card {
  padding: 20px;
  border-radius: 20px;
  background: rgba(255, 255, 255, 0.75);
  border: 1px solid rgba(102, 78, 51, 0.1);
}

.resource-topline,
.resource-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}

.resource-card h3 {
  margin: 16px 0 8px;
}

.resource-card p {
  margin: 0 0 16px;
  line-height: 1.7;
  color: var(--muted);
}

.resource-footer a {
  color: var(--brand);
  font-weight: 700;
}

@media (max-width: 960px) {
  .card-header {
    flex-direction: column;
  }

  .discovery-header {
    flex-direction: column;
  }
}
</style>
