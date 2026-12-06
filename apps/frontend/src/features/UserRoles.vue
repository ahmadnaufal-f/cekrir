<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import AppDialog from '../components/AppDialog.vue'
import AppIcon from '../components/AppIcon.vue'
import PullToRefresh from '../components/PullToRefresh.vue'
import type { ApiServices, User } from './api/contracts'
import { errorMessage, ui } from '../lib/strings'
import { ServiceError } from '../services/contracts'

const props = defineProps<{ services: ApiServices; currentUserId: string }>()
const items = ref<User[]>([])
const loading = ref(false)
const loaded = ref(false)
const saving = ref(false)
const listError = ref('')
const saveError = ref('')
const notice = ref('')
const pending = ref<User | null>(null)
const roleLabels = { admin: ui.admin, member: ui.member }
const lastAdminMessage = 'Minimal satu admin aktif diperlukan.'
const nextRole = computed(() =>
  pending.value?.role === 'admin' ? 'member' : 'admin',
)
const demotionBlocked = computed(
  () => pending.value?.role === 'admin' && !hasOtherActiveAdmin(pending.value),
)
const members = computed(() =>
  items.value.map((user) => ({
    ...user,
    name: displayName(user),
    demotionBlocked: user.role === 'admin' && !hasOtherActiveAdmin(user),
  })),
)

let disposed = false

function displayName(user: User): string {
  return user.full_name?.trim() || user.email
}

function hasOtherActiveAdmin(user: User): boolean {
  return items.value.some(
    (account) =>
      account.id !== user.id && account.role === 'admin' && account.is_active,
  )
}

async function load() {
  if (loading.value || saving.value) return
  loading.value = true
  listError.value = ''
  notice.value = ''
  try {
    const result = await props.services.users.list()
    if (!disposed) {
      items.value = result
      loaded.value = true
    }
  } catch (cause) {
    if (!disposed) listError.value = errorMessage(cause)
  } finally {
    if (!disposed) loading.value = false
  }
}

function openRoleChange(user: User, event: MouseEvent) {
  if (event.currentTarget instanceof HTMLButtonElement)
    event.currentTarget.focus({ preventScroll: true })
  notice.value = ''
  saveError.value = ''
  pending.value = user
}

async function confirm() {
  const target = pending.value
  if (!target || saving.value || demotionBlocked.value) return
  const role = nextRole.value
  saving.value = true
  saveError.value = ''
  try {
    if (role === 'member') {
      const latest = await props.services.users.list()
      if (disposed) return
      items.value = latest
      if (
        latest.find((account) => account.id === target.id)?.role !== target.role
      ) {
        saveError.value =
          'Daftar akun sudah diperbarui. Tutup dialog untuk meninjau perubahan.'
        return
      }
      if (!hasOtherActiveAdmin(target)) {
        saveError.value = lastAdminMessage
        return
      }
    }
    const user = await props.services.users.role(target.id, role)
    if (!disposed) {
      items.value = items.value.map((item) =>
        item.id === user.id ? user : item,
      )
      notice.value = `Peran ${displayName(user)} diperbarui menjadi ${roleLabels[user.role]}.`
      pending.value = null
    }
  } catch (cause) {
    if (!disposed)
      saveError.value =
        cause instanceof ServiceError && cause.status === 409
          ? 'Peran tidak dapat diubah. Alihkan lokasi penerimaan yang dimiliki pengguna ini terlebih dahulu.'
          : errorMessage(cause)
  } finally {
    if (!disposed) saving.value = false
  }
}
onMounted(load)
onUnmounted(() => {
  disposed = true
})
</script>
<template>
  <section class="members-page" aria-label="Daftar pengguna dan peran">
    <PullToRefresh
      :busy="loading || saving"
      :on-refresh="load"
      :labels="{
        pull: 'Tarik ke bawah untuk memperbarui',
        release: 'Lepaskan untuk memperbarui',
        refreshing: 'Memperbarui pengguna…',
      }"
    >
      <div v-if="listError" class="banner banner--error" role="alert">
        <p>{{ listError }}</p>
        <button type="button" class="text-button" @click="load">
          {{ ui.retry }}
        </button>
      </div>
      <p v-if="notice" class="banner members-page__notice" role="status">
        {{ notice }}
      </p>
      <p
        v-if="loading && !items.length"
        class="panel members-page__state"
        role="status"
      >
        Memuat pengguna… <AppIcon name="loading" />
      </p>
      <p
        v-else-if="loaded && !items.length && !listError"
        class="panel members-page__state"
      >
        Belum ada pengguna. <AppIcon name="users" />
      </p>

      <ul
        v-if="members.length"
        class="member-list"
        aria-label="Daftar pengguna"
        :aria-busy="loading"
      >
        <li v-for="member in members" :key="member.id" class="member-row">
          <span class="member-row__avatar" aria-hidden="true">
            <img src="../assets/dashboard/anggota.webp" alt="" />
          </span>
          <div class="member-row__identity">
            <h2>
              {{ member.name }}
              <span v-if="member.id === currentUserId" class="member-row__self"
                >Anda</span
              >
            </h2>
            <p v-if="member.name !== member.email">{{ member.email }}</p>
            <p>
              {{ roleLabels[member.role]
              }}<span v-if="!member.is_active"> · Tidak aktif</span>
            </p>
          </div>
          <button
            v-if="!member.demotionBlocked"
            class="member-row__action"
            type="button"
            :aria-label="`Ubah peran ${member.name}`"
            :disabled="loading || saving"
            @click="openRoleChange(member, $event)"
          >
            <AppIcon name="edit" />
          </button>
        </li>
      </ul>
    </PullToRefresh>
    <AppDialog
      v-if="pending"
      :title="`Ubah peran ${displayName(pending)}?`"
      :description="
        pending.id === currentUserId && nextRole === 'member'
          ? 'Beralih ke Anggota akan langsung menutup akses Anda ke Perangkat dan Pengguna.'
          : undefined
      "
      :busy="saving"
      @close="pending = null"
    >
      <dl class="role-change">
        <div>
          <dt>Peran saat ini</dt>
          <dd>{{ roleLabels[pending.role] }}</dd>
        </div>
        <div>
          <dt>Peran baru</dt>
          <dd>{{ roleLabels[nextRole] }}</dd>
        </div>
      </dl>
      <p
        v-if="saveError"
        class="banner banner--error role-change__error"
        role="alert"
      >
        {{ saveError }}
      </p>
      <div class="role-change__actions">
        <button
          type="button"
          class="button button--quiet"
          :disabled="saving"
          @click="pending = null"
        >
          Batal
        </button>
        <button
          type="button"
          class="button button--primary"
          :disabled="saving || demotionBlocked"
          @click="confirm"
        >
          {{ saving ? ui.saving : 'Konfirmasi perubahan' }}
        </button>
      </div>
    </AppDialog>
  </section>
