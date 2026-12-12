<script setup lang="ts">
import { onMounted, onBeforeUnmount, useTemplateRef, watch } from 'vue'
import { DotLottie } from '@lottiefiles/dotlottie-web'
import wasmUrl from '@lottiefiles/dotlottie-web/dotlottie-player.wasm?url'
import introUrl from '../assets/delivery-intro.lottie?url'

const props = defineProps<{ start: number; end: number; paused?: boolean }>()
const canvas = useTemplateRef<HTMLCanvasElement>('canvas')
const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
let player: DotLottie | undefined

function playSlide() {
  if (!player?.isLoaded) return
  player.setSegment(props.start, props.end)
  player.setFrame(motion.matches ? props.end : props.start)
  if (motion.matches || props.paused) player.pause()
  else player.play()
}

function syncPlayback() {
  if (props.paused || motion.matches) player?.pause()
  else player?.play()
}

onMounted(() => {
  if (!canvas.value) return
  DotLottie.setWasmUrl(wasmUrl)
  player = new DotLottie({ canvas: canvas.value, src: introUrl, loop: true })
  player.addEventListener('load', playSlide)
  motion.addEventListener('change', playSlide)
})
watch(() => props.start, playSlide)
watch(() => props.paused, syncPlayback)
onBeforeUnmount(() => {
  motion.removeEventListener('change', playSlide)
  player?.destroy()
})
</script>

<template>
  <canvas ref="canvas" aria-hidden="true" />
</template>

<style scoped>
canvas {
  display: block;
  width: min(100%, 50dvh, 30rem);
  aspect-ratio: 1;
  margin: 0 auto;
}
@media (orientation: portrait) and (max-height: 660px) {
  canvas {
    width: min(100%, 35dvh);
  }
}
</style>
