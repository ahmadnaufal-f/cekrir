<script setup lang="ts">
import {
  defineAsyncComponent,
  onBeforeUnmount,
  onMounted,
  ref,
  useTemplateRef,
} from 'vue'

const IntroAnimation = defineAsyncComponent(
  () => import('../components/IntroAnimation.vue'),
)
const emit = defineEmits<{ finish: [] }>()
const screen = useTemplateRef<HTMLElement>('screen')
const isVisible = ref(!document.hidden)
function syncVisibility() {
  isVisible.value = !document.hidden
}
onMounted(() => {
  screen.value?.focus({ preventScroll: true })
  document.addEventListener('visibilitychange', syncVisibility)
})
onBeforeUnmount(() => {
  document.removeEventListener('visibilitychange', syncVisibility)
  cancelTouch()
})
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
const isTouchHeld = ref(false)
function onProgressEnd(stepIndex: number) {
  if (stepIndex !== index.value) return
  if (index.value === slides.length - 1) emit('finish')
  else index.value++
}
let touch: Touch | undefined
let touchStartedAt = 0
let touchTarget: EventTarget | null = null
let holdTimer: ReturnType<typeof setTimeout> | undefined
function startTouch(event: TouchEvent) {
  const target = event.target
  if (
    target instanceof Element &&
    target.closest('button, a, input, textarea, select')
  ) {
    touch = undefined
    return
  }
  touch = event.touches.length === 1 ? event.touches[0] : undefined
  if (!touch) return
  touchStartedAt = Date.now()
  touchTarget = target
  holdTimer = setTimeout(() => {
    isTouchHeld.value = true
  }, 250)
}
function endTouch(event: TouchEvent) {
  const start = touch
  touch = undefined
  if (holdTimer) clearTimeout(holdTimer)
  holdTimer = undefined
  const duration = Date.now() - touchStartedAt
  const wasHeld = isTouchHeld.value
  isTouchHeld.value = false
  const end = event.changedTouches[0]
  if (!start || !end || end.identifier !== start.identifier) {
    touchTarget = null
    return
  }
  if (
    touchTarget instanceof Element &&
    touchTarget.closest('button, a, input, textarea, select')
  ) {
    touchTarget = null
    return
  }
  touchTarget = null
  const dx = end.clientX - start.clientX
  const dy = end.clientY - start.clientY
  if (Math.abs(dx) >= 40 && Math.abs(dx) > Math.abs(dy)) {
    index.value = Math.max(
      0,
      Math.min(slides.length - 1, index.value + (dx < 0 ? 1 : -1)),
    )
    return
  }
  if (wasHeld || duration >= 250 || Math.abs(dx) >= 40 || Math.abs(dy) >= 40)
    return
  if (end.clientX < window.innerWidth / 2) {
    if (index.value > 0) index.value--
  } else if (index.value === slides.length - 1) emit('finish')
  else index.value++
}
function cancelTouch() {
  touch = undefined
  touchTarget = null
  if (holdTimer) clearTimeout(holdTimer)
  holdTimer = undefined
  isTouchHeld.value = false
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
    @keydown.left="index = Math.max(0, index - 1)"
    @keydown.right="index = Math.min(slides.length - 1, index + 1)"
    @cekrir-back="emit('finish')"
    @touchstart.passive="startTouch"
    @touchend.passive="endTouch"
    @touchcancel="cancelTouch"
  >
    <div class="intro-layout">
      <header class="intro-header">
        <div
          class="intro-progress"
          role="progressbar"
          aria-label="Kemajuan pengenalan"
          aria-valuemin="1"
          :aria-valuemax="slides.length"
          :aria-valuenow="index + 1"
          :aria-valuetext="`Langkah ${index + 1} dari ${slides.length}`"
        >
          <span
            v-for="(_, stepIndex) in slides"
            :key="stepIndex"
            class="intro-progress__bar"
            aria-hidden="true"
          >
            <span
              class="intro-progress__fill"
              :class="{
                'intro-progress__fill--complete': stepIndex < index,
                'intro-progress__fill--current': stepIndex === index,
              }"
              :style="{
                animationPlayState:
                  isVisible && !isTouchHeld ? 'running' : 'paused',
              }"
              @animationend="onProgressEnd(stepIndex)"
            />
          </span>
        </div>
        <div class="intro-header__controls">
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
        </div>
      </header>
      <div class="intro-slide">
        <IntroAnimation
          :start="slides[index].start"
          :end="slides[index].end"
          :paused="!isVisible || isTouchHeld"
        />
        <div aria-live="polite" aria-atomic="true">
          <small>Langkah {{ index + 1 }} dari {{ slides.length }}</small>
          <h1>{{ slides[index].title }}</h1>
          <p>{{ slides[index].copy }}</p>
        </div>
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
.intro-header {
  display: grid;
  gap: 0.75rem;
}
.intro-progress {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.375rem;
}
.intro-progress__bar {
  height: 0.25rem;
  overflow: hidden;
  border-radius: 999px;
  background: #d5dfd5;
}
.intro-progress__fill {
  display: block;
  width: 100%;
  height: 100%;
  border-radius: inherit;
  background: #2f6b53;
  transform: scaleX(0);
  transform-origin: left;
}
.intro-progress__fill--complete {
  transform: scaleX(1);
}
.intro-progress__fill--current {
  animation: intro-fill 4s linear forwards;
}
@keyframes intro-fill {
  to {
    transform: scaleX(1);
  }
}
.intro-header__controls {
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
@media (prefers-reduced-motion: reduce) {
  .intro-progress__fill--current {
    transform: scaleX(1);
    animation-name: intro-hold;
  }
  @keyframes intro-hold {
    to {
      opacity: 1;
    }
  }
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
}
</style>
