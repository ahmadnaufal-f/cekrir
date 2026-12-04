<script setup lang="ts">
import {
  computed,
  nextTick,
  onMounted,
  onUnmounted,
  ref,
  shallowRef,
  watch,
} from 'vue'
import { RouterView, useRoute, useRouter } from 'vue-router'
import type {
  ApiServices,
  PackageNotification,
  User,
} from './features/api/contracts'
import AppHeader from './components/AppHeader.vue'
import AppNavigation from './components/AppNavigation.vue'
import IntroScreen from './screens/IntroScreen.vue'
import ShipmentAlert from './components/ShipmentAlert.vue'
import { createPushController } from './composables/usePush'
import { useScrollImmersion } from './composables/useScrollImmersion'
import { useTouchPress } from './composables/useTouchPress'
import { createDevicePushBridge } from './lib/push'
import {
  canSendDeviceNotification,
  listenForShipmentNotificationTaps,
  requestNotificationPermission,
  showPackageNotification,
  type NotificationShipmentTarget,
} from './lib/notifications'
import { deviceGuideServices } from './lib/setup-reference'
import { loginRoute, signedInRoute } from './router'
import type { DeviceCategory } from './types/device-ui'
const { services } = defineProps<{ services: ApiServices }>()
const router = useRouter()
const route = useRoute()
const shell = ref<HTMLElement | null>(null)
useTouchPress(shell)
const { canScrollUp, canScrollDown } = useScrollImmersion(
  shell,
  () => route.fullPath,
)
const user = shallowRef<User | null>(services.user())
const isAdmin = computed(() => user.value?.role === 'admin')
const modeLabel = computed(() =>
  services.mode === 'mock' ? 'Demo · data simulasi' : 'Mode live',
)
const onShipmentList = computed(() => route.name === 'shipments')
const sectionTitle = computed(() => {
  switch (route.name) {
    case 'settings':
      return 'Pengaturan'
    case 'devices':
      return 'Perangkat'
    case 'members':
      return 'Anggota'
    default:
      return ''
  }
})
const locationId = computed(() => (user.value ? services.locationId?.() : null))
const introKey = computed(() =>
  user.value && onShipmentList.value
    ? `cekrir:intro:${services.mode}:${encodeURIComponent(user.value.id)}`
    : null,
)
const seenIntros = ref(new Set<string>())
const showIntro = computed(() => {
  const key = introKey.value
  if (!key || seenIntros.value.has(key)) return false
  try {
    return localStorage.getItem(key) !== '1'
  } catch {
    return true
  }
})
function finishIntro() {
  const key = introKey.value
  if (!key) return
  seenIntros.value.add(key)
  try {
    localStorage.setItem(key, '1')
  } catch {
    // The session record covers devices with storage disabled.
  }
  void nextTick(focusMain)
}
const pushUser = computed(() =>
  user.value
    ? {
        id: user.value.id,
        householdId: locationId.value ?? '',
        role: user.value.role,
        displayName: user.value.full_name,
        loginId: user.value.email,
      }
    : null,
)
const push = services.push
  ? createPushController({
      bridge: createDevicePushBridge(),
      service: services.push,
      user: pushUser,
      onNavigate(id) {
        if (!user.value) return false
        void router.push({ name: 'shipment-detail', params: { id } })
        return true
      },
      onRefresh() {
        revision.value++
      },
    })
  : null
