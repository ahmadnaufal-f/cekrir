<script setup lang="ts">
import { computed, nextTick, onUnmounted, shallowRef, watch } from 'vue'
import { RouterLink } from 'vue-router'
import EspFirmwareGenerator from '../components/EspFirmwareGenerator.vue'
import AppIcon from '../components/AppIcon.vue'
import TabSelector from '../components/TabSelector.vue'
import DeviceCard from '../components/DeviceCard.vue'
import EmptyState from '../components/EmptyState.vue'
import DeviceRegistrationDialog from '../components/DeviceRegistrationDialog.vue'
import DeviceManagementDialog from '../components/DeviceManagementDialog.vue'
import { adminCopy } from '../lib/admin-copy'
import { deviceGuideCopy } from '../lib/device-guide-copy'
import {
  hasNoInstalledDevices,
  isDeviceSetupComplete,
} from '../lib/device-setup-state'
import { configuredReference, esp32SetupContent } from '../lib/setup-reference'
import { ServiceError } from '../services/contracts'
import type { AppServices } from '../services/contracts'
import type { CameraSummary, DeviceInventory } from '../types/app'
import type {
  DeviceCategory,
  DeviceUser,
  SetupStatus,
  TabOption,
} from '../types/device-ui'

const props = defineProps<{
  services?: Pick<AppServices, 'mode' | 'devices'>
  user: DeviceUser
  category: DeviceCategory
  registrationRequest?: DeviceCategory | null
  installationAvailable?: boolean
}>()
const emit = defineEmits<{
  sessionExpired: []
  'update:category': [category: DeviceCategory]
  registrationHandled: []
}>()

type Esp32Action = 'rename-esp32' | 'remove-esp32'
type DeviceDialog =
  | { action: 'register'; category: DeviceCategory }
  | { action: Esp32Action; device: NonNullable<DeviceInventory['esp32']> }
  | { action: 'edit-camera' | 'remove-camera'; device: CameraSummary }

const categories: readonly DeviceCategory[] = ['esp32', 'bardi']
const copy = adminCopy.devices
const deviceArt = new URL('../assets/dashboard/perangkat.webp', import.meta.url)
  .href
const cameraArt = new URL('../assets/dashboard/cctv.webp', import.meta.url).href
const esp32SourceHref = configuredReference(esp32SetupContent, 'source')
const inventory = shallowRef<DeviceInventory | null>(null)
const inventoryState = shallowRef<'loading' | 'ready' | 'error'>('loading')
const selecting = shallowRef(false)
const errorMessage = shallowRef('')
const noticeMessage = shallowRef('')
const dialog = shallowRef<DeviceDialog | null>(null)
const deviceKey = shallowRef<string | null>(null)
const provisioning = shallowRef(false)
const isAdmin = computed(() => props.user.role === 'admin')
const showInstallationOffer = computed(
  () =>
    props.installationAvailable &&
    inventoryState.value === 'ready' &&
    inventory.value &&
    hasNoInstalledDevices(inventory.value),
)
const selectedCameraId = computed(
  () => inventory.value?.selectedDeliveryCameraId ?? null,
)
function needsTuyaLink(camera: CameraSummary): boolean {
  return props.services?.mode === 'live' && camera.tuyaDeviceId === null
}
const esp32Description = computed(() =>
  inventory.value?.esp32 ? copy.esp32ManageDescription : copy.esp32Description,
)
function status(category: DeviceCategory): SetupStatus | undefined {
  if (!props.services) return undefined
  if (inventoryState.value === 'loading') return 'loading'
  if (inventoryState.value === 'error' || !inventory.value) return 'error'
  return isDeviceSetupComplete(inventory.value, category)
    ? 'complete'
    : 'incomplete'
}
const tabs = computed<TabOption[]>(() => [
  {
    value: 'esp32',
    label: copy.esp32Tab,
    panelId: 'device-panel-esp32',
    status: status('esp32'),
  },
  {
    value: 'bardi',
    label: copy.cameraTab,
    panelId: 'device-panel-bardi',
    status: status('bardi'),
  },
])

