<script setup lang="ts">
import { onMounted, onBeforeUnmount, useTemplateRef, watch } from 'vue'
import { DotLottie } from '@lottiefiles/dotlottie-web'
import wasmUrl from '@lottiefiles/dotlottie-web/dotlottie-player.wasm?url'
import introUrl from '../assets/delivery-intro.lottie?url'

const props = defineProps<{ start: number; end: number }>()
const canvas = useTemplateRef<HTMLCanvasElement>('canvas')
const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
let player: DotLottie | undefined

function playSlide() {
  if (!player?.isLoaded) return
  player.setSegment(props.start, props.end)
  player.setFrame(motion.matches ? props.end : props.start)
  if (motion.matches) player.pause()
  else player.play()
}

onMounted(() => {
  if (!canvas.value) return
  DotLottie.setWasmUrl(wasmUrl)
  player = new DotLottie({ canvas: canvas.value, src: introUrl, loop: true })
  player.addEventListener('load', playSlide)
  motion.addEventListener('change', playSlide)
})
watch(() => props.start, playSlide)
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
  width: min(100%, 32dvh, 18rem);
  aspect-ratio: 1;
  margin: 0 auto 12px;
}
</style>
