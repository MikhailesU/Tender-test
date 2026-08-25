<template>
  <div class="layout">
    <aside class="side">
      <div class="brand">TenderPilot <small>мониторинг закупок</small></div>
      <router-link to="/">Дашборд</router-link>
      <router-link to="/tenders">Тендеры</router-link>
      <router-link to="/companies">Компании</router-link>
      <router-link to="/summarize">Суммаризатор PDF</router-link>
      <router-link to="/classify">Классификатор ТЗ</router-link>
      <router-link to="/knowledge">База знаний</router-link>
      <router-link to="/parser">Парсер</router-link>
      <router-link to="/settings">Настройки</router-link>
      <div class="grow"></div>
      <div class="userbox" v-if="auth.user">
        {{ auth.user.full_name }}<br />
        <span class="muted" style="color:#c9b58a">{{ auth.user.company_name }}</span>
      </div>
      <button class="btn ghost" style="color:#f3efe6;border-color:#3b4d6e" @click="onLogout">Выйти</button>
    </aside>
    <section class="main">
      <router-view />
    </section>
  </div>
</template>

<script setup>
import { useRouter } from "vue-router";
import { useAuth } from "../stores/auth";

const auth = useAuth();
const router = useRouter();

async function onLogout() {
  await auth.logout();
  router.push("/login");
}
</script>
