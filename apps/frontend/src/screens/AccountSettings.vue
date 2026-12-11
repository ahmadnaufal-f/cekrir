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
</script>

<template>
  <section class="api-settings account-settings" aria-label="Pengaturan akun">
    <section class="account-settings__preferences" aria-label="Preferensi">
      <article class="account-settings__profile">
        <img :src="accountIllustration" alt="" />
        <div class="account-settings__identity">
          <h2>{{ accountName || user.email }}</h2>
          <p v-if="accountName">{{ user.email }}</p>
          <p>{{ user.role === 'admin' ? 'Admin' : 'Anggota' }}</p>
          <button
            class="button button--quiet account-settings__logout"
            type="button"
            @click="emit('logout')"
          >
            Keluar
          </button>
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
    </section>
  </section>
</template>

<style scoped>
.account-settings {
  --settings-row-gap: 14px;
  --settings-icon-size: 52px;
  --settings-divider: #e7e9e2;
  gap: 18px;
  padding-block: 4px 28px;
}

.account-settings__profile {
  display: flex;
  min-height: 94px;
  align-items: flex-start;
  gap: 14px;
  padding: 20px 0;
  border-bottom: 1px solid var(--settings-divider);
}

.account-settings__profile > img {
  width: var(--settings-icon-size);
  height: var(--settings-icon-size);
  flex: none;
  object-fit: contain;
}

.account-settings__identity {
  min-width: 0;
  overflow-wrap: anywhere;
}

.account-settings__identity h2 {
  margin: 0 0 3px;
  color: #173c30;
  font-size: 1.05rem;
  line-height: 1.25;
}

.account-settings__identity p {
  margin: 2px 0 0;
  color: #66736b;
  font-size: 0.875rem;
  line-height: 1.45;
}

.account-settings__logout {
  margin-top: 8px;
}

.account-settings__preferences {
  overflow: hidden;
  border: 1px solid var(--settings-divider);
  border-radius: 16px;
  background: #fffefa;
  padding-inline: 16px;
}

.account-settings :focus-visible {
  outline: 3px solid var(--focus-ring, #15805a);
  outline-offset: 3px;
}

@media (max-width: 380px) {
  .account-settings__preferences {
    padding-inline: 12px;
  }
  .account-settings__profile > img {
    width: 44px;
    height: 44px;
  }
}
</style>
