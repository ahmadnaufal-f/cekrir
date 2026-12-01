import type { DeviceInventory } from '../types/app'
import type { DeviceCategory } from '../types/device-ui'

export function hasNoInstalledDevices(inventory: DeviceInventory): boolean {
  // A live ESP32 ID can be provisioned before any hardware has connected.
  const esp32Installed = inventory.esp32Installed ?? inventory.esp32 !== null
  return !esp32Installed && inventory.cameras.length === 0
}

/** Saved setup only: this never implies a working hardware connection. */
export function isDeviceSetupComplete(
  inventory: DeviceInventory,
  category: DeviceCategory,
): boolean {
  if (category === 'esp32') return inventory.esp32 !== null
  return (
    inventory.cameras.length > 0 &&
    inventory.cameras.some(
      (camera) => camera.id === inventory.selectedDeliveryCameraId,
    ) &&
    inventory.cameras.every(
      (camera) => camera.configurationState === 'configured',
    )
  )
}