let generation = 0
let disposed = false
function isCurrent(request: number) {
  return !disposed && request === generation && isAdmin.value
}
function reportUnauthorized(cause: unknown, request: number): boolean {
  const unauthorized =
    cause instanceof ServiceError
      ? cause.status === 401 || cause.code === 'UNAUTHENTICATED'
      : typeof cause === 'object' &&
        cause !== null &&
        'status' in cause &&
        cause.status === 401
  if (isCurrent(request) && unauthorized) {
    inventory.value = null
    dialog.value = null
    emit('sessionExpired')
    return true
  }
  return false
}
async function loadInventory() {
  const services = props.services
  if (!services) return
  const request = ++generation
  inventoryState.value = 'loading'
  errorMessage.value = ''
  try {
    const result = await services.devices.inventory()
    if (!isCurrent(request)) return
    inventory.value = result
    inventoryState.value = 'ready'
  } catch (cause) {
    if (!isCurrent(request)) return
    if (!reportUnauthorized(cause, request)) {
      inventory.value = null
      inventoryState.value = 'error'
    }
  }
}
async function provisionEsp() {
  if (!props.services || !inventory.value?.esp32 || provisioning.value) return
  if (
    !window.confirm(
      'Creating a key will invalidate the existing ESP key. Continue?',
    )
  )
    return
  const request = generation
  provisioning.value = true
  deviceKey.value = null
  try {
    const result = await props.services.devices.registerEsp32(
      inventory.value.esp32.name,
    )
    if (!isCurrent(request)) return
    inventory.value = result.inventory
    deviceKey.value = result.credential || null
  } catch (cause) {
    if (isCurrent(request) && !reportUnauthorized(cause, request))
      errorMessage.value = copy.esp32Failed
  } finally {
    if (isCurrent(request)) provisioning.value = false
  }
}
function chooseCategory(value: string) {
  if (value === 'esp32' || value === 'bardi') {
    errorMessage.value = ''
    noticeMessage.value = ''
    emit('update:category', value)
  }
}
function openRegistration(category = props.category) {
  if (
    !isAdmin.value ||
    !inventory.value ||
    selecting.value ||
    dialog.value ||
    inventoryState.value !== 'ready'
  )
    return
  if (category === 'esp32' && inventory.value.esp32) {
    noticeMessage.value = copy.esp32Limit
    return
  }
  dialog.value = { action: 'register', category }
}
function openEsp32Management(action: Esp32Action) {
  const device = inventory.value?.esp32
  if (!isAdmin.value || !device || selecting.value || dialog.value) return
  dialog.value = { action, device }
}
function openCameraManagement(
  action: 'edit-camera' | 'remove-camera',
  device: CameraSummary,
) {
  if (!isAdmin.value || selecting.value || dialog.value) return
  dialog.value = { action, device }
}
function applyInventory(result: DeviceInventory) {
  inventory.value = result
  inventoryState.value = 'ready'
  errorMessage.value = ''
  noticeMessage.value = ''
}
function saved(result: DeviceInventory) {
  applyInventory(result)
  if (dialog.value?.action === 'edit-camera')
    noticeMessage.value = copy.cameraUpdated
}
function managed(result: DeviceInventory) {
  const operation = dialog.value
  if (
    !operation ||
    operation.action === 'register' ||
    operation.action === 'edit-camera'
  )
    return
  const removedDeliveryCamera =
    operation.action === 'remove-camera' &&
    operation.device.id === selectedCameraId.value
  applyInventory(result)
  switch (operation.action) {
    case 'rename-esp32':
      noticeMessage.value = copy.esp32Renamed
      break
    case 'remove-esp32':
      noticeMessage.value = copy.esp32Removed
      break
    case 'remove-camera':
      noticeMessage.value =
        removedDeliveryCamera && result.cameras.length
          ? copy.deliveryCameraRemoved
          : copy.cameraRemoved
      break
  }
  void closeDeviceDialog()
}
async function closeDeviceDialog() {
  dialog.value = null
  await nextTick()
  // A removed control cannot receive focus after the dialog closes.
  if (document.activeElement === document.body)
    document
      .getElementById(`device-tabs-${props.category}`)
      ?.focus({ preventScroll: true })
}
async function selectCamera(camera: CameraSummary) {
  const services = props.services
  if (
    !services ||
    !isAdmin.value ||
    selecting.value ||
    dialog.value ||
    !inventory.value?.cameras.some((entry) => entry.id === camera.id)
  )
    return
  if (needsTuyaLink(camera)) {
    openCameraManagement('edit-camera', camera)
    return
  }
  const request = generation
  selecting.value = true
  errorMessage.value = ''
  noticeMessage.value = ''
  try {
    const result = await services.devices.selectCamera(camera.id)
    if (isCurrent(request)) inventory.value = result
  } catch (cause) {
    if (!isCurrent(request)) return
    if (!reportUnauthorized(cause, request))
      errorMessage.value = copy.selectionFailed
  } finally {
    if (isCurrent(request)) selecting.value = false
  }
}
function cameraVerificationLabel(camera: CameraSummary): string {
  if (camera.verificationState === 'passed') return copy.verificationPassed
  if (camera.verificationState === 'failed') return copy.verificationFailed
  return copy.verificationNotTested
}
watch(
  () =>
    [
      props.user.id,
      props.user.householdId,
      props.user.role,
      props.services,
    ] as const,
  () => {
    generation++
    deviceKey.value = null
    inventory.value = null
    selecting.value = false
    dialog.value = null
    noticeMessage.value = ''
    errorMessage.value = ''
    inventoryState.value = 'loading'
    if (isAdmin.value) void loadInventory()
  },
  { immediate: true, flush: 'sync' },
)
watch(
  () => [props.registrationRequest, inventoryState.value] as const,
  ([request, state]) => {
    if (request && state === 'ready') {
      openRegistration(request)
      emit('registrationHandled')
    }
  },
  { immediate: true },
)
onUnmounted(() => {
  disposed = true
  generation++
  inventory.value = null
  deviceKey.value = null
})
</script>

