<template>
  <div class="login-wrap">
    <div class="card login-card">
      <h1 style="margin-top:0">TenderPilot</h1>
      <p class="muted">Платформа мониторинга госзакупок. Войдите, чтобы открыть кабинет.</p>
      <form @submit.prevent="submit" class="grid" style="margin-top:16px">
        <label>Email<input class="input" v-model="email" type="email" required /></label>
        <label>Пароль<input class="input" v-model="password" type="password" required /></label>
        <div v-if="error" class="alert err">{{ error }}</div>
        <button class="btn gold" :disabled="loading">{{ loading ? "Входим…" : "Войти" }}</button>
      </form>
      <p class="muted" style="margin-top:16px">
        Демо: <code>admin@tenderpilot.local</code> / <code>TenderPilot!2026</code>
      </p>
    </div>
  </div>
</template>

<script setup>
import { ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useAuth } from "../stores/auth";
import { errText } from "../api/client";

const email = ref("admin@tenderpilot.local");
const password = ref("TenderPilot!2026");
const loading = ref(false);
const error = ref("");
const auth = useAuth();
const router = useRouter();
const route = useRoute();

async function submit() {
  error.value = "";
  loading.value = true;
  try {
    await auth.login(email.value, password.value);
    router.push(route.query.next || "/");
  } catch (e) {
    error.value = errText(e);
  } finally {
    loading.value = false;
  }
}
</script>
