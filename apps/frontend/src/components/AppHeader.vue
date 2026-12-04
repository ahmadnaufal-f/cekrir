<script setup lang="ts">
import { onMounted, onUnmounted, shallowRef } from 'vue'
import AppIcon from './AppIcon.vue'
import BackButton from './BackButton.vue'

defineProps<{
  sectionTitle: string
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
    class="site-header sticky-header"
    :class="{
      'site-header--floating': scrolled,
      'site-header--section': sectionTitle,
    }"
  >
    <BackButton
      v-if="sectionTitle"
      class="site-header__back"
      @click="emit('back')"
    />
    <button
      v-else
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
    <h1 v-if="sectionTitle">{{ sectionTitle }}</h1>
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
.site-header__menu {
  border: 1px solid transparent;
  pointer-events: auto;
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
  .site-header__menu:hover {
    background: #e9eedf;
  }
}
</style>
