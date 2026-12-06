<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { ui } from '../lib/strings'

const props = defineProps<{ open: boolean; isAdmin: boolean }>()
const emit = defineEmits<{ close: []; logout: [] }>()
const route = useRoute()
const dialog = ref<HTMLDialogElement | null>(null)
const brandIcon = import.meta.env.BASE_URL + 'cekrir-icon.webp'
const dashboardAsset = (name: string) =>
  new URL(`../assets/dashboard/${name}.webp`, import.meta.url).href

watch(
  () => props.open,
  async (open) => {
    if (open) {
      await nextTick()
      if (dialog.value && !dialog.value.open) dialog.value.showModal()
    }
  },
)

function close() {
  if (dialog.value?.open) dialog.value.close()
  emit('close')
}
function onCancel(event: Event) {
  event.preventDefault()
  close()
}
function closeOnNavigation() {
  if (props.open) close()
}
watch(() => route.fullPath, closeOnNavigation)
onBeforeUnmount(() => {
  document.body.style.removeProperty('overflow')
})
watch(
  () => props.open,
  (open) => {
    document.body.style.overflow = open ? 'hidden' : ''
  },
)
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="drawer-layer">
      <dialog
        id="app-navigation-drawer"
        ref="dialog"
        class="app-navigation"
        aria-modal="true"
        aria-label="Navigasi utama"
        @cancel="onCancel"
        @click.self="close"
      >
        <div class="app-navigation__content">
          <RouterLink
            class="app-navigation__brand"
            :to="{ name: 'shipments' }"
            @click="closeOnNavigation"
          >
            <img :src="brandIcon" width="48" height="48" alt="" />
            <span>cekrir<span class="app-navigation__dot">.</span></span>
          </RouterLink>

          <nav class="app-navigation__links" aria-label="Halaman">
            <RouterLink
              v-if="isAdmin"
              :to="{ name: 'devices' }"
              class="app-navigation__link"
              @click="closeOnNavigation"
            >
              <img :src="dashboardAsset('perangkat')" alt="" />
              <span>{{ ui.devices }}</span>
            </RouterLink>
            <RouterLink
              v-if="isAdmin"
              :to="{ name: 'members' }"
              class="app-navigation__link"
              @click="closeOnNavigation"
            >
              <img :src="dashboardAsset('anggota')" alt="" />
              <span>{{ ui.members }}</span>
            </RouterLink>
          </nav>

          <div class="app-navigation__bottom">
            <RouterLink
              :to="{ name: 'settings', state: { settingsOpenedInApp: true } }"
              class="app-navigation__link"
              @click="closeOnNavigation"
            >
              <img :src="dashboardAsset('pengaturan')" alt="" />
              <span>Pengaturan</span>
            </RouterLink>
            <button
              type="button"
              class="app-navigation__link"
              @click="emit('logout')"
            >
              <img :src="dashboardAsset('keluar')" alt="" />
              <span>{{ ui.logout }}</span>
            </button>
          </div>
        </div>
      </dialog>
    </div>
  </Teleport>
</template>

<style scoped>
.drawer-layer {
  position: fixed;
  z-index: 100;
  inset: 0;
  pointer-events: none;
}
.app-navigation {
  display: block;
  position: fixed;
  inset: 0 auto 0 0;
  width: min(72vw, 360px);
  min-width: min(280px, calc(100vw - 48px));
  height: 100%;
  max-height: none;
  margin: 0;
  pointer-events: auto;
  padding: env(safe-area-inset-top, 0px) 0 env(safe-area-inset-bottom, 0px);
  border: 0;
  background: #fbf8ef;
  color: #12603f;
  box-shadow: 12px 0 36px rgb(15 33 26 / 16%);
}
.app-navigation::backdrop {
  background: rgb(22 31 27 / 58%);
}
.app-navigation__content {
  display: flex;
  flex-direction: column;
  height: 100%;
  overflow-y: auto;
  padding: 20px clamp(16px, 5vw, 28px);
}
.app-navigation__brand {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 72px;
  margin-bottom: 20px;
  color: #12603f;
  font-family: 'Manrope', sans-serif;
  font-size: clamp(28px, 7vw, 36px);
  font-weight: 800;
  letter-spacing: -1.5px;
  text-decoration: none;
}
.app-navigation__brand img {
  border-radius: 16px;
  width: 72px;
  height: 72px;
  object-fit: contain;
}
.app-navigation__dot {
  color: #ef941d;
}
.app-navigation__links {
  display: grid;
  gap: 4px;
  padding-bottom: 16px;
}
.app-navigation__link {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 52px;
  padding: 8px 4px;
  border: 0;
  border-radius: 12px;
  background: transparent;
  color: #12603f;
  font: inherit;
  font-size: clamp(18px, 5vw, 24px);
  font-weight: 650;
  text-align: start;
  text-decoration: none;
}
.app-navigation__link img {
  width: 32px;
  height: 32px;
  flex: none;
  object-fit: contain;
}
.app-navigation__link[aria-current='page'] {
  background: #e8efdf;
}
.app-navigation__bottom {
  display: grid;
  gap: 4px;
  margin-top: auto;
  padding-top: 12px;
  border-top: 1px solid #c8c89f;
}
@media (hover: hover) and (pointer: fine) {
  .app-navigation__link:hover {
    background: #edf0e4;
  }
}
@media (max-height: 600px) {
  .app-navigation__brand {
    margin-bottom: 12px;
  }
  .app-navigation__content {
    padding-block: 16px;
  }
}
@media (prefers-reduced-motion: no-preference) {
  .app-navigation {
    animation: drawer-in 180ms ease-out both;
  }
  @keyframes drawer-in {
    from {
      transform: translateX(-18px);
      opacity: 0.8;
    }
    to {
      transform: none;
      opacity: 1;
    }
  }
}
</style>