<template>
  <section class="devices-screen">
    <p v-if="!isAdmin" class="banner banner--error" role="alert">
      {{ adminCopy.common.adminOnly }}
    </p>
    <template v-else>
      <section
        v-if="showInstallationOffer && category === 'esp32' && inventory?.esp32"
        class="installation-entry"
        aria-labelledby="installation-entry-title"
      >
        <div>
          <h2 id="installation-entry-title">Belum punya perangkat?</h2>
          <p>
            Teknisi kami bisa membantu memasang ESP32 dan CCTV di rumah Anda.
          </p>
        </div>
        <RouterLink
          class="button button--primary"
          :to="{ name: 'installation-order' }"
        >
          Pesan jasa pemasangan
        </RouterLink>
      </section>
      <TabSelector
        id="device-tabs"
        :model-value="category"
        :tabs="tabs"
        :label="copy.tabLabel"
        @update:model-value="chooseCategory"
      />
      <p v-if="!services" class="banner">
        {{ deviceGuideCopy.common.registrationUnavailable }}
      </p>
      <p v-if="errorMessage" class="banner banner--error" role="alert">
        {{ errorMessage }}
      </p>
      <p v-if="noticeMessage" class="banner" role="status">
        {{ noticeMessage }}
      </p>
      <section
        v-for="panelCategory in categories"
        v-show="category === panelCategory"
        :id="`device-panel-${panelCategory}`"
        :key="panelCategory"
        class="device-panel"
        role="tabpanel"
        :aria-labelledby="`device-tabs-${panelCategory}`"
        :aria-busy="!!services && inventoryState === 'loading'"
        tabindex="0"
      >
        <p
          v-if="services && inventoryState === 'loading'"
          class="device-panel__state"
          role="status"
        >
          {{ adminCopy.common.loading }}
        </p>
        <div
          v-else-if="services && inventoryState === 'error'"
          class="device-panel__state"
          role="alert"
        >
          <p>{{ copy.loadFailed }}</p>
          <button
            class="button button--quiet"
            type="button"
            @click="loadInventory"
          >
            <AppIcon name="refresh" />{{ adminCopy.common.retry }}
          </button>
        </div>
        <template v-else-if="inventory">
          <EmptyState
            v-if="
              panelCategory === 'esp32'
                ? !inventory.esp32
                : !inventory.cameras.length
            "
            :title="
              panelCategory === 'esp32' ? copy.noEsp32 : copy.camerasEmpty
            "
            :description="
              panelCategory === 'esp32'
                ? esp32Description
                : copy.camerasDescription
            "
          >
            <template #icon>
              <img
                class="device-empty-icon"
                :src="panelCategory === 'esp32' ? deviceArt : cameraArt"
                alt=""
              />
            </template>
            <template #actions>
              <RouterLink
                v-if="showInstallationOffer"
                class="button button--primary"
                :to="{ name: 'installation-order' }"
              >
                Pesan jasa pemasangan
              </RouterLink>
              <RouterLink
                class="button button--quiet"
                :to="{
                  name:
                    panelCategory === 'esp32' ? 'esp32-setup' : 'bardi-setup',
                }"
              >
                <AppIcon name="book" />{{
                  panelCategory === 'esp32' ? copy.guideEsp32 : copy.guideCamera
                }}
              </RouterLink>
            </template>
          </EmptyState>
          <template v-else-if="panelCategory === 'esp32' && inventory.esp32">
            <ul class="device-list">
              <li>
                <DeviceCard
                  :id="inventory.esp32.id"
                  :name="inventory.esp32.name"
                  :image="deviceArt"
                  image-alt=""
                  compact
                  :description="copy.esp32Registered"
                  :edit-label="copy.editEsp32"
                  :busy="selecting"
                  @edit="openEsp32Management('rename-esp32')"
                  @remove="openEsp32Management('remove-esp32')"
                />
              </li>
            </ul>
          </template>
          <template v-else>
            <ul class="device-list">
              <li v-for="camera in inventory.cameras" :key="camera.id">
                <DeviceCard
                  :id="camera.id"
                  :name="camera.name"
                  camera-icon
                  compact
                  :description="
                    camera.configurationState === 'configured'
                      ? copy.cameraConfigured
                      : copy.cameraIncomplete
                  "
                  :edit-label="copy.editCamera"
                  :busy="selecting"
                  @edit="openCameraManagement('edit-camera', camera)"
                  @remove="openCameraManagement('remove-camera', camera)"
                >
                  <template #badge>
                    <span
                      class="camera-verification"
                      :class="`camera-verification--${camera.verificationState}`"
                      >{{ cameraVerificationLabel(camera) }}</span
                    >
                  </template>
                  <template #actions>
                    <span
                      v-if="selectedCameraId === camera.id"
                      class="selected-label"
                      aria-current="true"
                      ><AppIcon name="check" />{{ copy.selectedCamera }}</span
                    >
                    <button
                      v-else
                      class="button button--quiet camera-select"
                      type="button"
                      :disabled="selecting"
                      @click="selectCamera(camera)"
                    >
                      <AppIcon name="camera" />{{
                        selecting
                          ? copy.selectingCamera
                          : needsTuyaLink(camera)
                            ? copy.linkTuyaCamera
                            : copy.selectCamera
                      }}
                    </button>
                  </template>
                </DeviceCard>
              </li>
            </ul>
          </template>
        </template>
        <div
          v-if="
            !inventory ||
            (panelCategory === 'esp32'
              ? inventory.esp32
              : inventory.cameras.length)
          "
          class="device-panel__actions content-inset"
          :class="{
            'device-panel__actions--registered':
              panelCategory === 'esp32' && inventory?.esp32,
          }"
        >
          <button
            v-if="
              services?.mode === 'live' &&
              panelCategory === 'esp32' &&
              inventory?.esp32
            "
            class="button button--quiet"
            type="button"
            :disabled="provisioning"
            @click="provisionEsp"
          >
            Create or rotate ESP key
          </button>
          <RouterLink
            v-if="
              panelCategory === 'esp32' ||
              !services ||
              (inventory && !isDeviceSetupComplete(inventory, panelCategory))
            "
            class="button button--quiet device-panel__guide"
            :to="{
              name: panelCategory === 'esp32' ? 'esp32-setup' : 'bardi-setup',
            }"
          >
            <AppIcon name="book" />{{
              panelCategory === 'esp32' ? copy.guideEsp32 : copy.guideCamera
            }}
          </RouterLink>
          <a
            v-if="
              panelCategory === 'esp32' && inventory?.esp32 && esp32SourceHref
            "
            class="button button--quiet device-panel__source"
            :href="esp32SourceHref"
            target="_blank"
            rel="noopener noreferrer"
          >
            <AppIcon name="external" />{{ deviceGuideCopy.esp32.sourceLink }}
          </a>
        </div>
        <button
          v-if="inventory && (panelCategory === 'bardi' || !inventory.esp32)"
          class="device-add"
          type="button"
          :aria-label="copy.registerDevice"
          :title="copy.registerDevice"
          :disabled="selecting || inventoryState !== 'ready'"
          @click="openRegistration(panelCategory)"
        >
          <AppIcon name="plus" />
        </button>
        <EspFirmwareGenerator
          v-if="panelCategory === 'esp32' && inventory?.esp32 && deviceKey"
          :device-id="inventory.esp32.id"
          :device-key="deviceKey"
        />
      </section>
      <details v-if="services" class="device-help">
        <summary>Informasi perangkat</summary>
        <p v-if="services.mode === 'mock'">
          Perangkat dan pengaturannya disimulasikan.
        </p>
        <p>{{ copy.setupStatusNote }}</p>
        <p>
          {{
            category === 'esp32' ? esp32Description : copy.camerasDescription
          }}
        </p>
      </details>
      <DeviceRegistrationDialog
        v-if="
          services &&
          inventory &&
          (dialog?.action === 'register' || dialog?.action === 'edit-camera')
        "
        :services="services"
        :user="user"
        :kind="dialog.action === 'register' ? dialog.category : 'bardi'"
        :inventory="inventory"
        :camera-to-edit="
          dialog.action === 'edit-camera' ? dialog.device : undefined
        "
        @saved="saved"
        @close="closeDeviceDialog"
        @session-expired="emit('sessionExpired')"
      />
      <DeviceManagementDialog
        v-else-if="
          services &&
          dialog &&
          dialog.action !== 'register' &&
          dialog.action !== 'edit-camera'
        "
        :devices="services.devices"
        :device="dialog.device"
        :action="dialog.action"
        :clears-delivery-camera="
          dialog.action === 'remove-camera' &&
          selectedCameraId === dialog.device.id
        "
        @updated="managed"
        @close="closeDeviceDialog"
        @session-expired="emit('sessionExpired')"
      />
    </template>
  </section>
