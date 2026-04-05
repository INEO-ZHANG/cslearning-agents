import { defineComponent, nextTick } from "vue";
import { mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import type { LearnerSnapshot, MasteryProgress } from "@cslearning/shared-types";
import { KNOWLEDGE_NODES } from "@cslearning/shared-types";

import ExercisePage from "./ExercisePage.vue";
import { useDashboardStore } from "@/stores/dashboard";
import { useExerciseStore } from "@/stores/exercise";


describe("ExercisePage", () => {
  const themeNodes = KNOWLEDGE_NODES.filter((node) => node.theme_id === "python_foundations");
  const makeSnapshot = (overrides: Partial<Record<string, Partial<MasteryProgress>>> = {}) =>
    ({
      learner_id: "demo-learner",
      theme_id: "python_foundations",
      theme_title: "Python 基础",
      goals: [],
      mastery_map: Object.fromEntries(
        themeNodes.map((node) => [
          node.id,
          {
            node_id: node.id,
            title: node.title,
            mastery_score: node.id === "loops" ? 0.22 : node.id === "functions" ? 0.31 : 0.82,
            confidence: 0.5,
            last_activity_at: null,
            status: node.id === "loops" || node.id === "functions" ? "learning" : "mastered",
            ...(overrides[node.id] ?? {})
          }
        ])
      ) as LearnerSnapshot["mastery_map"],
      roadmap: [],
      today_tasks: [],
      recent_activity: []
    }) satisfies LearnerSnapshot;

  beforeEach(() => {
    setActivePinia(createPinia());
  });

  it("keeps the selected node visible even after it leaves the focus list", async () => {
    const pinia = createPinia();
    setActivePinia(pinia);

    const dashboardStore = useDashboardStore();
    dashboardStore.load = vi.fn();
    dashboardStore.snapshot = makeSnapshot();

    const exerciseStore = useExerciseStore();
    exerciseStore.create = vi.fn();

    const wrapper = mount(ExercisePage, {
      global: {
        plugins: [pinia],
        stubs: {
          ElSelect: defineComponent({
            props: {
              modelValue: {
                type: String,
                default: ""
              }
            },
            template: `<div class="select-stub"><span class="selected-value">{{ modelValue }}</span><slot /></div>`
          }),
          ElOption: defineComponent({
            props: {
              label: {
                type: String,
                default: ""
              },
              value: {
                type: String,
                default: ""
              }
            },
            template: `<div class="option-stub">{{ label }}|{{ value }}</div>`
          }),
          ElButton: true,
          ElAlert: true,
          ElInput: true,
          ElRadioGroup: true,
          ElRadio: true,
          ElTag: true
        }
      }
    });

    await nextTick();
    expect(wrapper.text()).toContain("循环|loops");

    dashboardStore.snapshot = makeSnapshot({
      loops: { mastery_score: 0.82, status: "mastered" }
    });
    await nextTick();

    expect(wrapper.text()).toContain("循环|loops");
  });
});
