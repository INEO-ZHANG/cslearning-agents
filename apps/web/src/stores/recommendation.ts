import { ref } from "vue";
import { defineStore } from "pinia";
import type { RecommendationBundle, ThemeId } from "@cslearning/shared-types";

import { generateRecommendations } from "@/api/client";

export const useRecommendationStore = defineStore("recommendations", () => {
  const bundle = ref<RecommendationBundle | null>(null);
  const loading = ref(false);
  const error = ref<string | null>(null);

  async function generate(learnerId = "demo-learner", themeId: ThemeId = "python_foundations") {
    loading.value = true;
    error.value = null;
    try {
      bundle.value = await generateRecommendations({ learner_id: learnerId, theme_id: themeId });
    } catch (err) {
      error.value = err instanceof Error ? err.message : "生成推荐失败";
    } finally {
      loading.value = false;
    }
  }

  return {
    bundle,
    loading,
    error,
    generate
  };
});
