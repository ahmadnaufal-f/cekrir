<script setup lang="ts">
import { useRouter } from 'vue-router'
import newPackage from '../assets/riri/new-package.webp'
import type { PackageNotification } from '../features/api/contracts'

defineProps<{ notification: PackageNotification }>()
const emit = defineEmits<{ open: [shipmentId: string]; dismiss: [] }>()
const router = useRouter()
</script>

<template>
  <aside class="banner shipment-alert">
    <img
      class="shipment-alert__image"
      :src="newPackage"
      width="1536"
      height="1024"
      alt=""
    />
    <div class="shipment-alert__summary" role="status">
      <strong>{{ notification.title }}</strong>
      <p>{{ notification.message }}</p>
    </div>
    <div class="shipment-alert__actions">
      <a
        class="text-button shipment-alert__link"
        :href="
          router.resolve({
            name: 'shipment-detail',
            params: { id: notification.shipment_id },
          }).href
        "
        @click.prevent="emit('open', notification.shipment_id)"
      >
        <span>Lihat paket</span>
      </a>
      <button
        type="button"
        class="text-button shipment-alert__dismiss"
        aria-label="Tutup notifikasi paket"
        @click="emit('dismiss')"
      >
        Tutup
      </button>
    </div>
  </aside>
</template>

<style scoped>
.shipment-alert {
  position: relative;
  display: grid;
  grid-template-columns: clamp(64px, 20vw, 112px) minmax(0, 1fr);
  align-items: center;
  column-gap: 12px;
  margin-top: 20px;
  padding: 12px var(--card-inset) 4px;
}

.shipment-alert__image {
  grid-row: span 2;
  width: 100%;
  height: auto;
}

.shipment-alert__summary {
  color: var(--ink);
  overflow-wrap: anywhere;
}

.shipment-alert__actions {
  grid-column: 2;
  display: flex;
  flex-wrap: wrap;
  justify-content: end;
  gap: 0 16px;
}

.shipment-alert__actions .text-button {
  padding-inline: 0;
}

.shipment-alert__link {
  color: var(--accent);
  font-weight: 650;
}

.shipment-alert__link::after {
  position: absolute;
  inset: 0;
  content: '';
}

@media (prefers-reduced-motion: no-preference) {
  /* Scale the label so the link's stretched hit area still covers the alert. */
  .shipment-alert__link {
    scale: none;
  }

  .shipment-alert__link span {
    scale: var(--press-scale);
    transition: var(--press-transition);
  }
}

.shipment-alert__dismiss {
  position: relative;
}
</style>
