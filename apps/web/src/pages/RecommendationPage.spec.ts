import { mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";

import RecommendationPage from "./RecommendationPage.vue";
import { useDashboardStore } from "@/stores/dashboard";
import { useRecommendationStore } from "@/stores/recommendation";


describe("RecommendationPage", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
  });

  it("renders discovered web resources separately from the recommendation cards", () => {
    const pinia = createPinia();
    setActivePinia(pinia);

    const dashboardStore = useDashboardStore();
    dashboardStore.load = vi.fn();

    const recommendationStore = useRecommendationStore();
    recommendationStore.bundle = {
      learner_id: "demo-learner",
      theme_id: "python_foundations",
      target_nodes: ["functions", "collections"],
      items: [
        {
          id: "res-1",
          node_id: "functions",
          title: "函数拆解与参数传递笔记",
          url: "https://example.com/functions",
          type: "note",
          reason: "先巩固函数的输入、处理和输出。",
          estimated_minutes: 16
        }
      ],
      discovered_resource_count: 2,
      discovered_resource_titles: ["Python 函数最佳实践", "列表与字典入门教程"],
      discovery_message: "已为 函数, 集合 补充 2 条联网资源，后续推荐和答疑会继续复用这些资料。",
      next_action: "先完成 1 个推荐资源，再生成一组对应练习题巩固。",
      generated_at: "2026-04-04T10:00:00Z"
    };

    const wrapper = mount(RecommendationPage, {
      global: {
        plugins: [pinia],
        stubs: {
          ElButton: true,
          ElAlert: true,
          ElTag: {
            template: "<span><slot /></span>"
          }
        }
      }
    });

    expect(wrapper.text()).toContain("本次联网新发现 2 条资源");
    expect(wrapper.text()).toContain("后续推荐和答疑会继续复用这些资料");
    expect(wrapper.text()).toContain("Python 函数最佳实践");
    expect(wrapper.text()).toContain("列表与字典入门教程");
    expect(wrapper.text()).toContain("函数拆解与参数传递笔记");
  });
});
