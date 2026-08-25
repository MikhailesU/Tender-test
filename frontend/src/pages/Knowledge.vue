<template>
  <div>
    <div class="top">
      <h1>База знаний</h1>
      <p>Загрузите регламент, затем задайте вопрос — ответ строится по найденным фрагментам.</p>
    </div>
    <div class="grid cols-2">
      <div class="card">
        <h3>Документы</h3>
        <p class="muted">Образец: <a href="/reglament.txt" download>reglament.txt</a></p>
        <input type="file" accept=".txt,.md" @change="onFile" />
        <input class="input" style="margin-top:8px" v-model="title" placeholder="Заголовок (необязательно)" />
        <button class="btn" style="margin-top:8px" :disabled="!file || uploading" @click="upload">{{ uploading ? "Индексируем…" : "Загрузить в FAISS" }}</button>
        <table style="margin-top:12px">
          <tr v-for="d in docs" :key="d.id"><td>{{ d.title }}</td><td class="muted">{{ d.chunk_count }} фрагм.</td></tr>
        </table>
      </div>
      <div class="card">
        <h3>Вопрос</h3>
        <textarea v-model="question" rows="4" placeholder="Как фиксировать смену статуса тендера?"></textarea>
        <button class="btn gold" style="margin-top:8px" :disabled="loading" @click="ask">{{ loading ? "Ищем…" : "Спросить" }}</button>
      </div>
    </div>
    <div v-if="error" class="alert err">{{ error }}</div>
    <div v-if="answer" class="card" style="margin-top:16px">
      <h3>Ответ</h3>
      <p style="white-space:pre-wrap">{{ answer.answer }}</p>
      <h4>Цитата</h4>
      <p class="muted">{{ answer.source_title }}</p>
      <blockquote>{{ answer.source_excerpt }}</blockquote>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from "vue";
import { api, errText } from "../api/client";

const docs = ref([]);
const file = ref(null);
const title = ref("");
const question = ref("Кто имеет право менять статус тендера и что обязательно писать в причине?");
const loading = ref(false);
const uploading = ref(false);
const error = ref("");
const answer = ref(null);

function onFile(e) { file.value = e.target.files?.[0] || null; }

async function load() {
  docs.value = (await api.get("/api/ai/rag/documents")).data.items;
}

onMounted(async () => {
  try { await load(); } catch (e) { error.value = errText(e); }
});

async function upload() {
  error.value = "";
  uploading.value = true;
  const fd = new FormData();
  fd.append("file", file.value);
  fd.append("title", title.value);
  try {
    await api.post("/api/ai/rag/documents", fd);
    await load();
  } catch (e) {
    error.value = errText(e);
  } finally {
    uploading.value = false;
  }
}

async function ask() {
  error.value = "";
  loading.value = true;
  try {
    answer.value = (await api.post("/api/ai/rag/query", { question: question.value })).data;
  } catch (e) {
    error.value = errText(e);
  } finally {
    loading.value = false;
  }
}
</script>