</template>

<style scoped>
.members-page > .banner {
  padding-inline: var(--card-inset);
}

.members-page__state {
  display: flex;
  align-items: center;
  gap: 10px;
  color: var(--muted);
}

.member-list {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 10px;
}

.member-row {
  display: grid;
  grid-template-columns: 3.25rem minmax(0, 1fr) auto;
  grid-template-areas: 'avatar identity action';
  align-items: center;
  gap: 4px 12px;
  padding: 12px 14px;
  border: 1px solid #e6e5d9;
  border-radius: 14px;
  background: #fffefa;
}

.member-row__avatar {
  grid-area: avatar;
  display: grid;
  width: 3rem;
  height: 3rem;
  place-items: center;
  overflow: hidden;
  border-radius: 10px;
  background: #f5ecdb;
  color: var(--accent);
  font-size: 0.8125rem;
  font-weight: 700;
}

.member-row__avatar img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.member-row__identity {
  grid-area: identity;
  overflow-wrap: anywhere;
}

.member-row__identity h2 {
  font-size: 1rem;
  font-weight: 700;
  line-height: 1.4;
}

.member-row__identity p {
  margin-top: 3px;
  color: var(--muted);
  font-size: 0.875rem;
  line-height: 1.5;
}

.member-row__self {
  margin-inline-start: 4px;
  color: var(--muted);
  font-size: 0.75rem;
  font-weight: 500;
  white-space: nowrap;
}

.member-row__action {
  grid-area: action;
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--accent);
}
.member-row__action:hover {
  background: #edf2e7;
}
.role-change {
  display: flex;
  flex-wrap: wrap;
  gap: 12px 20px;
  margin: 0;
  padding: 14px;
  border-radius: 8px;
  background: #f0f2e9;
}

.role-change > div {
  flex: 1 1 7rem;
}

.role-change dt {
  color: var(--muted);
  font-size: 0.875rem;
}

.role-change dd {
  margin: 4px 0 0;
  font-weight: 650;
}

.role-change__error {
  margin: 16px 0 0;
}

.role-change__actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: end;
  gap: 8px;
  margin-top: 18px;
}

@media (min-width: 700px) {
  .member-row {
    grid-template-columns: 3.5rem minmax(0, 1fr) auto;
    grid-template-areas: 'avatar identity action';
    align-items: center;
    gap: 14px;
    padding: 14px 16px;
  }
}
</style>
