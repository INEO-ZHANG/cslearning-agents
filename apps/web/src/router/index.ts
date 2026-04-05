import { createRouter, createWebHistory } from "vue-router";

import AppShell from "@/layouts/AppShell.vue";
import DashboardPage from "@/pages/DashboardPage.vue";
import RecommendationPage from "@/pages/RecommendationPage.vue";
import ExercisePage from "@/pages/ExercisePage.vue";
import TutorPage from "@/pages/TutorPage.vue";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: "/",
      component: AppShell,
      children: [
        { path: "", name: "dashboard", component: DashboardPage },
        { path: "recommendations", name: "recommendations", component: RecommendationPage },
        { path: "exercises", name: "exercises", component: ExercisePage },
        { path: "tutor", name: "tutor", component: TutorPage }
      ]
    }
  ]
});

export default router;
