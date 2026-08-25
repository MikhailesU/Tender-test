<template>
  <div>
    <div class="top">
      <h1>Суммаризатор документации</h1>
      <p>Загрузите PDF извещения: модель вернёт сумму, сроки, требования и штрафы.</p>
    </div>
    <div class="card">
      <input type="file" accept="application/pdf" @change="onFile" />
      <p class="muted">Можно взять <a href="/sample-contract.pdf" download>образец извещения</a>. ИИ-запросы идут с API-ключом компании, лимит 5 в минуту.</p>
      <button class="btn gold" :disabled="!file || loading" @click="run">{{ loading ? "Анализируем…" : "Разобрать PDF" }}</button>
      <div v-if="error" class="alert err">{{ error }}</div>
    </div>
    <div v-if="result" class="grid cols-2" style="margin-top:16px">
      <div class="card">
        <div class="muted">Сумма контракта</div>
        <div class="stat">{{ money(result.contract_amount) }}</div>
        <p>{{ result.currency }}</p>
        <h3>Сроки</h3>
        <p>{{ result.deadlines || "—" }}</p>
      </div>
      <div class="card">
        <h3>Выжимка</h3>
        <p>{{ result.raw_summary }}</p>
      </div>
      <div class="card">
        <h3>Требования к исполнителю</h3>
        <ul><li v-for="(x,i) in result.requirements" :key="i">{{ x }}</li></ul>
      </div>
      <div class="card">
        <h3>Штрафы</h3>
        <ul><li v-for="(x,i) in result.penalties" :key="i">{{ x }}</li></ul>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref } from "vue";
import { api, errText, money } from "../api/client";

const file = ref(null);
const loading = ref(false);
const error = ref("");
const result = ref(null);

function onFile(e) {
  file.value = e.target.files?.[0] || null;
}

async function run() {
  error.value = "";
  result.value = null;
  loading.value = true;
  const fd = new FormData();
  fd.append("file", file.value);
  try {
    result.value = (await api.post("/api/ai/summarize", fd)).data;
  } catch (e) {
    error.value = errText(e);
  } finally {
    loading.value = false;
  }
}
</script>
