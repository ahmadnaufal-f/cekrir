import { App } from '@capacitor/app'
import { Capacitor } from '@capacitor/core'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { registerAndroidBackButton } from './android-back'

vi.mock('@capacitor/app', () => ({
  App: { addListener: vi.fn(), minimizeApp: vi.fn() },
}))

vi.mock('@capacitor/core', () => ({
  Capacitor: { getPlatform: vi.fn() },
}))

const querySelector = vi.fn()

beforeEach(() => {
  vi.resetAllMocks()
  vi.mocked(Capacitor.getPlatform).mockReturnValue('android')
  vi.stubGlobal('document', { querySelector })
})

afterEach(() => vi.unstubAllGlobals())

async function setupRouter() {
  const history = createMemoryHistory()
  const router = createRouter({
    history,
    routes: [
      { path: '/shipments', name: 'shipments', component: {} },
      { path: '/shipments/:id', name: 'shipment-detail', component: {} },
      { path: '/settings', name: 'settings', component: {} },
      { path: '/devices', name: 'devices', component: {} },
      { path: '/members', name: 'members', component: {} },
      {
        path: '/devices/setup/esp32',
        component: {},
        meta: { guide: 'esp32' },
      },
    ],
  })
  await registerAndroidBackButton(router)
  return { router, history }
}

function pressBack() {
  expect(App.addListener).toHaveBeenCalledWith(
    'backButton',
    expect.any(Function),
  )
  // Deliberately report no WebView history to exercise the Vue Router history.
  vi.mocked(App.addListener).mock.calls[0]![1]({ canGoBack: false })
}

describe('Android Back', () => {
  it('returns to the previous route using Vue Router history', async () => {
    const { router, history } = await setupRouter()
    await router.push('/devices')
    await router.push('/settings')
    // Hash history stores the previous route here. Memory history omits it.
    history.state.back = '/devices'

    pressBack()

    await vi.waitFor(() =>
      expect(router.currentRoute.value.name).toBe('devices'),
    )
    expect(App.minimizeApp).not.toHaveBeenCalled()
  })

  it.each([
    ['/shipments/123', 'shipments'],
    ['/settings', 'shipments'],
    ['/devices', 'shipments'],
    ['/members', 'shipments'],
    ['/devices/setup/esp32', 'devices'],
  ])('returns from a direct entry at %s to %s', async (path, parent) => {
    const { router } = await setupRouter()
    await router.push(path)

    pressBack()

    await vi.waitFor(() => expect(router.currentRoute.value.name).toBe(parent))
    expect(App.minimizeApp).not.toHaveBeenCalled()
  })

  it('lets an open dialog handle Back before leaving the page', async () => {
    const { router } = await setupRouter()
    await router.push('/shipments')
    const dialog = new EventTarget()
    const cancel = vi.fn()
    dialog.addEventListener('cancel', cancel)
    querySelector.mockReturnValue(dialog)

    pressBack()

    expect(cancel).toHaveBeenCalledOnce()
    expect(App.minimizeApp).not.toHaveBeenCalled()
  })

  it('dismisses the intro before leaving shipments', async () => {
    const { router } = await setupRouter()
    await router.push('/shipments')
    const intro = new EventTarget()
    const finish = vi.fn()
    intro.addEventListener('cekrir-back', finish)
    querySelector.mockImplementation((selector) =>
      selector === '#intro-screen' ? intro : null,
    )

    pressBack()

    expect(finish).toHaveBeenCalledOnce()
    expect(App.minimizeApp).not.toHaveBeenCalled()
  })

  it('backgrounds the app when Back is pressed at the root', async () => {
    const { router } = await setupRouter()
    await router.push('/shipments')

    pressBack()

    expect(App.minimizeApp).toHaveBeenCalledOnce()
  })

  it('does not register on the web', async () => {
    vi.mocked(Capacitor.getPlatform).mockReturnValue('web')
    await setupRouter()
    expect(App.addListener).not.toHaveBeenCalled()
  })
})
