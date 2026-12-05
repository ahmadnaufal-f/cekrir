<script setup lang="ts">
import { onUnmounted, shallowRef, watch } from 'vue'
import type { ApiServices } from '../features/api/contracts'
import {
  canSendDeviceNotification,
  requestNotificationPermission,
  scheduleTestNotification,
} from '../lib/notifications'

const props = defineProps<{
  enabled: boolean
  accountId: string
  checkingPermission: boolean
  preferenceMessage: string
  shipments: ApiServices['shipments']
}>()
const emit = defineEmits<{
  'update:enabled': [value: boolean]
}>()

const canTest = canSendDeviceNotification()
const testRequest = shallowRef<AbortController | null>(null)
const testMessage = shallowRef('')

function resetTest() {
  testRequest.value?.abort()
  testRequest.value = null
  testMessage.value = ''
}

async function testNotification() {
  if (
    !props.enabled ||
    !canTest ||
    props.checkingPermission ||
    testRequest.value
  )
    return
  const request = new AbortController()
  testRequest.value = request
  testMessage.value = ''
  const accountId = props.accountId
  try {
    const permitted = await requestNotificationPermission()
    if (request.signal.aborted) return
    if (!permitted) {
      testMessage.value =
        'Izinkan notifikasi Cekrir di pengaturan perangkat untuk menjalankan tes.'
      return
    }

    const signal = AbortSignal.any([request.signal, AbortSignal.timeout(2500)])
    const page = await props.shipments.list(0, signal).catch(() => null)
    if (request.signal.aborted) return
    await scheduleTestNotification(
      accountId,
      page?.items[0]?.id,
      () => !request.signal.aborted,
    )
    if (!request.signal.aborted)
      testMessage.value =
        'Notifikasi tes dikirim. Periksa panel notifikasi perangkat.'
  } catch {
    if (!request.signal.aborted)
      testMessage.value = 'Notifikasi tes belum dapat dikirim. Coba lagi.'
  } finally {
    if (testRequest.value === request) testRequest.value = null
  }
}

watch(
  () => props.enabled,
  (enabled) => {
    if (!enabled) resetTest()
  },
)
onUnmounted(resetTest)
</script>

<template>
  <section
    class="shipment-notification-settings"
    aria-labelledby="shipment-notifications-title"
  >
    <div class="shipment-notification-settings__row">
      <span class="shipment-notification-settings__icon" aria-hidden="true">
        <svg viewBox="0 0 24 24">
          <path d="M18 9a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4" />
          <path d="M19 3v3m3-1-2 2" />
        </svg>
      </span>
      <div class="shipment-notification-settings__copy">
        <h2 id="shipment-notifications-title">Notifikasi paket</h2>
        <p id="shipment-notifications-description" class="supporting">
          {{
            canTest
              ? 'Tampilkan notifikasi paket di aplikasi dan di panel notifikasi perangkat.'
              : 'Tampilkan notifikasi paket saat aplikasi terbuka.'
          }}
        </p>
      </div>
      <button
        type="button"
        class="shipment-notification-settings__switch"
        role="switch"
        :aria-checked="enabled"
        :disabled="checkingPermission"
        aria-labelledby="shipment-notifications-title"
        aria-describedby="shipment-notifications-description"
        @click="emit('update:enabled', !enabled)"
      >
        <span aria-hidden="true" />
      </button>
    </div>

    <p
      v-if="preferenceMessage"
      class="supporting shipment-notification-settings__feedback"
      role="status"
    >
      {{ preferenceMessage }}
    </p>

    <details class="shipment-notification-settings__test">
      <summary>Tes notifikasi</summary>
      <button
        type="button"
        class="button button--quiet"
        v-if="canTest"
        :disabled="!enabled || checkingPermission || !!testRequest"
        @click="testNotification"
      >
        {{ testRequest ? 'Mengirim…' : 'Kirim notifikasi tes' }}
      </button>
      <p v-if="!canTest" class="supporting">
        Tes notifikasi perangkat tersedia di aplikasi Android dan iOS.
      </p>
      <p v-else-if="!enabled" class="supporting">
        Aktifkan notifikasi paket untuk menjalankan tes.
      </p>
      <p v-else class="supporting" role="status">{{ testMessage }}</p>
    </details>
  </section>
</template>

<style scoped>
.shipment-notification-settings {
  display: grid;
  padding-block: 10px 8px;
}

.shipment-notification-settings__row {
  display: flex;
  min-height: 58px;
  align-items: center;
  gap: var(--settings-row-gap);
}

.shipment-notification-settings__icon {
  display: grid;
  width: var(--settings-icon-size);
  height: var(--settings-icon-size);
  flex: none;
  place-items: center;
  color: #08744d;
}

.shipment-notification-settings__icon svg {
  width: 29px;
  height: 29px;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.8;
}

.shipment-notification-settings__copy {
  min-width: 0;
  flex: 1;
}

.shipment-notification-settings h2 {
  margin: 0;
  color: #173c30;
  font-size: 1rem;
  line-height: 1.3;
}

.shipment-notification-settings__copy p {
  margin: 3px 0 0;
  color: #66736b;
  font-size: 0.84rem;
  line-height: 1.4;
}

.shipment-notification-settings__switch {
  display: grid;
  width: 54px;
  min-height: 44px;
  flex: none;
  place-items: center;
  padding: 8px 2px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  cursor: pointer;
}

.shipment-notification-settings__switch span {
  display: flex;
  width: 48px;
  height: 28px;
  align-items: center;
  padding: 3px;
  border-radius: 999px;
  background: #77847c;
}

.shipment-notification-settings__switch span::before {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: #fffefa;
  content: '';
}

.shipment-notification-settings__switch[aria-checked='true'] span {
  background: var(--accent);
}

.shipment-notification-settings__switch[aria-checked='true'] span::before {
  transform: translateX(20px);
}

.shipment-notification-settings__test,
.shipment-notification-settings__feedback {
  margin-inline-start: calc(
    var(--settings-icon-size) + var(--settings-row-gap)
  );
  color: #66736b;
  font-size: 0.8125rem;
  line-height: 1.4;
}

.shipment-notification-settings__test summary {
  min-height: 44px;
  padding-block: 10px;
  cursor: pointer;
}

.shipment-notification-settings__test summary::marker {
  color: #77847c;
}

.shipment-notification-settings__test p {
  margin-block: 8px;
}

.shipment-notification-settings__switch:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}
.shipment-notification-settings__switch:focus-visible,
.shipment-notification-settings__test button:focus-visible {
  outline: 3px solid var(--focus-ring, #15805a);
  outline-offset: 2px;
}

.shipment-notification-settings__switch:focus-visible {
  outline-offset: 0;
}

@media (prefers-reduced-motion: no-preference) {
  .shipment-notification-settings__switch span {
    transition: background-color 160ms ease-out;
  }

  .shipment-notification-settings__switch span::before {
    transition: transform 160ms ease-out;
  }
}
</style>
