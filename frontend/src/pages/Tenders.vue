<template>
  <div>
    <div class="top">
      <h1>Тендеры</h1>
      <p>Карточки закупок, фильтр по статусу и создание черновика.</p>
    </div>
    <div class="card" style="margin-bottom:16px">
      <form class="grid cols-2" @submit.prevent="create">
        <input class="input" v-model="form.number" placeholder="Номер, например T-2026-010" required />
        <input class="input" v-model="form.title" placeholder="Название" required />
        <textarea v-model="form.description" placeholder="Краткое описание" rows="2"></textarea>
        <div>
          <button class="btn" :disabled="saving">Создать черновик</button>
        </div>
      </form>
    </div>
    <div style="display:flex;gap:8px;margin-bottom:12px;flex-wrap:wrap">
      <button class="btn ghost" v-for="s in filters" :key="s.v" @click="status=s.v; load()">{{ s.l }}</button>
      <input class="input" style="max-width:240px" v-model="q" placeholder="Поиск…" @keyup.enter="load" />
    </div>
    <div v-if="error" class="alert err">{{ error }}</div>
    <div class="card">
      <table>
        <thead><tr><th>Номер</th><th>Название</th><th>Заказчик</th><th>Статус</th><th>НМЦК</th></tr></thead>
        <tbody>
          <tr v-for="t in items" :key="t.id">
            <td><router-link :to="`/tenders/${t.id}`">{{ t.number }}</router-link></td>
            <td>{{ t.title }}</td>
            <td>{{ t.customer_name }}</td>
            <td><span class="badge" :class="t.status">{{ t.status }}</span></td>
            <td>{{ money(t.nmck_sum) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from "vue";
import { api, errText, money } from "../api/client";

const items = ref([]);
const error = ref("");
const status = ref("");
const q = ref("");
const saving = ref(false);
const filters = [
  { v: "", l: "Все" },
  { v: "draft", l: "Черновик" },
  { v: "active", l: "Активен" },
  { v: "won", l: "Выигран" },
  { v: "lost", l: "Проигран" },
];
const form = reactive({ number: "", title: "", description: "", customer_company_id: 1 });

async function load() {
  error.value = "";
  try {
    const { data } = await api.get("/api/v1/tenders", { params: { status: status.value || undefined, q: q.value || undefined } });
    items.value = data.items;
  } catch (e) {
    error.value = errText(e);
  }
}

async function create() {
  saving.value = true;
  try {
    await api.post("/api/v1/tenders", form);
    form.number = "";
    form.title = "";
    form.description = "";
    await load();
  } catch (e) {
    error.value = errText(e);
  } finally {
    saving.value = false;
  }
}

onMounted(load);
</script>
