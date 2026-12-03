<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import PageHeader from '../components/PageHeader.vue'
import ShipmentNotificationSettings from '../components/ShipmentNotificationSettings.vue'
import type {
  ApiServices,
  InvitationPreview,
  User,
} from '../features/api/contracts'
import { ui } from '../lib/strings'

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
</script>

<template>
  <section class="api-settings" aria-labelledby="settings-title">
    <PageHeader
      class="api-settings__heading"
      :title="ui.settings"
      title-id="settings-title"
    />
    <article class="panel">
      <h2>{{ accountName || user.email }}</h2>
      <p v-if="accountName">{{ user.email }}</p>
      <p>{{ user.role === 'admin' ? 'Admin' : 'Anggota' }}</p>
      <p class="supporting">
        Sesi disimpan sementara. Muat ulang halaman atau tutup aplikasi untuk
        mengakhiri sesi lokal. Keluar tidak mencabut token di server.
      </p>
      <button class="button button--quiet" @click="emit('logout')">
        Keluar
      </button>
    </article>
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
    <ShipmentNotificationSettings
      :enabled="notifications"
      :checking-permission="checkingNotificationPermission"
      :preference-message="notificationSettingMessage"
      :account-id="user.id"
      :shipments="services.shipments"
      @update:enabled="emit('update:notifications', $event)"
    />
    <article class="panel">
      <h2>Ketersediaan layanan</h2>
      <p>
        Catatan paket digunakan bersama; pemisahan lokasi penerimaan belum
        tersedia.
      </p>
      <p>
        Foto pengiriman, pembayaran, dan notifikasi latar belakang belum
        tersedia di aplikasi ini.
      </p>
      <p>
        Pembaruan langsung:
        {{
          liveStatus === 'connected'
            ? 'terhubung'
            : services.mode === 'mock'
              ? 'simulasi'
              : 'sementara tidak tersedia'
        }}.
      </p>
    </article>
  </section>
</template>
