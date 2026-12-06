<script setup lang="ts">
import { computed, nextTick, reactive, ref, useTemplateRef } from 'vue'
import AppIcon from '../components/AppIcon.vue'
import deliveryArt from '../assets/dashboard/riri-delivery.webp'
import registerArt from '../assets/dashboard/anggota.webp'
import resendArt from '../assets/dashboard/riri-envelope.webp'
import type { ApiServices } from './api/contracts'
import { validateRegistration } from './api/contracts'
import { ServiceError } from '../services/contracts'
const props = defineProps<{ services: ApiServices }>()
const mode = ref<'login' | 'register' | 'resend'>('login')
const modeCopy = {
  login: {
    title: 'Masuk',
    action: 'Masuk',
    pending: 'Sedang masuk…',
    description: '',
  },
  register: {
    title:
      props.services.mode === 'mock' ? 'Buat akun admin' : 'Buat akun anggota',
    action: 'Daftar',
    pending: 'Sedang mendaftar…',
    description:
      props.services.mode === 'mock'
        ? 'Buat akun uji di perangkat ini, lalu masuk dengan email dan kata sandi yang sama.'
        : 'Verifikasi email diperlukan sebelum Anda dapat masuk.',
  },
  resend: {
    title: 'Kirim ulang verifikasi',
    action: 'Kirim verifikasi',
    pending: 'Mengirim verifikasi…',
    description: 'Gunakan email dan kata sandi akun yang belum diverifikasi.',
  },
}
const copy = computed(() => modeCopy[mode.value])
const heading = useTemplateRef('auth-heading')
const authForm = useTemplateRef<HTMLFormElement>('authForm')
const form = reactive({ email: '', password: '', full_name: '' })
const passwordVisible = ref(false)
const busy = ref(false)
const message = ref('')
const error = ref('')
const errors = ref<Record<string, string>>({})
let attempt = 0
function switchMode(next: typeof mode.value) {
  attempt++
  mode.value = next
  passwordVisible.value = false
  form.password = ''
  errors.value = {}
  error.value = ''
  message.value = ''
  busy.value = false
  void nextTick(() => heading.value?.focus())
}

function focusInvalidField() {
  void nextTick(() => {
    authForm.value
      ?.querySelector<HTMLInputElement>('[aria-invalid="true"]')
      ?.focus()
  })
}

