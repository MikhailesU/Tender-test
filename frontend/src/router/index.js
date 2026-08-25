import { createRouter, createWebHistory } from "vue-router";
import { useAuth } from "../stores/auth";

const routes = [
  { path: "/login", component: () => import("../pages/Login.vue"), meta: { public: true } },
  {
    path: "/",
    component: () => import("../layouts/AppLayout.vue"),
    children: [
      { path: "", name: "dashboard", component: () => import("../pages/Dashboard.vue") },
      { path: "tenders", name: "tenders", component: () => import("../pages/Tenders.vue") },
      { path: "tenders/:id", name: "tender", component: () => import("../pages/TenderDetail.vue") },
      { path: "companies", name: "companies", component: () => import("../pages/Companies.vue") },
      { path: "summarize", name: "summarize", component: () => import("../pages/Summarize.vue") },
      { path: "classify", name: "classify", component: () => import("../pages/Classify.vue") },
      { path: "knowledge", name: "knowledge", component: () => import("../pages/Knowledge.vue") },
      { path: "parser", name: "parser", component: () => import("../pages/Parser.vue") },
      { path: "settings", name: "settings", component: () => import("../pages/Settings.vue") },
    ],
  },
];

const router = createRouter({
  history: createWebHistory(),
  routes,
});

router.beforeEach(async (to) => {
  const auth = useAuth();
  if (to.meta.public) return true;
  if (!auth.accessToken) {
    await auth.tryRefresh();
  }
  if (!auth.accessToken) {
    return { path: "/login", query: { next: to.fullPath } };
  }
  return true;
});

export default router;
