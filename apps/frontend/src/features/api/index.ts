import { liveApi } from './client'
import type { ApiServices } from './contracts'
export async function createShipmentServices(): Promise<ApiServices> {
  if (
    import.meta.env.MODE === 'android-mock' ||
    (import.meta.env.DEV && import.meta.env.VITE_APP_MODE === 'mock')
  ) {
    const { createApiMock } = await import('./mock')
    const params = new URLSearchParams(globalThis.location?.search)
    return createApiMock({
      simulateDetection: params.get('simulateDetection') === '1',
      emptyDevices: params.get('emptyDevices') === '1',
    })
  }
  await liveApi.restoreSession()
  return liveApi
}
