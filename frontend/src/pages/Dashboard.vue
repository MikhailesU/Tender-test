<template>
  <div>
    <div class="top">
      <h1>Сводка площадки</h1>
      <p>Статусы тендеров, топ исполнителей за 30 дней и лента изменений.</p>
    </div>
    <div v-if="error" class="alert err">{{ error }}</div>
    <div class="grid cols-4">
      <div class="card" v-for="s in stats" :key="s.key">
        <div class="muted">{{ s.label }}</div>
        <div class="stat">{{ data.counts?.[s.key] ?? "—" }}</div>
      </div>
    </div>
    <div class="grid cols-2" style="margin-top:16px">
      <div class="card">
        <h3>Топ-3 компании по выигранным тендерам</h3>
        <table>
          <thead><tr><th>Компания</th><th>Тендеров</th><th>Сумма</th></tr></thead>
          <tbody>
            <tr v-for="c in data.top_companies" :key="c.id">
              <td>{{ c.name }}<div class="muted">ИНН {{ c.inn }}</div></td>
              <td>{{ c.won_tenders }}</td>
              <td>{{ money(c.won_amount) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="card">
        <h3>Конкурентность лотов</h3>
        <table>
          <thead><tr><th>Лот</th><th>Ставок</th><th>Мин. / НМЦК</th></tr></thead>
          <tbody>
            <tr v-for="l in data.lot_competition" :key="l.lot_id">
              <td>{{ l.tender_number }} · {{ l.lot_name }}</td>
              <td>{{ l.bids_count }}</td>
              <td>{{ l.min_bid_to_nmck }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
    <div class="card" style="margin-top:16px">
      <h3>История статусов</h3>
      <table>
        <thead><tr><th>Когда</th><th>Тендер</th><th>Переход</th><th>Кто / почему</th></tr></thead>
        <tbody>
          <tr v-for="h in data.recent_history" :key="h.id">
            <td>{{ dt(h.created_at) }}</td>
            <td><router-link :to="`/tenders/${h.tender_id}`">{{ h.number }}</router-link><div class="muted">{{ h.title }}</div></td>
            <td>{{ h.old_status || "—" }} → {{ h.new_status }}</td>
            <td>{{ h.actor }}<div class="muted">{{ h.reason }}</div></td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from "vue";
import { api, dt, errText, money } from "../api/client";

const data = ref({ counts: {}, top_companies: [], lot_competition: [], recent_history: [] });
const error = ref("");
const stats = [
  { key: "total", label: "Всего" },
  { key: "active", label: "Активны" },
  { key: "won", label: "Выиграны" },
  { key: "lost", label: "Проиграны" },
];

onMounted(async () => {
  try {
    data.value = (await api.get("/api/v1/dashboard")).data;
  } catch (e) {
    error.value = errText(e);
  }
});
</script>
