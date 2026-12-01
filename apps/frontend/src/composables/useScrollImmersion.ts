import { onMounted, onUnmounted, ref, watch, type Ref } from 'vue'

const scrollIdleDelay = 180

export function useScrollImmersion(
  shell: Readonly<Ref<HTMLElement | null>>,
  routePath: () => string,
) {
  const canScrollUp = ref(false)
  const canScrollDown = ref(false)
  const scrolling = ref(false)
  let previousScrollTop = 0
  let idleTimer: number | undefined
  let routeFrame: number | undefined
  let resizeObserver: ResizeObserver | undefined

  function updateEdges() {
    const root = document.scrollingElement
    const maxScrollTop = root ? root.scrollHeight - root.clientHeight : 0
    const scrollTop = Math.max(0, Math.min(root?.scrollTop ?? 0, maxScrollTop))

    canScrollUp.value = scrollTop > 0
    // The viewport and document heights are rounded, but scrollTop can be fractional.
    canScrollDown.value = Math.ceil(scrollTop) < maxScrollTop
    return scrollTop
  }

  function endScroll() {
    window.clearTimeout(idleTimer)
    scrolling.value = false
  }

  function onScroll() {
    const scrollTop = updateEdges()
    if (scrollTop !== previousScrollTop && routeFrame === undefined) {
      scrolling.value = true
      if (!('onscrollend' in document)) {
        window.clearTimeout(idleTimer)
        idleTimer = window.setTimeout(endScroll, scrollIdleDelay)
      }
    }
    previousScrollTop = scrollTop
  }

  watch(
    routePath,
    () => {
      endScroll()
      if (routeFrame !== undefined) window.cancelAnimationFrame(routeFrame)
      // Vue Router resets document scroll after rendering the next route.
      routeFrame = window.requestAnimationFrame(() => {
        previousScrollTop = updateEdges()
        routeFrame = undefined
      })
    },
    { flush: 'post' },
  )

  onMounted(() => {
    previousScrollTop = updateEdges()
    window.addEventListener('scroll', onScroll, { passive: true })
    document.addEventListener('scrollend', endScroll)
    window.addEventListener('resize', updateEdges)
    if (shell.value && typeof ResizeObserver !== 'undefined') {
      resizeObserver = new ResizeObserver(updateEdges)
      resizeObserver.observe(shell.value, { box: 'border-box' })
    }
  })

  onUnmounted(() => {
    window.clearTimeout(idleTimer)
    if (routeFrame !== undefined) window.cancelAnimationFrame(routeFrame)
    resizeObserver?.disconnect()
    window.removeEventListener('scroll', onScroll)
    document.removeEventListener('scrollend', endScroll)
    window.removeEventListener('resize', updateEdges)
  })

  return { canScrollUp, canScrollDown, scrolling }
}