const pushState = push?.state
const revision = ref(0)
const liveStatus = ref('unavailable')
const alert = shallowRef<PackageNotification | null>(null)
const drawerOpen = ref(false)
const shipmentNotificationsEnabled = ref(true)
const notificationPermissionRequest = shallowRef<symbol | null>(null)
const notificationSettingMessage = ref('')
const notice = ref('')
const deviceCategory = shallowRef<DeviceCategory>('esp32')
const registrationRequest = shallowRef<DeviceCategory | null>(null)
const guideKind = computed(() => route.meta.guide)
const inFocusedPage = computed(
  () =>
    !!user.value &&
    (route.name === 'shipment-detail' ||
      route.name === 'installation-order' ||
      (isAdmin.value && !!guideKind.value)),
)
const showNavigation = computed(() => !!user.value && onShipmentList.value)
const deviceServices = computed(
  () =>
    services.devices && {
      mode: services.mode,
      devices: services.devices,
    },
)
let disconnect: (() => void) | null = null
let stopNotificationTaps: (() => void) | undefined
let pendingNotificationShipment: NotificationShipmentTarget | null = null
let signingOut = false
function leaveDeviceGuide(register = false) {
  registrationRequest.value = register ? (guideKind.value ?? null) : null
  void router.push({ name: 'devices' })
}
function backFromSection() {
  if (
    router.options.history.state.back === '/shipments' ||
    (route.name === 'settings' &&
      router.options.history.state.settingsOpenedInApp)
  )
    router.back()
  else void router.replace({ name: 'shipments' })
}
function backFromInstallation() {
  if (typeof router.options.history.state.back === 'string') router.back()
  else void router.replace({ name: 'devices' })
}
function focusMain() {
  document.getElementById('main-content')?.focus()
}
function closeDrawer(restoreFocus = true) {
  const wasOpen = drawerOpen.value
  drawerOpen.value = false
  if (wasOpen && restoreFocus) {
    requestAnimationFrame(() =>
      document.querySelector<HTMLButtonElement>('.site-header__menu')?.focus(),
    )
  }
}
function logoutFromDrawer() {
  closeDrawer(false)
  void logout()
}
function shipmentLocation(shipmentId: string) {
  return { name: 'shipment-detail', params: { id: shipmentId } }
}
function openShipment(shipmentId: string) {
  void router.push(shipmentLocation(shipmentId))
}
function openShipmentAlert(shipmentId: string) {
  openShipment(shipmentId)
  alert.value = null
}
function openDeviceNotificationShipment(target: NotificationShipmentTarget) {
  if (!user.value) {
    pendingNotificationShipment = target
    return
  }
  if (user.value.id !== target.accountId) return
  if (
    target.kind === 'report' &&
    alert.value?.shipment_id === target.shipmentId
  )
    alert.value = null
  openShipment(target.shipmentId)
}
function shipmentNotificationKey(userId: string) {
  return `cekrir:${services.mode}:shipment-notifications:${userId}`
}
function readShipmentNotificationSetting(userId: string) {
  try {
    return localStorage.getItem(shipmentNotificationKey(userId)) !== 'off'
  } catch {
    return true
  }
}
async function setShipmentNotifications(enabled: boolean) {
  const accountId = user.value?.id
  if (!accountId || notificationPermissionRequest.value) return
  notificationSettingMessage.value = ''
  if (enabled && push) await push.enable()
  if (enabled && canSendDeviceNotification()) {
    const request = Symbol()
    notificationPermissionRequest.value = request
    try {
      const permitted = await requestNotificationPermission()
      if (notificationPermissionRequest.value !== request) return
      if (!permitted) {
        notificationSettingMessage.value =
          'Izinkan notifikasi Cekrir di pengaturan perangkat untuk mengaktifkan notifikasi paket.'
        return
      }
    } catch {
      if (notificationPermissionRequest.value === request)
        notificationSettingMessage.value =
          'Izin notifikasi perangkat belum dapat diperiksa. Coba lagi.'
      return
    } finally {
      if (notificationPermissionRequest.value === request)
        notificationPermissionRequest.value = null
    }
  }
  if (user.value?.id !== accountId) return
  shipmentNotificationsEnabled.value = enabled
  if (!enabled) alert.value = null
  try {
    localStorage.setItem(
      shipmentNotificationKey(accountId),
      enabled ? 'on' : 'off',
    )
  } catch {
    // Keep the preference for the current session if storage is unavailable.
  }
}
async function logout() {
  if (push && !(await push.beforeLogout())) {
    notice.value = 'Tidak dapat menonaktifkan notifikasi. Coba lagi.'
    return
  }
  signingOut = true
  services.auth.logout()
  signingOut = false
}
const unsubscribe = services.subscribe((next) => {
  const previous = user.value
  user.value = next
  if (!next && previous) {
    notice.value = signingOut
      ? 'Anda telah keluar.'
      : 'Sesi berakhir. Silakan masuk lagi.'
    alert.value = null
    void router.replace(signingOut ? { name: 'login' } : loginRoute(route))
  }
  if (next && !previous) {
    notice.value = ''
    deviceCategory.value = 'esp32'
    registrationRequest.value = null
    const target = pendingNotificationShipment
    pendingNotificationShipment = null
    void router.replace(
      target?.accountId === next.id
        ? shipmentLocation(target.shipmentId)
        : signedInRoute(router, route.query.redirect),
    )
  }
  if (next && previous && route.meta.requiresAdmin && next.role !== 'admin')
    void router.replace({ name: 'shipments' })
})
watch(
  () => user.value?.id,
  (value) => {
    disconnect?.()
    disconnect = null
    alert.value = null
    notificationPermissionRequest.value = null
    notificationSettingMessage.value = ''
    shipmentNotificationsEnabled.value = value
      ? readShipmentNotificationSetting(value)
      : true
    if (value)
      disconnect = services.notifications.connect({
        event(notification) {
          if (shipmentNotificationsEnabled.value) {
            alert.value = notification
            void showPackageNotification(
              value,
              notification,
              () =>
                user.value?.id === value && shipmentNotificationsEnabled.value,
            ).catch(() => undefined)
          }
          revision.value++
        },
        ready() {
          revision.value++
        },
        status(status) {
          liveStatus.value = status
        },
      })
  },
  { immediate: true },
)
watch(
  guideKind,
  (kind) => {
    if (kind) deviceCategory.value = kind
  },
  { immediate: true },
)
watch(
  () => route.fullPath,
  () => {
    closeDrawer(false)
    if (route.name !== 'devices') registrationRequest.value = null
    document.getElementById('main-content')?.focus({ preventScroll: true })
  },
  { flush: 'post' },
)

