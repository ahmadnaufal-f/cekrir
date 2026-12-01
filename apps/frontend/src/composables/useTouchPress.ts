import { onMounted, onUnmounted, type Ref } from 'vue'

const moveThreshold = 8

export function useTouchPress(shell: Readonly<Ref<HTMLElement | null>>) {
  const listeners = new AbortController()
  let press: {
    target: Element
    pointerId: number
    x: number
    y: number
  } | null = null

  function clearPress() {
    press?.target.removeAttribute('data-pressed')
    press = null
  }

  function onPointerDown(event: PointerEvent) {
    clearPress()
    if (
      (event.pointerType !== 'touch' && event.pointerType !== 'pen') ||
      !event.isPrimary ||
      event.button !== 0 ||
      !(event.target instanceof Element)
    )
      return

    const target = event.target.closest('button, a[href], select, summary')
    if (
      !target ||
      !shell.value?.contains(target) ||
      target.matches(':disabled, [aria-disabled="true"]')
    )
      return

    // Touch browsers can defer :active until after the tap gesture.
    press = {
      target,
      pointerId: event.pointerId,
      x: event.clientX,
      y: event.clientY,
    }
    target.setAttribute('data-pressed', '')
  }

  function onPointerMove(event: PointerEvent) {
    if (press?.pointerId !== event.pointerId) return
    const distance = Math.max(
      Math.abs(event.clientX - press.x),
      Math.abs(event.clientY - press.y),
    )
    if (distance >= moveThreshold) clearPress()
  }

  function onPointerEnd(event: PointerEvent) {
    if (press?.pointerId === event.pointerId) clearPress()
  }

  onMounted(() => {
    const options = { capture: true, passive: true, signal: listeners.signal }
    window.addEventListener('pointerdown', onPointerDown, options)
    window.addEventListener('pointermove', onPointerMove, options)
    window.addEventListener('pointerup', onPointerEnd, options)
    window.addEventListener('pointercancel', onPointerEnd, options)
    window.addEventListener('contextmenu', clearPress, options)
    window.addEventListener('blur', clearPress, { signal: listeners.signal })
  })

  onUnmounted(() => {
    listeners.abort()
    clearPress()
  })
}
