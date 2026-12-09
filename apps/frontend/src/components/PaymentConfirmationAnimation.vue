<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, useTemplateRef, watch } from 'vue'
import type { DotLottie } from '@lottiefiles/dotlottie-web'
import wasmUrl from '@lottiefiles/dotlottie-web/dotlottie-player.wasm?url'
import animationUrl from '../assets/payment-confirmation.json?url'
import spinnerFrameUrl from '../assets/payment-spinner-frame.webp?inline'
import AppIcon from './AppIcon.vue'

const props = defineProps<{ confirmed: boolean }>()
const initiallyConfirmed = props.confirmed
const loadingCycleMs = 800
const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
const canvas = useTemplateRef<HTMLCanvasElement>('canvas')
const spinnerFrame = useTemplateRef<HTMLImageElement>('spinnerFrame')
const ready = ref(false)
let player: DotLottie | undefined

function seek(marker: 'loading' | 'success', progress = 0) {
  if (!player) return
  player.setMarker(marker)
  const segment = player.segment
  if (segment) {
    const [start, end] = segment
    player.setFrame(start + (end - start) * progress)
  }
}

function playSuccess() {
  if (!player || player.marker === 'success') return
  player.setLoop(false)
  seek('success')
  player.play()
}

function syncPlayback() {
  if (!player?.isLoaded) return

  if (
    motion.matches ||
    initiallyConfirmed ||
    (props.confirmed && !ready.value)
  ) {
    player.pause()
    player.setLoop(false)
    seek(props.confirmed ? 'success' : 'loading', props.confirmed ? 1 : 0)
  } else if (props.confirmed) {
    if (player.marker === 'loading' && player.isPlaying) {
      // Let the arc reach the shared pose before switching segments.
      player.setLoop(false)
    } else {
      playSuccess()
    }
  } else {
    const spinnerTime = spinnerFrame.value?.getAnimations?.()[0]?.currentTime
    const progress =
      typeof spinnerTime === 'number'
        ? (spinnerTime % loadingCycleMs) / loadingCycleMs
        : 0
    player.setLoop(true)
    seek('loading', progress)
    player.play()
  }
}

onMounted(async () => {
  motion.addEventListener('change', syncPlayback)
  const DotLottie = await import('@lottiefiles/dotlottie-web').then(
    (runtime) => runtime.DotLottie,
    () => undefined,
  )
  if (!DotLottie || !canvas.value) return
  DotLottie.setWasmUrl(wasmUrl)
  player = new DotLottie({ canvas: canvas.value, src: animationUrl })
  player.addEventListener('load', () => {
    syncPlayback()
    ready.value = true
  })
  player.addEventListener('renderError', () => {
    ready.value = false
  })
  player.addEventListener('complete', () => {
    if (props.confirmed) playSuccess()
  })
})

watch(() => props.confirmed, syncPlayback)

onBeforeUnmount(() => {
  motion.removeEventListener('change', syncPlayback)
  player?.destroy()
})
</script>

<template>
  <div class="payment-confirmation-animation" aria-hidden="true">
    <canvas ref="canvas" :class="{ 'is-ready': ready }" />
    <template v-if="!ready">
      <AppIcon v-if="confirmed" name="check" />
      <img
        v-else
        ref="spinnerFrame"
        class="payment-confirmation-animation__spinner"
        :src="spinnerFrameUrl"
        :style="{ animationDuration: `${loadingCycleMs}ms` }"
        alt=""
      />
    </template>
  </div>
</template>

<style scoped>
.payment-confirmation-animation {
  display: grid;
  width: min(100%, 176px);
  aspect-ratio: 1;
  place-items: center;
  color: var(--order-accent);
}

canvas,
.payment-confirmation-animation__spinner,
.app-icon {
  grid-area: 1 / 1;
}

canvas {
  display: block;
  width: 100%;
  height: 100%;
  visibility: hidden;
}

canvas.is-ready {
  visibility: visible;
}

.payment-confirmation-animation__spinner {
  display: block;
  width: 100%;
  aspect-ratio: 1;
  transform-origin: 50.93625% 50.54531%;
  animation: payment-spinner-turn linear infinite;
}

@keyframes payment-spinner-turn {
  to {
    transform: rotate(1turn);
  }
}

@media (prefers-reduced-motion: reduce) {
  .payment-confirmation-animation__spinner {
    animation-name: none;
  }
}

.app-icon {
  width: 2.5rem;
  height: 2.5rem;
}
</style>