async function submit() {
  if (busy.value) return
  errors.value = mode.value === 'register' ? validateRegistration(form) : {}
  if (Object.keys(errors.value).length) {
    focusInvalidField()
    return
  }
  busy.value = true
  error.value = ''
  message.value = ''
  const version = ++attempt
  try {
    if (mode.value === 'login')
      await props.services.auth.login({
        email: form.email,
        password: form.password,
      })
    else {
      if (mode.value === 'register')
        await props.services.auth.register({ ...form })
      else
        await props.services.auth.resend({
          email: form.email,
          password: form.password,
        })
      if (version !== attempt) return
      switchMode('login')
      message.value =
        props.services.mode === 'mock'
          ? 'Akun uji siap. Masuk dengan kata sandi yang baru Anda buat.'
          : 'Periksa email Anda dan konfirmasikan melalui tombol pada tautan verifikasi. Setelah itu, masuk di sini.'
    }
  } catch (cause) {
    if (version !== attempt) return
    errors.value = cause instanceof ServiceError ? cause.fieldErrors : {}
    if (Object.keys(errors.value).length) focusInvalidField()
    error.value =
      cause instanceof ServiceError && cause.status === 401
        ? props.services.mode === 'mock'
          ? 'Email atau kata sandi salah.'
          : 'Email atau kata sandi salah, atau email belum diverifikasi. Anda dapat mengirim ulang verifikasi.'
        : cause instanceof ServiceError && cause.status === 409
          ? props.services.mode === 'mock'
            ? 'Email sudah terdaftar. Coba masuk.'
            : 'Email sudah terdaftar. Coba masuk atau kirim ulang verifikasi.'
          : cause instanceof Error
            ? cause.message
            : 'Permintaan gagal.'
  } finally {
    if (version === attempt) busy.value = false
  }
}
</script>
<template>
  <section class="auth-shell" aria-labelledby="auth-heading">
    <header class="brand-row">
      <button
        v-if="mode !== 'login'"
        class="back-button"
        type="button"
        aria-label="Kembali ke masuk"
        :disabled="busy"
        @click="switchMode('login')"
      >
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M19 12H5m7 7-7-7 7-7" />
        </svg>
      </button>
      <a v-else class="brand" href="#" aria-label="cekrir beranda"
        >cekrir<span>.</span></a
      >
    </header>

    <div class="auth-art" :class="`auth-art--${mode}`">
      <img
        :src="
          mode === 'login'
            ? deliveryArt
            : mode === 'register'
              ? registerArt
              : resendArt
        "
        alt=""
        aria-hidden="true"
      />
    </div>
    <h1 id="auth-heading" ref="auth-heading" class="auth-title" tabindex="-1">
      {{ copy.title }}
    </h1>
    <p v-if="copy.description" class="auth-description">
      {{ copy.description }}
    </p>

    <div v-if="services.mode === 'mock' && mode === 'login'" class="auth-demo">
      <p>
        <strong>Akun demo</strong> · Data simulasi, tanpa email atau notifikasi
        nyata.
      </p>
      <p>admin@demo.test atau member@demo.test</p>
      <p>Kata sandi <strong>demo12345678</strong></p>
    </div>
    <p v-if="message && mode === 'login'" class="banner" role="status">
      {{ message }}
    </p>

    <form
      ref="authForm"
      class="auth-form"
      aria-labelledby="auth-heading"
      :aria-busy="busy"
      @submit.prevent="submit"
    >
      <div v-if="mode === 'register'" class="auth-field">
        <label class="sr-only" for="auth-name">Nama lengkap</label>
        <AppIcon class="field-icon" name="user" />
        <input
          id="auth-name"
          v-model="form.full_name"
          name="full_name"
          placeholder="Nama lengkap"
          required
          :disabled="busy"
          maxlength="200"
          autocomplete="name"
          :aria-invalid="!!errors.full_name"
          :aria-describedby="errors.full_name ? 'auth-name-error' : undefined"
        />
        <p v-if="errors.full_name" id="auth-name-error" class="field-error">
          {{ errors.full_name }}
        </p>
      </div>
      <div class="auth-field">
        <label class="sr-only" for="auth-email">Email</label>
        <AppIcon class="field-icon" name="mail" />
        <input
          id="auth-email"
          v-model="form.email"
          name="email"
          type="email"
          placeholder="Email"
          required
          :disabled="busy"
          maxlength="320"
          autocomplete="username"
          :aria-invalid="!!errors.email"
          :aria-describedby="errors.email ? 'auth-email-error' : undefined"
        />
        <p v-if="errors.email" id="auth-email-error" class="field-error">
          {{ errors.email }}
        </p>
      </div>
      <div class="auth-field">
        <label class="sr-only" for="auth-password">Kata sandi</label>
        <AppIcon class="field-icon" name="lock" />
        <input
          id="auth-password"
          v-model="form.password"
          name="password"
          :type="passwordVisible ? 'text' : 'password'"
          placeholder="Kata sandi"
          required
          :disabled="busy"
          :maxlength="mode === 'register' ? 72 : 256"
          :autocomplete="
            mode === 'register' ? 'new-password' : 'current-password'
          "
          :aria-invalid="!!errors.password"
          :aria-describedby="
            errors.password
              ? 'auth-password-error'
              : mode === 'register'
                ? 'auth-password-hint'
                : undefined
          "
        />
        <button
          class="show-password"
          type="button"
          :disabled="busy"
          :aria-label="
            passwordVisible ? 'Sembunyikan kata sandi' : 'Tampilkan kata sandi'
          "
          @click="passwordVisible = !passwordVisible"
        >
          <AppIcon :name="passwordVisible ? 'eyeOff' : 'eye'" />
        </button>
        <p v-if="errors.password" id="auth-password-error" class="field-error">
          {{ errors.password }}
        </p>
        <p
          v-else-if="mode === 'register'"
          id="auth-password-hint"
          class="field-help"
        >
          Minimal 12 karakter, maksimal 72 byte UTF-8.
        </p>
      </div>
      <button
        class="button button--primary"
        type="submit"
        :disabled="busy"
        :aria-busy="busy"
      >
        <AppIcon v-if="busy" class="submit-spinner" name="loading" />
        {{ busy ? copy.pending : copy.action }}
      </button>
      <p v-if="error" role="alert" class="banner banner--error">{{ error }}</p>
    </form>
    <span class="sr-only" role="status" aria-live="polite">{{
      busy ? copy.pending : ''
    }}</span>

    <nav class="auth-actions" aria-label="Pilihan akun">
      <button
        v-if="mode === 'login'"
        class="text-button"
        type="button"
        :disabled="busy"
        @click="switchMode('register')"
      >
        Buat akun
      </button>
      <button
        v-if="mode === 'login' && services.mode !== 'mock'"
        class="text-button"
        type="button"
        :disabled="busy"
        @click="switchMode('resend')"
      >
        Kirim ulang verifikasi
      </button>
      <button
        v-if="mode === 'resend'"
        class="text-button"
        type="button"
        :disabled="busy"
        @click="switchMode('login')"
      >
        Kembali ke masuk
      </button>
    </nav>
    <p v-if="mode === 'login'" class="auth-note">
      Semua pengguna berbagi catatan paket. Catatan belum dipisah per lokasi.
    </p>
  </section>
