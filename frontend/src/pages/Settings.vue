<template>
  <div>
    <div class="top">
      <h1>Настройки</h1>
      <p>Профиль компании и API-ключ для ИИ-шлюза (не более 5 запросов в минуту).</p>
    </div>
    <div v-if="error" class="alert err">{{ error }}</div>
    <div class="grid cols-2">
      <div class="card">
        <h3>Профиль</h3>
        <p v-if="me">{{ me.user.full_name }} · {{ me.user.email }}</p>
        <p class="muted" v-if="me">{{ me.user.company_name }} · ИНН {{ me.user.inn }} · роль {{ me.user.role }}</p>
        <p v-if="me">Текущий ключ: <code>{{ me.api_key ? me.api_key.key_prefix + "…" : "нет" }}</code></p>
        <p class="muted">Лимит шлюза: {{ me?.rate_limit?.limit }} запросов / {{ me?.rate_limit?.window_sec }} сек.</p>
      </div>
      <div class="card">
        <h3>API-ключ</h3>
        <p class="muted">Ключ нужен для /api/ai/*. После ротации старый сразу отключается.</p>
        <p v-if="auth.apiKey">В браузере сохранён ключ: <code>{{ auth.apiKey.slice(0, 16) }}…</code></p>
        <button class="btn" @click="rotate">Выпустить новый ключ</button>
        <div v-if="fresh" class="alert ok" style="margin-top:12px">
          Сохраните ключ — он больше не покажется:<br />
          <code>{{ fresh }}</code>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from "vue";
import { api, errText } from "../api/client";
import { useAuth } from "../stores/auth";

const auth = useAuth();
const me = ref(null);
const error = ref("");
const fresh = ref("");

onMounted(async () => {
  try {
    me.value = (await api.get("/api/v1/settings/me")).data;
  } catch (e) {
    error.value = errText(e);
  }
});

async function rotate() {
  error.value = "";
  try {
    const { data } = await api.post("/api/v1/settings/api-key/rotate");
    fresh.value = data.api_key;
    auth.setApiKey(data.api_key);
    me.value = (await api.get("/api/v1/settings/me")).data;
  } catch (e) {
    error.value = errText(e);
  }
}
</script>
