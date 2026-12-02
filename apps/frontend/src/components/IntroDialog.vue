<script lang="ts">
const sessionSeen = new Set<string>()
</script>

<script setup lang="ts">
import { defineAsyncComponent, ref } from 'vue'
import AppDialog from './AppDialog.vue'

const IntroAnimation = defineAsyncComponent(
  () => import('./IntroAnimation.vue'),
)
const props = defineProps<{ storageKey: string }>()
const slides = [
  {
    title: 'Lacak paket Anda',
    copy: 'Tambahkan nomor resi untuk melihat perjalanan paket dalam satu daftar.',
    start: 0,
    end: 299,
  },
  {
    title: 'Hubungkan perangkat',
    copy: 'Pemindai membaca resi saat paket tiba dan kamera CCTV merekam proses penerimaan.',
    start: 300,
    end: 599,
  },
  {
    title: 'Ketahui saat paket tiba',
    copy: 'Buka notifikasi untuk melihat detail paket yang diterima.',
    start: 600,
    end: 899,
  },
]
const index = ref(0)
const open = ref(!sessionSeen.has(props.storageKey))
try {
  if (localStorage.getItem(props.storageKey) === '1') open.value = false
} catch {
  // Keep first-launch behavior within the session when storage is unavailable.
}

function finish() {
  open.value = false
  sessionSeen.add(props.storageKey)
  try {
    localStorage.setItem(props.storageKey, '1')
  } catch {
    // The session record also covers browsers with storage disabled.
  }
}

let touch: Touch | undefined
function swipe(event: TouchEvent) {
  const start = touch
  touch = undefined
  const end = event.changedTouches[0]
  if (!start || !end || end.identifier !== start.identifier) return
  const dx = end.clientX - start.clientX
  if (
    Math.abs(dx) < 40 ||
    Math.abs(dx) <= Math.abs(end.clientY - start.clientY)
  )
    return
  index.value = Math.max(
    0,
    Math.min(slides.length - 1, index.value + (dx < 0 ? 1 : -1)),
  )
}
</script>

<template>
  <AppDialog v-if="open" title="Selamat datang di Cekrir" @close="finish">
    <div
      class="intro-slide"
      @touchstart.passive="
        touch = $event.touches.length === 1 ? $event.touches[0] : undefined
      "
      @touchend.passive="swipe"
      @touchcancel="touch = undefined"
    >
      <IntroAnimation :start="slides[index].start" :end="slides[index].end" />
      <div aria-live="polite" aria-atomic="true">
        <small>Langkah {{ index + 1 }} dari {{ slides.length }}</small>
        <h3>{{ slides[index].title }}</h3>
        <p>{{ slides[index].copy }}</p>
      </div>
    </div>
    <div class="intro-actions">
      <button
        v-if="index > 0"
        type="button"
        class="button button--quiet"
        @click="index--"
      >
        Kembali
      </button>
      <button
        type="button"
        class="button button--primary"
        @click="index === slides.length - 1 ? finish() : index++"
      >
        {{ index === slides.length - 1 ? 'Mulai' : 'Berikutnya' }}
      </button>
    </div>
  </AppDialog>
</template>

<style scoped>
.intro-slide {
  touch-action: pan-y;
}
.intro-slide small,
.intro-slide p {
  color: var(--muted);
}
.intro-slide h3 {
  margin: 6px 0;
}
.intro-slide p {
  line-height: 1.5;
  margin: 0 0 18px;
}
.intro-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
.intro-actions .button {
  min-height: 44px;
}
</style>