</template>
<style scoped>
.auth-shell {
  --auth-green: #075c40;
  --auth-dark: #064631;
  --auth-border: #cbd0c7;
  display: flex;
  flex-direction: column;
  align-items: stretch;
  width: min(100%, 440px);
  min-height: 100%;
  margin-inline: auto;
  padding: clamp(18px, 5vw, 28px) clamp(20px, 6vw, 28px) 22px;
  background: #fffdf7;
  color: #244a3e;
}
.brand-row {
  display: flex;
  align-items: center;
  min-height: 32px;
}
.brand {
  margin: auto;
  color: var(--auth-green);
  font-size: 2.25rem;
  font-weight: 800;
  letter-spacing: -0.07em;
  line-height: 1;
  text-decoration: none;
}
.brand span {
  color: #f58219;
}
.back-button {
  display: grid;
  width: 36px;
  height: 36px;
  place-items: center;
  padding: 5px;
  border: 0;
  background: none;
  color: var(--auth-green);
  cursor: pointer;
}
.back-button svg {
  width: 28px;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 2;
}
.auth-art {
  display: flex;
  align-items: center;
  justify-content: center;
  height: clamp(128px, 35vw, 190px);
  margin-top: 10px;
}
.auth-art img {
  display: block;
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
}
.auth-art--login img {
  width: min(100%, 310px);
}
.auth-art--register img,
.auth-art--resend img {
  width: 150px;
}
.auth-title {
  margin: 3px 0 18px;
  color: var(--auth-dark);
  font-size: clamp(1.75rem, 7vw, 2.15rem);
  font-weight: 750;
  letter-spacing: -0.035em;
  line-height: 1.15;
  text-align: center;
}
.auth-description {
  margin: -10px 0 14px;
  text-align: center;
  font-size: 0.875rem;
  line-height: 1.5;
}
.auth-demo {
  margin: -7px 0 14px;
  padding: 10px 12px;
  border: 1px solid #e0e6d9;
  border-radius: 10px;
  background: #f1f4ec;
  color: #455a4c;
  font-size: 0.75rem;
}
.auth-demo p + p {
  margin-top: 3px;
}
.auth-form {
  display: grid;
  gap: 7px;
}
.auth-field {
  position: relative;
  display: grid;
  min-width: 0;
}
.auth-field input {
  box-sizing: border-box;
  width: 100%;
  height: 52px;
  min-height: 0;
  margin-bottom: 0;
  padding: 10px 14px 10px 56px;
  border: 1px solid var(--auth-border);
  border-radius: 15px;
  background: #fffefa;
  color: #193f34;
  font: inherit;
  font-size: 1rem;
}
.auth-field input::placeholder {
  color: #536e62;
  opacity: 1;
}
.auth-field input:focus {
  border-color: var(--auth-green);
  outline: 2px solid #075c4022;
}
.auth-field input:disabled {
  color: #536e62;
  background: #f1f3ed;
  cursor: progress;
}
.auth-field input[aria-invalid='true'] {
  border-color: #ac694f;
}
.field-icon {
  position: absolute;
  top: 26px;
  left: 18px;
  transform: translateY(-50%);
  color: #194d3c;
  font-size: 1.35rem;
}
#auth-password {
  padding-inline-end: 52px;
}
.show-password {
  position: absolute;
  top: 4px;
  right: 6px;
  width: 44px;
  height: 44px;
  display: grid;
  place-items: center;
  background: transparent;
  border: 0;
  color: var(--auth-green);
}
.show-password:disabled {
  opacity: 0.6;
  cursor: progress;
}
.field-error,
.field-help {
  grid-column: 1;
  margin: 5px 0 0 4px;
  font-size: 0.8125rem;
}
.field-error {
  color: #a33f2d;
}
.field-help {
  color: #52695f;
}
.auth-form .button {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  min-height: 54px;
  margin-top: 16px;
  border: 0;
  border-radius: 18px;
  background: var(--auth-green);
  color: white;
  font: inherit;
  font-size: 1.1rem;
  font-weight: 700;
}
.auth-form .button:disabled {
  opacity: 1;
  background: #064631;
  cursor: progress;
}
.submit-spinner {
  flex: 0 0 auto;
  font-size: 1.2em;
}
.auth-actions {
  display: flex;
  flex-flow: row wrap;
  align-items: center;
  justify-content: center;
  gap: 2px 8px;
  margin-top: 6px;
}
.auth-actions .text-button {
  min-height: 44px;
  padding: 8px 3px;
  border: 0;
  background: none;
  color: var(--auth-green);
  font: inherit;
  font-size: 0.9375rem;
  font-weight: 600;
  text-decoration: underline;
  text-underline-offset: 3px;
  cursor: pointer;
}
.auth-note {
  margin: auto 0 0;
  padding-top: 18px;
  color: #65766b;
  font-size: 0.75rem;
  line-height: 1.5;
  text-align: center;
}
.auth-shell .banner {
  margin: 0;
  padding: 11px 13px;
  border-radius: 10px;
  font-size: 0.875rem;
}
.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}
@media (max-width: 539px) {
  .auth-shell {
    padding-inline: clamp(4px, 2vw, 12px);
  }
}
@media (min-width: 540px) {
  .auth-shell {
    justify-content: center;
    min-height: 0;
    border: 1px solid #e5e1d8;
    border-radius: 22px;
    box-shadow: 0 14px 38px #1f483314;
  }
}
</style>
