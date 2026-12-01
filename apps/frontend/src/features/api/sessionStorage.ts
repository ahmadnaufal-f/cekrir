import { registerPlugin } from '@capacitor/core'
import type { TokenPair } from './contracts'

export interface StoredSession {
  base: string
  pair: TokenPair
  expiresAt: number
  refreshExpiresAt: number
}

export interface SessionStorage {
  read(): Promise<StoredSession | null>
  write(session: StoredSession | null): Promise<void>
}

const secureSession = registerPlugin<{
  read(): Promise<{ value?: string }>
  write(options: { value: string }): Promise<void>
  clear(): Promise<void>
}>('SecureSession')

export const androidSessionStorage: SessionStorage = {
  async read() {
    const { value } = await secureSession.read()
    return value ? JSON.parse(value) : null
  },
  write(session) {
    return session
      ? secureSession.write({ value: JSON.stringify(session) })
      : secureSession.clear()
  },
}
