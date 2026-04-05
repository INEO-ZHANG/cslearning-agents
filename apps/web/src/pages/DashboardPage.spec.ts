import { mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import type { LearnerSnapshot, MasteryProgress } from "@cslearning/shared-types";
import { KNOWLEDGE_NODES } from "@cslearning/shared-types";

import DashboardPage from "./DashboardPage.vue";
import { useDashboardStore } from "@/stores/dashboard";


describe("DashboardPage", () => {
  const themeNodes = KNOWLEDGE_NODES.filter((node) => node.theme_id === "python_foundations");
  const masteryMap = Object.fromEntries(
    themeNodes.map((node) => [
      node.id,
      {
        node_id: node.id,
        title: node.title,
        mastery_score: node.id === "loops" ? 0.42 : 0.8,
        confidence: 0.5,
        last_activity_at: null,
        status: node.id === "loops" ? "learning" : "mastered"
      } satisfies MasteryProgress
    ])
  ) as LearnerSnapshot["mastery_map"];

  beforeEach(() => {
    setActivePinia(createPinia());
  });

  it("renders focus nodes from the snapshot", async () => {
    const pinia = createPinia();
    setActivePinia(pinia);
    const store = useDashboardStore();
    store.load = vi.fn();
    store.snapshot = {
      learner_id: "demo-learner",
      theme_id: "python_foundations",
      theme_title: "Python 基础",
      goals: [],
      mastery_map: masteryMap,
      roadmap: [],
      today_tasks: [
        {
          id: "task-1",
          kind: "practice",
          title: "巩固循环",
          target_node_id: "loops",
          estimated_minutes: 20,
          reason: "循环仍需巩固"
        }
      ],
      recent_activity: []
    };

    const wrapper = mount(DashboardPage, {
      global: {
        plugins: [pinia],
        stubs: {
          ElButton: true,
          ElSkeleton: {
            template: "<div><slot /></div>"
          },
          ElAlert: true,
          ElProgress: true,
          ElTag: true
        }
      }
    });

    expect(wrapper.text()).toContain("巩固循环");
    expect(wrapper.text()).toContain("循环");
  });
});
