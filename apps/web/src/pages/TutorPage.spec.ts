import { mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import type { LearnerSnapshot } from "@cslearning/shared-types";

import TutorPage from "./TutorPage.vue";
import { useDashboardStore } from "@/stores/dashboard";
import { useTutorStore } from "@/stores/tutor";


describe("TutorPage", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
  });

  it("shows streamed tutor chunks and final citations", () => {
    const pinia = createPinia();
    setActivePinia(pinia);
    const dashboardStore = useDashboardStore();
    dashboardStore.load = vi.fn();
    dashboardStore.snapshot = {
      learner_id: "demo-learner",
      theme_id: "python_foundations",
      theme_title: "Python 基础",
      goals: [],
      mastery_map: {} as LearnerSnapshot["mastery_map"],
      roadmap: [
        {
          node_id: "functions",
          title: "函数",
          prerequisite_titles: [],
          status: "available"
        }
      ],
      today_tasks: [],
      recent_activity: []
    };
    const tutorStore = useTutorStore();
    tutorStore.status = ["正在检索资料"];
    tutorStore.chunks = ["先看输入和输出。"];
    tutorStore.finalAnswer = {
      learner_id: "demo-learner",
      theme_id: "python_foundations",
      node_id: "functions",
      answer: "函数能减少重复代码。",
      citations: [
        {
          resource_id: "res-1",
          title: "函数拆解与参数传递笔记",
          snippet: "函数能把重复逻辑抽象起来。",
          url: "https://example.com"
        }
      ],
      confidence: 0.8,
      suggested_next_step: "继续做练习"
    };

    const wrapper = mount(TutorPage, {
      global: {
        plugins: [pinia],
        stubs: {
          ElButton: true,
          ElInput: true,
          ElSelect: true,
          ElOption: true,
          ElTag: true,
          ElAlert: true
        }
      }
    });

    expect(wrapper.text()).toContain("正在检索资料");
    expect(wrapper.text()).toContain("函数能减少重复代码");
    expect(wrapper.text()).toContain("下一步建议");
    expect(wrapper.text()).toContain("继续做练习");
    expect(wrapper.text()).toContain("函数拆解与参数传递笔记");
  });
});
