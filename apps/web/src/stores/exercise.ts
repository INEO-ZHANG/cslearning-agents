import { ref } from "vue";
import { defineStore } from "pinia";
import type { ExerciseFeedback, ExercisePack, KnowledgeNodeId, ThemeId } from "@cslearning/shared-types";

import { generateExercise, submitExercise } from "@/api/client";

export const useExerciseStore = defineStore("exercise", () => {
  const currentPack = ref<ExercisePack | null>(null);
  const feedback = ref<ExerciseFeedback | null>(null);
  const loading = ref(false);
  const error = ref<string | null>(null);

  async function create(
    targetNodeId: KnowledgeNodeId,
    learnerId = "demo-learner",
    themeId: ThemeId = "python_foundations"
  ) {
    loading.value = true;
    error.value = null;
    feedback.value = null;
    try {
      currentPack.value = await generateExercise({
        learner_id: learnerId,
        theme_id: themeId,
        target_node_id: targetNodeId
      });
    } catch (err) {
      error.value = err instanceof Error ? err.message : "生成练习失败";
    } finally {
      loading.value = false;
    }
  }

  async function submit(
    answers: Record<string, string>,
    learnerId = "demo-learner",
    themeId: ThemeId = "python_foundations"
  ) {
    if (!currentPack.value) {
      return;
    }
    loading.value = true;
    error.value = null;
    try {
      feedback.value = await submitExercise(currentPack.value.id, {
        learner_id: learnerId,
        theme_id: themeId,
        answers
      });
    } catch (err) {
      error.value = err instanceof Error ? err.message : "提交练习失败";
    } finally {
      loading.value = false;
    }
  }

  return {
    currentPack,
    feedback,
    loading,
    error,
    create,
    submit
  };
});