const screenKey = computed(() => {
  const account = user.value
  if (route.name === 'installation-order')
    return `installation-order:${account?.id}:${locationId.value}`
  return onShipmentList.value || route.name === 'shipment-detail'
    ? `shipments:${account?.id}:${account?.role}`
    : `${String(route.name)}:${account?.id}`
})

const screenBindings = computed(() => {
  const account = user.value
  if (route.name === 'login') return { services }
  if (!account || (route.meta.requiresAdmin && account.role !== 'admin'))
    return null

  switch (route.name) {
    case 'shipments':
    case 'shipment-detail':
      return {
        services,
        user: account,
        id: typeof route.params.id === 'string' ? route.params.id : null,
        revision: revision.value,
        notifiedShipmentId: alert.value?.shipment_id,
        onOpen: openShipment,
        onBack: () => router.push({ name: 'shipments' }),
      }
    case 'devices':
      return {
        category: deviceCategory.value,
        'onUpdate:category': (kind: DeviceCategory) =>
          (deviceCategory.value = kind),
        services: deviceServices.value,
        installationAvailable: Boolean(
          services.installation && locationId.value,
        ),
        user: account,
        registrationRequest: registrationRequest.value,
        onRegistrationHandled: () => (registrationRequest.value = null),
        onSessionExpired: () => services.auth.logout(),
      }
    case 'installation-order':
      return {
        service: locationId.value ? services.installation : undefined,
        mode: services.mode,
        onBack: backFromInstallation,
      }
    case 'esp32-setup':
    case 'bardi-setup':
      return {
        services: deviceGuideServices,
        user: account,
        kind: guideKind.value,
        devices: deviceServices.value?.devices,
        onBack: () => leaveDeviceGuide(),
        onRegister: () => leaveDeviceGuide(true),
        onSessionExpired: () => services.auth.logout(),
      }
    case 'members':
      return { services, currentUserId: account.id }
    case 'settings':
      return {
        services,
        user: account,
        liveStatus: liveStatus.value,
        notifications: shipmentNotificationsEnabled.value,
        checkingNotificationPermission:
          notificationPermissionRequest.value !== null,
        notificationSettingMessage: notificationSettingMessage.value,
        'onUpdate:notifications': setShipmentNotifications,
        onLogout: logout,
      }
    default:
      return null
  }
})
function resume() {
  if (document.visibilityState === 'visible') revision.value++
}
onMounted(() => {
  document.addEventListener('visibilitychange', resume)
  stopNotificationTaps = listenForShipmentNotificationTaps(
    openDeviceNotificationShipment,
  )
})
onUnmounted(() => {
  push?.dispose()
  unsubscribe()
  disconnect?.()
  notificationPermissionRequest.value = null
  stopNotificationTaps?.()
  document.removeEventListener('visibilitychange', resume)
})
</script>
<template>
  <div
    ref="shell"
    :class="
      showIntro
        ? undefined
        : {
            'app-shell': true,
            'api-shell': true,
            'api-shell--auth': !user,
            'api-shell--dashboard':
              user &&
              (onShipmentList || sectionTitle || route.name === 'shipment-detail'),
          }
    "
  >
    <IntroScreen v-if="showIntro" :key="introKey!" @finish="finishIntro" />
    <template v-else>
      <a class="skip-link" href="#main-content" @click.prevent="focusMain"
        >Lewati ke konten</a
      >
      <AppHeader
        v-if="!inFocusedPage"
        :key="user?.id ?? 'signed-out'"
        :signed-in="!!user"
        :section-title="sectionTitle"
        :mode-label="modeLabel"
        :menu-open="drawerOpen"
        @back="backFromSection"
        @menu="drawerOpen = true"
      />
      <p v-if="notice" class="banner" role="status">{{ notice }}</p>
      <aside v-if="pushState?.banner && user" class="banner" role="status">
        Package notification
        <button type="button" @click="push?.tapBanner()">Open</button>
        <button type="button" @click="push?.dismissBanner()">Dismiss</button>
      </aside>
      <ShipmentAlert
        v-if="alert && user && !onShipmentList"
        :notification="alert"
        @open="openShipmentAlert"
        @dismiss="alert = null"
      />
      <main id="main-content" tabindex="-1">
        <RouterView v-slot="{ Component }">
          <component
            :is="Component"
            v-if="Component && screenBindings"
            :key="screenKey"
            v-bind="screenBindings"
          >
            <template v-if="onShipmentList" #after-summary>
              <ShipmentAlert
                v-if="alert"
                :notification="alert"
                @open="openShipmentAlert"
                @dismiss="alert = null"
              />
            </template>
          </component>
        </RouterView>
      </main>
      <div
        v-if="canScrollUp"
        class="scroll-edge scroll-edge--top"
        aria-hidden="true"
      />
      <div
        v-if="canScrollDown"
        class="scroll-edge scroll-edge--bottom"
        aria-hidden="true"
      />
      <AppNavigation
        :open="drawerOpen && showNavigation"
        :is-admin="isAdmin"
        @close="closeDrawer()"
        @logout="logoutFromDrawer"
      />
    </template>
  </div>
</template>

<style scoped>
.scroll-edge {
  position: fixed;
  z-index: 10;
  inset-inline: 0;
  pointer-events: none;
}

.scroll-edge--top {
  inset-block-start: 0;
  block-size: calc(14px + env(safe-area-inset-top, 0px));
  background: linear-gradient(to bottom, rgb(0 0 0 / 22%), transparent);
}

.scroll-edge--bottom {
  inset-block-end: 0;
  block-size: calc(14px + env(safe-area-inset-bottom, 0px));
  background: linear-gradient(to top, rgb(0 0 0 / 22%), transparent);
}
:global(html:has(.api-shell--dashboard)) {
  background: #fffdf4;
}
</style>
