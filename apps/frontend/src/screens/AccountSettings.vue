<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import AppIcon from '../components/AppIcon.vue'
import ShipmentNotificationSettings from '../components/ShipmentNotificationSettings.vue'
import type {
  ApiServices,
  InvitationPreview,
  User,
} from '../features/api/contracts'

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
const preview = ref<InvitationPreview>()
const email = ref('')
const busy = ref(false)
const message = ref('')
async function runInvitation(action: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  message.value = ''
  try {
    await action()
    preview.value = await props.services.invitations?.list()
  } catch (error) {
    message.value =
      error instanceof Error ? error.message : 'Undangan tidak tersedia.'
  } finally {
    busy.value = false
  }
}
async function sendInvitation() {
  await runInvitation(async () => {
    await props.services.invitations!.create(email.value)
    email.value = ''
    message.value = 'Undangan tersedia bagi pemilik alamat email tersebut.'
  })
}
async function join(id: string) {
  await runInvitation(async () => {
    await props.services.invitations!.accept(id)
    message.value = 'Anda telah bergabung sebagai anggota.'
  })
}
onMounted(async () => {
  try {
    preview.value = await props.services.invitations?.list()
  } catch {
    message.value = 'Gagal memuat undangan lokasi.'
  }
})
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
    <section class="account-settings__preferences" aria-label="Preferensi">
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
          <span class="account-settings__service-icon" aria-hidden="true">
            <AppIcon name="book" />
          </span>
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

      <details class="account-settings__disclosure account-settings__session">
        <summary>
          <span class="account-settings__service-icon" aria-hidden="true">
            <AppIcon name="lock" />
          </span>
          <span>Informasi sesi</span>
          <AppIcon class="account-settings__chevron" name="next" />
        </summary>
        <p class="account-settings__session-note">
          Sesi disimpan sementara. Muat ulang halaman atau tutup aplikasi untuk
          mengakhiri sesi lokal. Keluar tidak mencabut token di server.
        </p>
      </details>
    </section>

    <article v-if="services.invitations" class="panel">
      <h2>Undangan lokasi</h2>
      <form v-if="user.role === 'admin'" @submit.prevent="sendInvitation">
        <label
          >Email anggota <input v-model="email" type="email" required
        /></label>
        <button class="button" :disabled="busy">Undang anggota</button>
      </form>
      <p v-if="preview && !preview.invitations.length">
        Belum ada undangan untuk akun ini.
      </p>
      <template v-if="preview?.invitations.length">
        <p v-for="location in preview.owned_locations" :key="location.id">
          {{ location.name }}:
          {{
            location.can_remove
              ? 'lokasi pribadi ini akan dihapus saat bergabung.'
              : 'alihkan atau arsipkan lokasi ini sebelum bergabung.'
          }}
        </p>
        <p v-if="preview.memberships_to_replace.length">
          Keanggotaan lokasi sebelumnya akan diganti.
        </p>
        <div v-for="invitation in preview.invitations" :key="invitation.id">
          <button
            class="button"
            :disabled="
              busy || preview.owned_locations.some((loc) => !loc.can_remove)
            "
            @click="join(invitation.id)"
          >
            Gabung ke {{ invitation.location_name }} ({{
              invitation.inviter_email
            }}) sebagai anggota
          </button>
        </div>
      </template>
      <p v-if="message" role="status">{{ message }}</p>
    </article>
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
    </div>
  </section>
</template>

<style scoped>
.account-settings {
  --settings-row-gap: 14px;
  --settings-icon-size: 36px;
  --settings-divider: #e7e9e2;
  gap: 18px;
  padding-block: 4px 28px;
}

.account-settings__profile {
  display: flex;
  min-height: 94px;
  align-items: center;
  gap: 14px;
  padding: 10px 0 14px;
  border-bottom: 1px solid var(--settings-divider);
}

.account-settings__profile > img {
  width: 52px;
  height: 52px;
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

.account-settings__identity p,
.account-settings__service-copy p {
  margin: 2px 0 0;
  color: #66736b;
  font-size: 0.875rem;
  line-height: 1.45;
}

.account-settings__preferences {
  overflow: hidden;
  border: 1px solid var(--settings-divider);
  border-radius: 16px;
  background: #fffefa;
  padding-inline: 16px;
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
  color: #173c30;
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
  background: #f1f5ef;
  color: #39745b;
  font-size: 1.15rem;
}

.account-settings__service-icon :deep(.app-icon) {
  width: 19px;
  height: 19px;
}

.account-settings__chevron {
  margin-inline-start: auto;
  color: #77847c;
  transition: transform 160ms ease-out;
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
  padding-inline: 4px;
}
.account-settings__logout {
  display: flex;
  width: 100%;
  min-height: 48px;
  align-items: center;
  gap: var(--settings-row-gap);
  padding-block: 6px;
  border: 0;
  background: transparent;
  color: #a13e36;
  cursor: pointer;
  font: inherit;
  font-size: 1rem;
  font-weight: 700;
  text-align: left;
}

.account-settings__logout img {
  width: 28px;
  height: 28px;
  object-fit: contain;
  opacity: 0.8;
}
.account-settings__session {
  color: #59665e;
  font-size: 0.8125rem;
}

.account-settings__session-note {
  margin: 0 0 14px;
  padding-inline-start: calc(
    var(--settings-icon-size) + var(--settings-row-gap)
  );
  color: #59665e;
  font-size: 0.8125rem;
  line-height: 1.45;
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
  .account-settings {
    --settings-row-gap: 10px;
    --settings-icon-size: 32px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .account-settings__chevron {
    transition: none;
  }
}
</style>