</template>

<style scoped>
.device-help {
  margin-block: 18px;
  color: var(--muted);
  font-size: 0.875rem;
}
.device-help summary {
  cursor: pointer;
  padding: 12px 0;
}
.devices-screen {
  position: relative;
  min-height: 70vh;
  padding-bottom: 64px;
  color: #233d37;
}
.devices-screen > .banner {
  padding-inline: var(--card-inset);
}
.installation-entry {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 14px 24px;
  margin-bottom: 24px;
  padding: 18px var(--card-inset);
  border: 1px solid #d5decf;
  border-radius: 12px;
  background: #eef2e8;
}
.installation-entry h2 {
  margin-bottom: 4px;
  font-size: 1rem;
}
.installation-entry p {
  color: #53675a;
  font-size: 0.875rem;
  line-height: 1.6;
}
.installation-entry .button {
  min-height: 48px;
  justify-content: center;
  font-size: 0.875rem;
  text-align: center;
  text-decoration: none;
}
.device-panel__description {
  max-width: 65ch;
  color: #53675a;
  font-size: 0.875rem;
  line-height: 1.7;
}
.devices-screen__status-note {
  margin: 12px 0 24px;
  color: #53675a;
  font-size: 0.8125rem;
  line-height: 1.6;
}
.devices-screen :deep(.tab-selector) {
  margin-bottom: 22px;
}
.devices-screen :deep(.tab-selector__list) {
  gap: 0;
  padding: 0;
  overflow: hidden;
  border: 1px solid #dedfd2;
  border-radius: 16px;
  background: #fffdf7;
}
.devices-screen :deep(.tab-selector__tab) {
  flex: 1 1 50%;
  min-height: 46px;
  border: 0;
  border-radius: 14px;
  color: #075b43;
  font-weight: 700;
}
.devices-screen :deep(.tab-selector__tab--selected) {
  background: #08794f;
  color: white;
}
.device-panel {
  min-width: 0;
}
.device-panel__heading {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}
.device-panel__heading .app-icon {
  width: 24px;
  height: 24px;
  flex: none;
}
.device-panel__heading h2 {
  margin: 0;
  font-size: 1.125rem;
  line-height: 1.4;
}
.device-panel__state {
  margin: 24px 0;
  padding: 20px var(--card-inset);
  border: 1px solid #dfe4d9;
  border-radius: 12px;
  background: #fffefa;
  color: #53675a;
  line-height: 1.6;
}
.device-panel__state .button {
  margin-top: 14px;
}
.device-panel :deep(.empty-state-card) {
  margin-top: 16px;
  border: 0;
  background: transparent;
  box-shadow: none;
}
.device-empty-icon {
  width: 7rem;
  height: 7rem;
  object-fit: contain;
  margin-bottom: 12px;
}
.device-panel :deep(.empty-state-card__actions) {
  flex-direction: column;
  align-items: stretch;
}
.device-panel :deep(.empty-state-card__actions .button) {
  min-height: 44px;
  gap: 8px;
  text-align: center;
  text-decoration: none;
}
.device-panel__actions {
  display: grid;
  justify-items: start;
  gap: 12px;
  margin-top: 24px;
}
.device-panel__actions--registered {
  display: flex;
  flex-wrap: wrap;
}
.device-panel__actions .button {
  min-height: 44px;
  max-width: 100%;
  gap: 8px;
  padding: 12px 18px;
  text-align: center;
  text-decoration: none;
  overflow-wrap: anywhere;
}
.device-panel__actions--registered .button {
  gap: 6px;
  padding: 0;
  background: transparent;
  color: #234e41;
  font-size: 0.8125rem;
  text-decoration: underline;
  text-underline-offset: 3px;
}
.device-panel__actions--registered .app-icon {
  width: 1em;
  height: 1em;
}
.device-list {
  display: grid;
  gap: 10px;
  margin: 16px 0 0;
  padding: 0;
  list-style: none;
}
.device-add {
  position: fixed;
  z-index: 4;
  right: max(24px, calc((100vw - 520px) / 2));
  bottom: 88px;
  display: grid;
  width: 60px;
  height: 60px;
  place-items: center;
  border: 0;
  border-radius: 50%;
  background: #08794f;
  color: white;
  box-shadow: 0 5px 14px #173d2e33;
  cursor: pointer;
}
.device-add .app-icon {
  width: 28px;
  height: 28px;
}
.device-add:disabled {
  opacity: 0.55;
  cursor: wait;
}
.camera-verification {
  max-width: 100%;
  padding: 6px 8px;
  border-radius: 6px;
  background: #f0efe6;
  color: #6f6342;
  font-size: 0.8125rem;
  line-height: 1.5;
  text-align: center;
  overflow-wrap: anywhere;
}
.camera-verification--passed {
  background: #e4efe6;
  color: #326143;
}
.camera-verification--failed {
  background: #fae9df;
  color: #925b3a;
}
.camera-select {
  gap: 8px;
  text-align: start;
}
.selected-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: #426749;
  font-size: 0.8125rem;
  font-weight: 650;
  line-height: 1.5;
}
@media (max-width: 640px) {
  .devices-screen {
    padding-bottom: 46px;
  }
}
</style>
