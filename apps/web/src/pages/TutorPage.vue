<template>
  <section class="glass-card tutor-page fade-in-up">
    <div class="card-header">
      <div>
        <h2 class="section-title">导师问答页</h2>
        <p class="section-subtitle">
          问答会先做问题改写和资料检索，再以流式方式输出回答，并附上引用来源与下一步建议。
        </p>
      </div>
    </div>

    <div class="soft-grid two">
      <div class="ask-panel">
        <el-select
          v-model="selectedNodeId"
          placeholder="可选：绑定知识点"
          clearable
        >
          <el-option
            v-for="item in dashboardStore.snapshot?.roadmap ?? []"
            :key="item.node_id"
            :label="item.title"
            :value="item.node_id"
          />
        </el-select>

        <el-input
          v-model="question"
          type="textarea"
          :rows="8"
          placeholder="例如：为什么 for 循环里常常会配合 range 使用？"
        />

        <el-button
          type="primary"
          size="large"
          round
          :loading="tutorStore.loading"
          @click="handleAsk"
        >
          开始答疑
        </el-button>

        <el-alert
          v-if="tutorStore.error"
          :title="tutorStore.error"
          type="error"
          show-icon
          :closable="false"
        />
      </div>

      <div class="answer-panel">
        <article class="stream-card">
          <h3>流式过程</h3>
          <p
            v-for="message in tutorStore.status"
            :key="message"
            class="status-line"
          >
            {{ message }}
          </p>
          <div
            v-for="chunk in tutorStore.chunks"
            :key="chunk"
            class="chunk-block"
          >
            {{ chunk }}
          </div>
        </article>

        <article v-if="tutorStore.finalAnswer" class="final-card">
          <div class="final-topline">
            <div>
              <span class="metric-pill">最终答复</span>
              <h3>
                置信度
                {{ Math.round(tutorStore.finalAnswer.confidence * 100) }}%
              </h3>
            </div>
            <el-tag type="success" effect="plain">已生成学习建议</el-tag>
          </div>
          <div class="next-step-card">
            <strong>下一步建议</strong>
            <p>{{ tutorStore.finalAnswer.suggested_next_step }}</p>
          </div>
          <div class="citation-list">
            <a
              v-for="citation in tutorStore.finalAnswer.citations"
              :key="citation.resource_id"
              class="citation-item"
              :href="citation.url"
              target="_blank"
              rel="noreferrer"
            >
              <strong>{{ citation.title }}</strong>
              <span>{{ citation.snippet }}</span>
            </a>
          </div>
        </article>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import type { KnowledgeNodeId } from "@cslearning/shared-types";

import { useDashboardStore } from "@/stores/dashboard";
import { useThemeStore } from "@/stores/theme";
import { useTutorStore } from "@/stores/tutor";

const dashboardStore = useDashboardStore();
const themeStore = useThemeStore();
const tutorStore = useTutorStore();
const selectedNodeId = ref<KnowledgeNodeId | undefined>(undefined);
const question = ref("为什么函数能帮助我们减少重复代码？");

async function handleAsk() {
  await tutorStore.ask(
    question.value,
    selectedNodeId.value,
    "demo-learner",
    themeStore.selectedThemeId,
  );
  await dashboardStore.load("demo-learner", themeStore.selectedThemeId);
}

onMounted(() => {
  if (
    !dashboardStore.snapshot ||
    dashboardStore.snapshot.theme_id !== themeStore.selectedThemeId
  ) {
    dashboardStore.load("demo-learner", themeStore.selectedThemeId);
  }
});

watch(
  () => themeStore.selectedThemeId,
  async (themeId) => {
    selectedNodeId.value = undefined;
    tutorStore.status = [];
    tutorStore.chunks = [];
    tutorStore.finalAnswer = null;
    await dashboardStore.load("demo-learner", themeId);
  },
);
</script>

<style scoped>
.tutor-page {
  padding: 24px;
}

.card-header {
  margin-bottom: 22px;
}

.ask-panel,
.stream-card,
.final-card {
  display: grid;
  gap: 16px;
  padding: 20px;
  border-radius: 20px;
  background: rgba(255, 255, 255, 0.75);
}

.answer-panel {
  display: grid;
  gap: 18px;
}

.status-line {
  color: var(--brand);
  font-weight: 600;
}

.chunk-block,
.citation-item {
  padding: 14px 16px;
  border-radius: 16px;
  background: rgba(15, 118, 110, 0.06);
  color: var(--text);
  line-height: 1.7;
}

.final-topline {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: flex-start;
}

.final-answer {
  white-space: pre-line;
  line-height: 1.8;
  margin: 0;
}

.next-step-card {
  display: grid;
  gap: 8px;
  padding: 16px 18px;
  border-radius: 18px;
  background: rgba(192, 132, 26, 0.08);
  border: 1px solid rgba(192, 132, 26, 0.16);
}

.next-step-card p {
  margin: 0;
  color: var(--text);
  line-height: 1.7;
}

.citation-list {
  display: grid;
  gap: 12px;
}

.citation-item {
  display: grid;
  gap: 6px;
}

.citation-item span {
  color: var(--muted);
}
</style>
