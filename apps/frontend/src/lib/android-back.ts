import { App } from '@capacitor/app'
import { Capacitor } from '@capacitor/core'
import type { Router } from 'vue-router'

export async function registerAndroidBackButton(router: Router) {
  if (Capacitor.getPlatform() !== 'android') return

  await App.addListener('backButton', () => {
    const dialog = document.querySelector('dialog[open]')
    if (dialog) {
      dialog.dispatchEvent(new Event('cancel', { cancelable: true }))
      return
    }

    const intro = document.querySelector('#intro-screen')
    if (intro) {
      intro.dispatchEvent(new Event('cekrir-back'))
      return
    }

    if (typeof router.options.history.state.back === 'string') {
      router.back()
      return
    }

    const route = router.currentRoute.value
    if (route.meta.guide || route.name === 'installation-order') {
      void router.replace({ name: 'devices' })
    } else if (
      ['shipment-detail', 'settings', 'devices', 'members'].includes(
        String(route.name),
      )
    ) {
      void router.replace({ name: 'shipments' })
    } else {
      void App.minimizeApp()
    }
  })
}
