<script setup lang="ts">
import { onMounted, onUnmounted, shallowRef } from 'vue'
import { RouterLink } from 'vue-router'
import AppIcon from './AppIcon.vue'
import BackButton from './BackButton.vue'

const brandIcon = import.meta.env.BASE_URL + 'cekrir-icon.webp'

defineProps<{
  signedIn: boolean
  sectionTitle: string
  modeLabel: string
  menuOpen: boolean
}>()
const emit = defineEmits<{
  back: []
  menu: []
}>()
const scrolled = shallowRef(false)
function updateScroll() {
  scrolled.value = window.scrollY > 0
}
onMounted(() => {
  updateScroll()
  window.addEventListener('scroll', updateScroll, { passive: true })
})
onUnmounted(() => {
  window.removeEventListener('scroll', updateScroll)
})
</script>

<template>
  <header
    class="site-header"
    :class="{
      'sticky-header': signedIn,
      'site-header--floating': signedIn && scrolled,
      'site-header--section': sectionTitle,
    }"
  >
    <BackButton
      v-if="sectionTitle"
      class="site-header__back"
      @click="emit('back')"
    />
    <button
      v-else-if="signedIn"
      type="button"
      class="site-header__menu"
      aria-label="Buka navigasi"
      aria-haspopup="dialog"
      aria-controls="app-navigation-drawer"
      :aria-expanded="menuOpen"
      @click="emit('menu')"
    >
      <AppIcon name="menu" />
    </button>
    <RouterLink
      v-else
      class="brand"
      :to="{ name: signedIn ? 'shipments' : 'login' }"
      aria-label="Cekrir"
    >
      <img class="brand__icon" :src="brandIcon" width="28" height="28" alt="" />
      <span>cekrir<span class="brand__dot">.</span></span>
    </RouterLink>
    <h1 v-if="sectionTitle">{{ sectionTitle }}</h1>
    <p v-if="!signedIn" class="mode-label site-header__mode">{{ modeLabel }}</p>
  </header>
</template>

<style scoped>
.site-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: calc(48px + 2 * var(--app-header-padding));
  gap: 12px;
  padding-block: var(--app-header-padding);
  pointer-events: none;
}
.site-header--section {
  justify-content: flex-start;
  gap: 6px;
  background: #fffdf4;
}
.site-header--section h1 {
  margin: 0;
  font-size: 1.3rem;
  letter-spacing: -0.025em;
}
.site-header--section .site-header__back {
  background: transparent;
  border-color: transparent;
  box-shadow: none;
}
.brand,
.site-header__menu {
  border: 1px solid transparent;
  pointer-events: auto;
}
.brand {
  min-height: 48px;
  padding-inline: 12px;
  margin-inline-start: -12px;
  border-radius: 999px;
  line-height: 1.15;
}
.site-header__mode {
  max-width: 50%;
  text-align: end;
}
.site-header__menu {
  display: grid;
  width: 48px;
  height: 48px;
  flex: none;
  place-items: center;
  padding: 0;
  border-color: transparent;
  border-radius: 50%;
  background: transparent;
  color: #064b36;
  font-size: 0.875rem;
  font-weight: 650;
  text-decoration: none;
}
.site-header__menu :deep(svg) {
  width: 26px;
  height: 26px;
  stroke-width: 2.5;
}
.site-header__back {
  align-self: start;
  pointer-events: auto;
}
.site-header--floating .brand,
.site-header--floating .site-header__menu {
  border-color: #dce2d8;
  background: #fffefa;
  box-shadow: 0 6px 20px #233d371f;
}
.site-header--floating .site-header__back {
  border-color: #dce2d8;
  box-shadow: 0 6px 20px #233d371f;
}
@media (hover: hover) and (pointer: fine) {
  .brand:hover,
  .site-header__menu:hover {
    background: #e9eedf;
  }
}
@media (prefers-reduced-motion: no-preference) {
  .brand {
    transition:
      background-color var(--motion-feedback) ease,
      border-color var(--motion-feedback) ease,
      box-shadow var(--motion-feedback) ease,
      var(--press-transition);
  }
}
</style>
