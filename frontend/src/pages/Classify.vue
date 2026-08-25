<template>
  <div>
    <div class="top">
      <h1>Классификатор ТЗ</h1>
      <p>Локальная нейросеть PyTorch: веб, мобильное, дизайн, аналитика, маркетинг.</p>
    </div>
    <div class="card">
      <textarea v-model="text" rows="8" placeholder="Вставьте текст технического задания…"></textarea>
      <button class="btn gold" style="margin-top:10px" :disabled="loading" @click="run">{{ loading ? "Классифицируем…" : "Определить категорию" }}</button>
      <div v-if="error" class="alert err">{{ error }}</div>
    </div>
    <div v-if="result" class="card" style="margin-top:16px">
      <h3>{{ result.label_ru }}</h3>
      <div v-for="(v, k) in result.scores" :key="k" style="margin:8px 0">
        <div style="display:flex;justify-content:space-between"><span>{{ k }}</span><span>{{ (v*100).toFixed(1) }}%</span></div>
        <div style="height:8px;background:#ece6da;border-radius:99px;overflow:hidden">
          <div :style="{width: (v*100)+'%', height:'100%', background:'var(--gold)'}"></div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref } from "vue";
import { api, errText } from "../api/client";

const text = ref("Требуется разработать корпоративный портал на стеке Vue + FastAPI. Нужны личный кабинет, роли пользователей, интеграция с ЕИС, адаптивная вёрстка и SSL.");
const loading = ref(false);
const error = ref("");
const result = ref(null);

async function run() {
  error.value = "";
  loading.value = true;
  try {
    result.value = (await api.post("/api/ai/classify", { text: text.value })).data;
  } catch (e) {
    error.value = errText(e);
  } finally {
    loading.value = false;
  }
}
</script>
