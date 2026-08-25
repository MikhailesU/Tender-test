<template>
  <div>
    <div class="top">
      <h1>Парсер витрины</h1>
      <p>Асинхронный обход демо-площадки (Playwright), задержки и скачивание вложений.</p>
    </div>
    <div class="card">
      <button class="btn gold" :disabled="running" @click="run">{{ running ? "Идёт обход…" : "Запустить парсер" }}</button>
      <p class="muted">Источник: внутренний demo-portal, не ЕИС. Несколько контекстов браузера, паузы 0.8–2.5 с.</p>
      <div v-if="error" class="alert err">{{ error }}</div>
    </div>
    <div class="grid cols-2" style="margin-top:16px">
      <div class="card">
        <h3>Задачи</h3>
        <table>
          <tr v-for="j in jobs" :key="j.id">
            <td>#{{ j.id }}</td>
            <td>{{ j.status }}</td>
            <td>{{ j.items_found }} шт.</td>
            <td class="muted">{{ j.error }}</td>
          </tr>
        </table>
      </div>
      <div class="card">
        <h3>Собранные закупки</h3>
        <table>
          <tr v-for="i in items" :key="i.id">
            <td>{{ i.external_id }}</td>
            <td>{{ i.title }}</td>
            <td>{{ i.customer }}</td>
            <td>{{ i.files }} файл.</td>
          </tr>
        </table>
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, onUnmounted, ref } from "vue";
import { api, errText } from "../api/client";

const jobs = ref([]);
const items = ref([]);
const error = ref("");
const running = ref(false);
let timer = null;

async function load() {
  const { data } = await api.get("/api/v1/scraper/jobs");
  jobs.value = data.jobs;
  items.value = data.items;
  running.value = data.running_job_id != null;
}

async function run() {
  error.value = "";
  try {
    await api.post("/api/v1/scraper/run");
    await load();
  } catch (e) {
    error.value = errText(e);
  }
}

onMounted(async () => {
  try { await load(); } catch (e) { error.value = errText(e); }
  timer = setInterval(load, 3000);
});
onUnmounted(() => timer && clearInterval(timer));
</script>
