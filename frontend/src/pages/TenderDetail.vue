<template>
  <div v-if="pack">
    <div class="top">
      <h1>{{ pack.tender.number }} · {{ pack.tender.title }}</h1>
      <p>{{ pack.tender.customer_name }} · дедлайн {{ dt(pack.tender.deadline_at) }}</p>
    </div>
    <div v-if="error" class="alert err">{{ error }}</div>
    <div v-if="ok" class="alert ok">{{ ok }}</div>

    <div class="grid cols-2">
      <div class="card">
        <p>Статус: <span class="badge" :class="pack.tender.status">{{ pack.tender.status }}</span></p>
        <p>Исполнитель: {{ pack.tender.winner_name || "не назначен" }}</p>
        <label>Назначить победителя
          <select v-model="winnerId">
            <option :value="null">—</option>
            <option v-for="c in contractors" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
        </label>
        <button class="btn ghost" style="margin-top:8px" @click="saveWinner">Сохранить исполнителя</button>
        <hr style="border:0;border-top:1px solid var(--line);margin:16px 0" />
        <label>Новый статус
          <select v-model="newStatus">
            <option value="active">Активен</option>
            <option value="won">Выигран</option>
            <option value="lost">Проигран</option>
          </select>
        </label>
        <textarea v-model="reason" rows="3" placeholder="Почему меняется статус (обязательно)"></textarea>
        <button class="btn" style="margin-top:8px" @click="changeStatus">Записать изменение</button>
      </div>
      <div class="card">
        <h3>Лоты и ставки</h3>
        <div v-for="lot in pack.lots" :key="lot.id" style="margin-bottom:14px">
          <strong>{{ lot.name }}</strong> · НМЦК {{ money(lot.nmck) }}
          <table>
            <tr v-for="b in bidsOf(lot.id)" :key="b.id">
              <td>{{ b.company_name }}</td>
              <td>{{ money(b.amount) }}</td>
              <td class="muted">{{ dt(b.placed_at) }}</td>
            </tr>
          </table>
          <form style="display:flex;gap:8px;margin-top:6px" @submit.prevent="addBid(lot.id)">
            <select v-model="bid.company_id">
              <option v-for="co in companies" :key="co.id" :value="co.id">{{ co.name }}</option>
            </select>
            <input class="input" type="number" v-model.number="bid.amount" placeholder="Сумма" />
            <button class="btn ghost">Ставка</button>
          </form>
        </div>
        <form class="grid" @submit.prevent="addLot">
          <input class="input" v-model="lot.name" placeholder="Новый лот" />
          <input class="input" type="number" v-model.number="lot.nmck" placeholder="НМЦК" />
          <button class="btn ghost">Добавить лот</button>
        </form>
      </div>
    </div>

    <div class="card" style="margin-top:16px">
      <h3>Журнал статусов</h3>
      <table>
        <thead><tr><th>Когда</th><th>Кто</th><th>Переход</th><th>Почему</th></tr></thead>
        <tbody>
          <tr v-for="h in pack.history" :key="h.id">
            <td>{{ dt(h.created_at) }}</td>
            <td>{{ h.actor || h.actor_email }}</td>
            <td>{{ h.old_status || "—" }} → {{ h.new_status }}</td>
            <td>{{ h.reason }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from "vue";
import { useRoute } from "vue-router";
import { api, dt, errText, money } from "../api/client";

const route = useRoute();
const pack = ref(null);
const contractors = ref([]);
const companies = ref([]);
const error = ref("");
const ok = ref("");
const winnerId = ref(null);
const newStatus = ref("active");
const reason = ref("");
const lot = reactive({ name: "", nmck: 0 });
const bid = reactive({ company_id: 2, amount: 0 });

const bidsOf = (lotId) => (pack.value?.bids || []).filter((b) => b.lot_id === lotId);

async function load() {
  const id = route.params.id;
  pack.value = (await api.get(`/api/v1/tenders/${id}`)).data;
  winnerId.value = pack.value.tender.winner_contractor_id;
  newStatus.value = pack.value.tender.status === "draft" ? "active" : pack.value.tender.status;
}

onMounted(async () => {
  try {
    contractors.value = (await api.get("/api/v1/contractors")).data.items;
    companies.value = (await api.get("/api/v1/companies")).data.items;
    await load();
  } catch (e) {
    error.value = errText(e);
  }
});

async function saveWinner() {
  error.value = "";
  try {
    await api.patch(`/api/v1/tenders/${route.params.id}`, { winner_contractor_id: winnerId.value });
    ok.value = "Исполнитель сохранён";
    await load();
  } catch (e) {
    error.value = errText(e);
  }
}

async function changeStatus() {
  error.value = "";
  ok.value = "";
  try {
    await api.patch(`/api/v1/tenders/${route.params.id}/status`, { status: newStatus.value, reason: reason.value });
    ok.value = "Статус записан в историю";
    reason.value = "";
    await load();
  } catch (e) {
    error.value = errText(e);
  }
}

async function addLot() {
  await api.post(`/api/v1/tenders/${route.params.id}/lots`, lot);
  lot.name = "";
  lot.nmck = 0;
  await load();
}

async function addBid(lotId) {
  await api.post(`/api/v1/lots/${lotId}/bids`, bid);
  await load();
}
</script>
