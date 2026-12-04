<script setup lang="ts">
import { computed } from 'vue'
import ShipmentNotificationSettings from '../components/ShipmentNotificationSettings.vue'
import type { ApiServices, User } from '../features/api/contracts'

const props = defineProps<{
  user: User
  services: ApiServices
  liveStatus: string
  notifications: boolean
  checkingNotificationPermission: boolean
  notificationSettingMessage: string
}>()
const emit = defineEmits<{
  logout: []
  'update:notifications': [enabled: boolean]
}>()
const accountName = computed(() => props.user.full_name?.trim())
const accountIllustration = new URL(
  '../assets/dashboard/anggota.webp',
  import.meta.url,
).href
const logoutIllustration = new URL(
  '../assets/dashboard/keluar.webp',
  import.meta.url,
).href
const liveStatus = computed(() =>
  props.liveStatus === 'connected'
    ? 'terhubung'
    : props.services.mode === 'mock'
      ? 'simulasi'
      : 'sementara tidak tersedia',
)
</script>

<template>
  <section class="api-settings account-settings" aria-label="Pengaturan akun">
    <article class="account-settings__profile">
      <img :src="accountIllustration" alt="" />
      <div class="account-settings__identity">
        <h2>{{ accountName || user.email }}</h2>
        <p v-if="accountName">{{ user.email }}</p>
        <p>{{ user.role === 'admin' ? 'Admin' : 'Anggota' }}</p>
      </div>
    </article>

    <ShipmentNotificationSettings
      :enabled="notifications"
      :checking-permission="checkingNotificationPermission"
      :preference-message="notificationSettingMessage"
      :account-id="user.id"
      :shipments="services.shipments"
      @update:enabled="emit('update:notifications', $event)"
    />

    <details class="account-settings__disclosure">
      <summary>
        <span class="account-settings__service-icon" aria-hidden="true">✓</span>
        <span>Ketersediaan layanan</span>
        <svg aria-hidden="true" viewBox="0 0 24 24">
          <path d="m9 5 7 7-7 7" />
        </svg>
      </summary>
      <div class="account-settings__service-copy">
        <p>
          Catatan paket digunakan bersama; pemisahan lokasi penerimaan belum
          tersedia.
        </p>
        <p>
          Foto pengiriman, pembayaran, dan notifikasi latar belakang belum
          tersedia di aplikasi ini.
        </p>
        <p>Pembaruan langsung: {{ liveStatus }}.</p>
      </div>
    </details>

    <button
      class="account-settings__logout"
      type="button"
      @click="emit('logout')"
    >
      <img :src="logoutIllustration" alt="" />
      <span>Keluar</span>
    </button>
    <p class="account-settings__session-note">
      Sesi disimpan sementara. Muat ulang halaman atau tutup aplikasi untuk
      mengakhiri sesi lokal. Keluar tidak mencabut token di server.
    </p>
  </section>
</template>

<style scoped>
.account-settings {
  gap: 0;
  overflow: hidden;
  border-radius: 14px;
  background: #fffefa;
}

.account-settings__profile {
  display: flex;
  min-height: 112px;
  align-items: center;
  gap: 16px;
  padding: 16px 12px 20px;
  border-bottom: 1px solid #dfe3d8;
}

.account-settings__profile > img {
  width: 82px;
  height: 82px;
  flex: none;
  object-fit: contain;
}

.account-settings__identity {
  min-width: 0;
  padding-left: 16px;
  border-left: 1px solid #dfe3d8;
}

.account-settings__identity h2 {
  margin: 0 0 4px;
  color: #07563c;
  font-size: 1.12rem;
  line-height: 1.25;
  overflow-wrap: anywhere;
}

.account-settings__identity p,
.account-settings__service-copy p {
  margin: 3px 0 0;
  color: #475b51;
  font-size: 0.92rem;
  line-height: 1.45;
}

.account-settings__disclosure {
  border-bottom: 1px solid #dfe3d8;
}

.account-settings__disclosure summary {
  display: flex;
  min-height: 68px;
  align-items: center;
  gap: 14px;
  padding: 8px 4px;
  color: #07563c;
  cursor: pointer;
  font-size: 1rem;
  font-weight: 700;
  list-style: none;
}

.account-settings__disclosure summary::-webkit-details-marker {
  display: none;
}
.account-settings__service-icon {
  display: grid;
  width: 32px;
  height: 32px;
  flex: none;
  place-items: center;
  border-radius: 50%;
  background: #eff6e7;
  color: #5cab19;
  font-size: 1.15rem;
}

.account-settings__disclosure summary svg {
  width: 20px;
  height: 20px;
  margin-left: auto;
  fill: none;
  stroke: #08744d;
  stroke-width: 2;
  transition: transform 160ms ease;
}

.account-settings__disclosure[open] summary svg {
  transform: rotate(90deg);
}
.account-settings__service-copy {
  padding: 0 8px 14px 50px;
}
.account-settings__service-copy p + p {
  margin-top: 8px;
}

.account-settings__logout {
  display: flex;
  min-height: 70px;
  align-items: center;
  gap: 14px;
  padding: 8px 4px;
  border: 0;
  background: transparent;
  color: #07563c;
  cursor: pointer;
  font: inherit;
  font-size: 1rem;
  font-weight: 700;
  text-align: left;
}

.account-settings__logout img {
  width: 32px;
  height: 32px;
  object-fit: contain;
}
.account-settings__session-note {
  margin: 0 4px 12px;
  color: #59665e;
  font-size: 0.75rem;
  line-height: 1.45;
}
.account-settings :focus-visible {
  outline: 3px solid var(--focus-ring, #15805a);
  outline-offset: 3px;
}

@media (min-width: 520px) {
  .account-settings {
    padding-inline: 20px;
  }
  .account-settings__profile {
    min-height: 132px;
  }
}
</style>
