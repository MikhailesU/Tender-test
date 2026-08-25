import axios from "axios";

export const api = axios.create({
  baseURL: "/",
  withCredentials: true,
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("tp_access");
  const apiKey = localStorage.getItem("tp_api_key");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  if (apiKey && String(config.url || "").includes("/api/ai/")) {
    config.headers["X-API-Key"] = apiKey;
  }
  return config;
});

let refreshing = null;

api.interceptors.response.use(
  (res) => res,
  async (error) => {
    const status = error.response?.status;
    const original = error.config;
    if (status === 401 && original && !original._retry && !String(original.url).includes("/api/auth/")) {
      original._retry = true;
      try {
        if (!refreshing) {
          refreshing = api.post("/api/auth/refresh").then((r) => {
            localStorage.setItem("tp_access", r.data.access_token);
            return r.data.access_token;
          });
        }
        await refreshing;
        refreshing = null;
        return api(original);
      } catch {
        refreshing = null;
        localStorage.removeItem("tp_access");
        window.location.href = "/login";
      }
    }
    return Promise.reject(error);
  }
);

export function errText(e) {
  const d = e.response?.data?.detail;
  if (typeof d === "string") return d;
  if (e.response?.status === 429) {
    const retry = e.response.data?.retry_after || e.response.headers["retry-after"] || 60;
    return `Слишком много ИИ-запросов (лимит 5/мин). Подождите ${retry} сек.`;
  }
  return e.message || "ошибка запроса";
}

export const money = (n) =>
  n == null
    ? "—"
    : new Intl.NumberFormat("ru-RU", { style: "currency", currency: "RUB", maximumFractionDigits: 0 }).format(n);

export const dt = (s) => (s ? new Date(s).toLocaleString("ru-RU") : "—");
