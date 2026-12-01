<script lang="ts">
const sessionSeen = new Set<string>()
</script>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import installationEngineer from '../assets/installation-engineer.webp'
import { hasNoInstalledDevices } from '../lib/device-setup-state'
import type { DeviceService } from '../services/contracts'
import AppDialog from './AppDialog.vue'

const props = defineProps<{ devices: DeviceService; storageKey: string }>()
const open = ref(false)

watch(
  () => props.storageKey,
  async (key, _previous, onCleanup) => {
    open.value = false
    let current = true
    onCleanup(() => {
      current = false
    })
    if (sessionSeen.has(key)) return
    try {
      if (localStorage.getItem(key) === '1') return
    } catch {
      // The in-memory record still prevents rechecking in this app session.
    }

    try {
      const inventory = await props.devices.inventory()
      if (!current) return
      sessionSeen.add(key)
      try {
        localStorage.setItem(key, '1')
      } catch {
        // Storage can be unavailable in a private browser session.
      }
      open.value = hasNoInstalledDevices(inventory)
    } catch {
      // Only show the offer after inventory confirms the location is eligible.
    }
  },
  { immediate: true },
)
</script>

<template>
  <AppDialog
    v-if="open"
    title="Butuh bantuan pemasangan?"
    @close="open = false"
  >
    <img class="installation-offer-image" :src="installationEngineer" alt="" />
    <p class="installation-offer-copy">
      Teknisi Cekrir bisa membantu memasang ESP32 dan kamera CCTV di rumah Anda.
      Masukkan alamat untuk cek biaya pemasangan.
    </p>
    <div class="installation-offer-actions">
      <RouterLink
        class="button button--primary"
        :to="{ name: 'installation-order' }"
      >
        Pesan jasa pemasangan
      </RouterLink>
      <button class="button button--quiet" type="button" @click="open = false">
        Nanti saja
      </button>
    </div>
  </AppDialog>
</template>

<style scoped>
.installation-offer-image {
  display: block;
  width: 100%;
  aspect-ratio: 2 / 1;
  border-radius: 8px;
  object-fit: cover;
  object-position: center 16%;
}

.installation-offer-copy {
  margin-block: 16px;
  color: var(--muted);
  line-height: 1.6;
}

.installation-offer-actions {
  display: grid;
  gap: 8px;
}

.installation-offer-actions .button {
  min-height: 48px;
  justify-content: center;
  font-size: 0.875rem;
  text-align: center;
  text-decoration: none;
}

@media (min-width: 480px) {
  .installation-offer-actions {
    grid-template-columns: 1fr auto;
  }
}
</style>
