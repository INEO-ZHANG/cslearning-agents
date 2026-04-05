import { ref } from "vue";
import { defineStore } from "pinia";
import type { KnowledgeNodeId, ThemeId, TutorAnswer } from "@cslearning/shared-types";

import { streamTutorAnswer } from "@/api/client";

export const useTutorStore = defineStore("tutor", () => {
  const status = ref<string[]>([]);
  const chunks = ref<string[]>([]);
  const finalAnswer = ref<TutorAnswer | null>(null);
  const loading = ref(false);
  const error = ref<string | null>(null);

  async function ask(
    question: string,
    nodeId?: KnowledgeNodeId,
    learnerId = "demo-learner",
    themeId: ThemeId = "python_foundations"
  ) {
    loading.value = true;
    error.value = null;
    status.value = [];
    chunks.value = [];
    finalAnswer.value = null;
    try {
      await streamTutorAnswer(
        {
          learner_id: learnerId,
          theme_id: themeId,
          question,
          node_id: nodeId
        },
        {
          onStatus(message) {
            status.value.push(message);
          },
          onChunk(message) {
            chunks.value.push(message);
          },
          onFinal(answer) {
            finalAnswer.value = answer;
          },
          onError(message) {
            error.value = message;
          }
        }
      );
    } catch (err) {
      error.value = err instanceof Error ? err.message : "导师问答失败";
    } finally {
      loading.value = false;
    }
  }

  return {
    status,
    chunks,
    finalAnswer,
    loading,
    error,
    ask
  };
});
