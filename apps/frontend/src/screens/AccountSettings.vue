<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from '../components/AppIcon.vue'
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

    <section class="account-settings__preferences" aria-label="Preferensi">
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
          <span class="account-settings__service-icon" aria-hidden="true"
            >✓</span
          >
          <span>Ketersediaan layanan</span>
          <AppIcon class="account-settings__chevron" name="next" />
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
    </section>

    <div class="account-settings__exit">
      <button
        class="account-settings__logout"
        type="button"
        @click="emit('logout')"
      >
        <img :src="logoutIllustration" alt="" />
        <span>Keluar</span>
        <AppIcon class="account-settings__chevron" name="next" />
      </button>
      <details class="account-settings__session">
        <summary>Informasi sesi</summary>
        <p class="account-settings__session-note">
          Sesi disimpan sementara. Muat ulang halaman atau tutup aplikasi untuk
          mengakhiri sesi lokal. Keluar tidak mencabut token di server.
        </p>
      </details>
    </div>
  </section>
</template>

<style scoped>
.account-settings {
  --settings-row-gap: 12px;
  --settings-icon-size: 32px;
  --settings-divider: #e2e6dc;
  gap: 12px;
  padding-block: 8px 24px;
}

.account-settings__profile,
.account-settings__preferences,
.account-settings__exit {
  padding-inline: 14px;
  border: 1px solid var(--settings-divider);
  border-radius: 14px;
  background: #fffefa;
}

.account-settings__profile {
  display: flex;
  min-height: 88px;
  align-items: center;
  gap: var(--settings-row-gap);
  padding-block: 10px;
}

.account-settings__profile > img {
  width: 64px;
  height: 64px;
  flex: none;
  object-fit: contain;
}

.account-settings__identity {
  min-width: 0;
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
  border-top: 1px solid var(--settings-divider);
}

.account-settings__disclosure summary {
  display: flex;
  min-height: 56px;
  align-items: center;
  gap: var(--settings-row-gap);
  padding-block: 6px;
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
  width: var(--settings-icon-size);
  height: var(--settings-icon-size);
  flex: none;
  place-items: center;
  border-radius: 50%;
  background: #eff6e7;
  color: #5cab19;
  font-size: 1.15rem;
}

.account-settings__chevron {
  margin-inline-start: auto;
  color: #08744d;
}

.account-settings__disclosure[open] > summary .account-settings__chevron {
  transform: rotate(90deg);
}

.account-settings__service-copy {
  padding-block-end: 12px;
  padding-inline-start: calc(
    var(--settings-icon-size) + var(--settings-row-gap)
  );
}
.account-settings__service-copy p + p {
  margin-top: 8px;
}

.account-settings__exit {
  padding-bottom: 4px;
}
.account-settings__logout {
  display: flex;
  width: 100%;
  min-height: 56px;
  align-items: center;
  gap: var(--settings-row-gap);
  padding-block: 6px;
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
  width: var(--settings-icon-size);
  height: var(--settings-icon-size);
  object-fit: contain;
}
.account-settings__session {
  margin-inline-start: calc(
    var(--settings-icon-size) + var(--settings-row-gap)
  );
  color: #59665e;
  font-size: 0.8125rem;
}

.account-settings__session summary {
  display: list-item;
  min-height: 44px;
  padding-block: 10px;
  cursor: pointer;
}

.account-settings__session-note {
  margin: 6px 0 0;
  color: #59665e;
  font-size: 0.75rem;
  line-height: 1.45;
}
.account-settings :focus-visible {
  outline: 3px solid var(--focus-ring, #15805a);
  outline-offset: 3px;
}
</style>
