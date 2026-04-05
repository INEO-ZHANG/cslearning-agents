import { computed, ref } from "vue";
import { defineStore } from "pinia";
import type { LearnerSnapshot } from "@cslearning/shared-types";

import type { ThemeId } from "@cslearning/shared-types";

import { fetchDashboard } from "@/api/client";

export const useDashboardStore = defineStore("dashboard", () => {
  const snapshot = ref<LearnerSnapshot | null>(null);
  const loading = ref(false);
  const error = ref<string | null>(null);

  const focusNodes = computed(() =>
    snapshot.value
      ? Object.values(snapshot.value.mastery_map)
          .filter((node) => node.status === "learning" || node.status === "ready")
          .sort((a, b) => a.mastery_score - b.mastery_score)
      : []
  );

  async function load(learnerId = "demo-learner", themeId: ThemeId = "python_foundations") {
    loading.value = true;
    error.value = null;
    try {
      snapshot.value = await fetchDashboard(learnerId, themeId);
    } catch (err) {
      error.value = err instanceof Error ? err.message : "加载仪表盘失败";
    } finally {
      loading.value = false;
    }
  }

  return {
    snapshot,
    loading,
    error,
    focusNodes,
    load
  };
});
