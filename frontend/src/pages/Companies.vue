<template>
  <div>
    <div class="top">
      <h1>Компании и исполнители</h1>
      <p>Участники площадки и связанные подрядчики.</p>
    </div>
    <div v-if="error" class="alert err">{{ error }}</div>
    <div class="grid cols-2">
      <div class="card">
        <h3>Компании</h3>
        <form class="grid" @submit.prevent="addCompany">
          <input class="input" v-model="co.inn" placeholder="ИНН" required />
          <input class="input" v-model="co.name" placeholder="Название" required />
          <button class="btn">Добавить компанию</button>
        </form>
        <table style="margin-top:12px">
          <tr v-for="c in companies" :key="c.id"><td>{{ c.name }}</td><td class="muted">{{ c.inn }}</td></tr>
        </table>
      </div>
      <div class="card">
        <h3>Исполнители</h3>
        <form class="grid" @submit.prevent="addContractor">
          <input class="input" v-model="ct.name" placeholder="Название" required />
          <input class="input" v-model="ct.inn" placeholder="ИНН" />
          <button class="btn">Добавить исполнителя</button>
        </form>
        <table style="margin-top:12px">
          <tr v-for="c in contractors" :key="c.id">
            <td>{{ c.name }}</td>
            <td class="muted">{{ c.company_name || "без привязки" }}</td>
          </tr>
        </table>
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from "vue";
import { api, errText } from "../api/client";

const companies = ref([]);
const contractors = ref([]);
const error = ref("");
const co = reactive({ inn: "", name: "" });
const ct = reactive({ name: "", inn: "" });

async function load() {
  companies.value = (await api.get("/api/v1/companies")).data.items;
  contractors.value = (await api.get("/api/v1/contractors")).data.items;
}
onMounted(async () => {
  try { await load(); } catch (e) { error.value = errText(e); }
});

async function addCompany() {
  await api.post("/api/v1/companies", co);
  co.inn = ""; co.name = "";
  await load();
}
async function addContractor() {
  await api.post("/api/v1/contractors", ct);
  ct.name = ""; ct.inn = "";
  await load();
}
</script>
