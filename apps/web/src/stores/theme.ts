import { computed, ref, watch } from "vue";
import { defineStore } from "pinia";
import type { ThemeId } from "@cslearning/shared-types";
import { DEFAULT_THEME_ID, LEARNING_THEMES } from "@cslearning/shared-types";


const STORAGE_KEY = "cslearning:selected-theme";


export const useThemeStore = defineStore("theme", () => {
  const selectedThemeId = ref<ThemeId>(
    (localStorage.getItem(STORAGE_KEY) as ThemeId | null) ?? DEFAULT_THEME_ID,
  );

  const themes = LEARNING_THEMES;
  const selectedTheme = computed(
    () => themes.find((theme) => theme.id === selectedThemeId.value) ?? themes[0],
  );

  function setTheme(themeId: ThemeId) {
    selectedThemeId.value = themeId;
  }

  watch(
    selectedThemeId,
    (themeId) => {
      localStorage.setItem(STORAGE_KEY, themeId);
    },
    { immediate: true },
  );

  return {
    themes,
    selectedThemeId,
    selectedTheme,
    setTheme,
  };
});
