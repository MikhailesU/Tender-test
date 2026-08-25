import { defineStore } from "pinia";
import { api } from "../api/client";

export const useAuth = defineStore("auth", {
  state: () => ({
    accessToken: localStorage.getItem("tp_access") || "",
    user: JSON.parse(localStorage.getItem("tp_user") || "null"),
    apiKey: localStorage.getItem("tp_api_key") || "",
  }),
  actions: {
    persist() {
      if (this.accessToken) localStorage.setItem("tp_access", this.accessToken);
      else localStorage.removeItem("tp_access");
      if (this.user) localStorage.setItem("tp_user", JSON.stringify(this.user));
      else localStorage.removeItem("tp_user");
      if (this.apiKey) localStorage.setItem("tp_api_key", this.apiKey);
      else localStorage.removeItem("tp_api_key");
    },
    async login(email, password) {
      const { data } = await api.post("/api/auth/login", { email, password });
      this.accessToken = data.access_token;
      this.user = data.user;
      this.persist();
      await this.loadDemoKey();
    },
    async loadDemoKey() {
      if (this.apiKey) return;
      try {
        const { data } = await api.get("/api/v1/settings/demo-key");
        if (data.demo_key) {
          this.apiKey = data.demo_key;
          this.persist();
        }
      } catch {
        /* ignore */
      }
    },
    async tryRefresh() {
      try {
        const { data } = await api.post("/api/auth/refresh");
        this.accessToken = data.access_token;
        if (!this.user) {
          const me = await api.get("/api/auth/me");
          this.user = me.data;
        }
        this.persist();
        await this.loadDemoKey();
        return true;
      } catch {
        this.logoutLocal();
        return false;
      }
    },
    async logout() {
      try {
        await api.post("/api/auth/logout");
      } finally {
        this.logoutLocal();
      }
    },
    logoutLocal() {
      this.accessToken = "";
      this.user = null;
      this.persist();
    },
    setApiKey(key) {
      this.apiKey = key;
      this.persist();
    },
  },
});
