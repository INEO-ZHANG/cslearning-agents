<template>
  <section class="glass-card exercise-page fade-in-up">
    <div class="card-header">
      <div>
        <h2 class="section-title">练习工作台</h2>
        <p class="section-subtitle">
          选择一个当前知识点，系统会生成 3
          题练习，并在提交后同步更新掌握度与推荐资源。
        </p>
      </div>
      <div class="actions">
        <el-select
          v-model="selectedNodeId"
          placeholder="选择知识点"
          size="large"
        >
          <el-option
            v-for="item in availableNodes"
            :key="item.node_id"
            :label="item.title"
            :value="item.node_id"
          />
        </el-select>
        <el-button
          type="primary"
          size="large"
          round
          :loading="exerciseStore.loading"
          @click="handleGenerate"
        >
          生成练习
        </el-button>
      </div>
    </div>

    <el-alert
      v-if="exerciseStore.error"
      :title="exerciseStore.error"
      type="error"
      show-icon
      :closable="false"
    />

    <div v-if="exerciseStore.currentPack" class="soft-grid">
      <article class="pack-overview">
        <div>
          <strong>{{ exerciseStore.currentPack.node_title }}</strong>
          <p>
            难度：{{ difficultyLabel[exerciseStore.currentPack.difficulty] }}
          </p>
        </div>
        <el-tag type="success" effect="plain"
          >{{ exerciseStore.currentPack.questions.length }} 题</el-tag
        >
      </article>

      <article
        v-for="question in exerciseStore.currentPack.questions"
        :key="question.id"
        class="question-card"
      >
        <div class="question-head">
          <span class="metric-pill">{{ question.type }}</span>
          <strong>{{ question.prompt }}</strong>
        </div>

        <el-radio-group
          v-if="question.options"
          v-model="answers[question.id]"
          class="option-group"
        >
          <el-radio
            v-for="option in question.options"
            :key="option"
            :label="option"
            >{{ option }}</el-radio
          >
        </el-radio-group>

        <el-input
          v-else
          v-model="answers[question.id]"
          type="textarea"
          :rows="4"
          :placeholder="question.hint"
        />
      </article>

      <div class="submit-row">
        <el-button
          type="primary"
          size="large"
          round
          :loading="exerciseStore.loading"
          @click="handleSubmit"
        >
          提交答案并更新掌握度
        </el-button>
      </div>

      <article v-if="exerciseStore.feedback" class="feedback-card">
        <div class="feedback-topline">
          <div>
            <span class="metric-pill">AI 点评</span>
            <h3>
              当前结果：{{ feedbackLabel[exerciseStore.feedback.score_band] }}
            </h3>
          </div>
          <span
            >掌握度更新到
            {{
              Math.round(
                exerciseStore.feedback.updated_mastery.mastery_score * 100,
              )
            }}%</span
          >
        </div>
        <div class="soft-grid two">
          <div>
            <h4>做得好的地方</h4>
            <ul>
              <li
                v-for="strength in exerciseStore.feedback.strengths"
                :key="strength"
              >
                {{ strength }}
              </li>
            </ul>
          </div>
          <div>
            <h4>可以继续补强</h4>
            <ul>
              <li
                v-for="mistake in exerciseStore.feedback.mistakes"
                :key="mistake"
              >
                {{ mistake }}
              </li>
            </ul>
          </div>
        </div>
      </article>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import type { KnowledgeNodeId } from "@cslearning/shared-types";
import { KNOWLEDGE_NODES } from "@cslearning/shared-types";

import { useDashboardStore } from "@/stores/dashboard";
import { useExerciseStore } from "@/stores/exercise";
import { useThemeStore } from "@/stores/theme";

const dashboardStore = useDashboardStore();
const exerciseStore = useExerciseStore();
const themeStore = useThemeStore();
const selectedNodeId = ref<KnowledgeNodeId>("loops");
const answers = ref<Record<string, string>>({});

const difficultyLabel = {
  easy: "入门",
  medium: "进阶",
  hard: "挑战",
};

const feedbackLabel = {
  needs_support: "已经起步了",
  developing: "已经抓住部分要点",
  proficient: "理解比较稳了",
};

const nodeTitleMap = Object.fromEntries(
  KNOWLEDGE_NODES.map((node) => [node.id, node.title]),
) as Record<KnowledgeNodeId, string>;

const availableNodes = computed(() => {
  const focusNodes = [...dashboardStore.focusNodes];
  const selectedNode =
    dashboardStore.snapshot?.mastery_map[selectedNodeId.value];

  if (!selectedNode) {
    return focusNodes;
  }

  if (focusNodes.some((node) => node.node_id === selectedNode.node_id)) {
    return focusNodes;
  }

  return [
    {
      ...selectedNode,
      title: selectedNode.title || nodeTitleMap[selectedNode.node_id],
    },
    ...focusNodes,
  ];
});

watch(
  () => exerciseStore.currentPack,
  (pack) => {
    if (!pack) {
      return;
    }
    answers.value = Object.fromEntries(
      pack.questions.map((question) => [question.id, ""]),
    );
  },
  { immediate: true },
);

async function handleGenerate() {
  await exerciseStore.create(selectedNodeId.value, "demo-learner", themeStore.selectedThemeId);
}

async function handleSubmit() {
  await exerciseStore.submit(answers.value, "demo-learner", themeStore.selectedThemeId);
  await dashboardStore.load("demo-learner", themeStore.selectedThemeId);
}

onMounted(async () => {
  if (!dashboardStore.snapshot || dashboardStore.snapshot.theme_id !== themeStore.selectedThemeId) {
    await dashboardStore.load("demo-learner", themeStore.selectedThemeId);
  }
  if (dashboardStore.focusNodes.length > 0) {
    selectedNodeId.value = dashboardStore.focusNodes[0].node_id;
  }
});

watch(
  () => themeStore.selectedThemeId,
  async (themeId) => {
    exerciseStore.currentPack = null;
    exerciseStore.feedback = null;
    await dashboardStore.load("demo-learner", themeId);
    if (dashboardStore.focusNodes.length > 0) {
      selectedNodeId.value = dashboardStore.focusNodes[0].node_id;
    }
  },
);
</script>

<style scoped>
.exercise-page {
  padding: 24px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 20px;
  margin-bottom: 24px;
}

.actions {
  display: flex;
  gap: 12px;
}

.actions :deep(.el-select) {
  min-width: 240px;
}

.pack-overview,
.question-card,
.feedback-card {
  padding: 20px;
  border-radius: 20px;
  background: rgba(255, 255, 255, 0.75);
}

.pack-overview,
.feedback-topline {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
}

.pack-overview p,
.feedback-card li {
  color: var(--muted);
}

.question-head {
  display: grid;
  gap: 14px;
  margin-bottom: 16px;
}

.option-group {
  display: grid;
  gap: 10px;
}

.submit-row {
  display: flex;
  justify-content: flex-end;
}

ul {
  padding-left: 18px;
}

@media (max-width: 960px) {
  .card-header,
  .actions {
    flex-direction: column;
    width: 100%;
  }
}
</style>
