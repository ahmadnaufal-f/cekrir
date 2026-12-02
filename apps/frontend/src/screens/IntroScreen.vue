<script setup lang="ts">
import { defineAsyncComponent, onMounted, ref, useTemplateRef } from 'vue'

const IntroAnimation = defineAsyncComponent(
  () => import('../components/IntroAnimation.vue'),
)
const emit = defineEmits<{ finish: [] }>()
const screen = useTemplateRef<HTMLElement>('screen')
onMounted(() => screen.value?.focus({ preventScroll: true }))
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
  <main
    id="intro-screen"
    class="intro-screen"
    ref="screen"
    tabindex="-1"
    aria-label="Selamat datang di Cekrir"
    @keydown.esc="emit('finish')"
    @cekrir-back="emit('finish')"
  >
    <div class="intro-layout">
      <header>
        <span class="brand"
          ><img src="/package.svg" alt="" width="40" height="40" /><span
            >Cekrir<span class="brand__dot">.</span></span
          ></span
        >
        <button
          class="button button--quiet"
          type="button"
          @click="emit('finish')"
        >
          Lewati
        </button>
      </header>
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
          <h1>{{ slides[index].title }}</h1>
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
          @click="index === slides.length - 1 ? emit('finish') : index++"
        >
          {{ index === slides.length - 1 ? 'Mulai' : 'Berikutnya' }}
        </button>
      </div>
    </div>
  </main>
</template>

<style scoped>
.intro-screen {
  background: #f6f7f2;
  color: #233d37;
  outline: none;
  padding: max(1rem, env(safe-area-inset-top))
    max(1.5rem, env(safe-area-inset-right))
    max(1.5rem, env(safe-area-inset-bottom))
    max(1.5rem, env(safe-area-inset-left));
  min-height: 100vh;
  min-height: 100dvh;
  display: grid;
}
.intro-layout {
  width: min(100%, 34rem);
  margin-inline: auto;
  display: flex;
  flex-direction: column;
  gap: 1.5rem;
}
header,
.intro-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
}
.intro-slide {
  flex: 1;
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: clamp(1rem, 4vh, 2.5rem);
  touch-action: pan-y;
}
.intro-slide small {
  color: #53675a;
  font-weight: 600;
}
.intro-slide h1 {
  font-size: clamp(1.75rem, 5vw, 2.5rem);
  line-height: 1.15;
  margin: 0.5rem 0;
}
.intro-slide p {
  line-height: 1.55;
  color: #43594c;
}
.intro-actions .button {
  min-height: 48px;
}
.intro-actions .button--primary {
  flex: 1;
  justify-content: center;
}
@media (orientation: landscape) and (max-height: 560px) {
  .intro-layout {
    width: min(100%, 60rem);
    gap: 0.75rem;
  }
  .intro-slide {
    display: grid;
    grid-template-columns: 1fr 1fr;
    align-items: center;
  }
  .intro-actions {
    align-self: end;
    min-width: 12rem;
  }
}
</style>
