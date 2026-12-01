import { effectScope } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type {
  InstallationOrder,
  InstallationQuote,
  InstallationService,
} from '../features/installation/contracts'
import { ServiceError } from '../services/contracts'
import { useInstallationOrder } from './useInstallationOrder'

const quote: InstallationQuote = {
  id: 'quote-1',
  amount: 100_000,
  currency: 'IDR',
  expires_at: '2099-01-01T00:00:00.000Z',
}

const pendingOrder: InstallationOrder = {
  id: 'order-1',
  amount: 100_000,
  currency: 'IDR',
  status: 'pending',
  checkout_url: 'https://pay.example/checkout',
}

const validAddress = {
  recipient_name: '  Sari  ',
  phone: '+628123456789',
  street_address: 'Jalan Mawar 1',
  city: 'Bandung',
  province: 'Jawa Barat',
  postal_code: '40123',
}

async function settle() {
  await Promise.resolve()
  await Promise.resolve()
}

function makeService(overrides: Partial<InstallationService> = {}) {
  return {
    quote: vi.fn<InstallationService['quote']>().mockResolvedValue(quote),
    current: vi.fn<InstallationService['current']>().mockResolvedValue(null),
    createOrder: vi
      .fn<InstallationService['createOrder']>()
      .mockResolvedValue(pendingOrder),
    getOrder: vi
      .fn<InstallationService['getOrder']>()
      .mockResolvedValue(pendingOrder),
    ...overrides,
  } satisfies InstallationService
}

describe('useInstallationOrder', () => {
  afterEach(() => vi.restoreAllMocks())

  it('validates the address before requesting a quote', async () => {
    const service = makeService()
    const scope = effectScope()
    const state = scope.run(() => useInstallationOrder(service, 'live'))!
    await settle()

    await state.checkAddress()
    expect(service.quote).not.toHaveBeenCalled()
    expect(state.fieldErrors.value.recipient_name).toBeTruthy()

    Object.assign(state.address, validAddress)
    await state.checkAddress()
    expect(service.quote).toHaveBeenCalledOnce()
    expect(vi.mocked(service.quote).mock.calls[0][0].recipient_name).toBe(
      'Sari',
    )
    scope.stop()
  })

  it('recovers checkout failure with a current lookup and reuses the same quote key', async () => {
    const service = makeService({
      createOrder: vi
        .fn()
        .mockRejectedValueOnce(new ServiceError('network', 'Network error', 0))
        .mockResolvedValueOnce(pendingOrder),
    })
    const scope = effectScope()
    const state = scope.run(() => useInstallationOrder(service, 'live'))!
    await settle()
    Object.assign(state.address, validAddress)
    await state.checkAddress()

    const key = '00000000-0000-4000-8000-000000000001'
    const uuid = vi.spyOn(crypto, 'randomUUID').mockReturnValue(key)
    await state.createOrder()
    expect(state.order.value).toBeNull()
    expect(service.createOrder).toHaveBeenCalledWith(
      'quote-1',
      key,
      expect.any(AbortSignal),
    )

    vi.mocked(service.current).mockResolvedValueOnce(null)
    await state.createOrder()
    expect(service.current).toHaveBeenCalledTimes(2) // initial restore, then retry lookup
    expect(
      vi
        .mocked(service.createOrder)
        .mock.calls.map(([id, retryKey]) => [id, retryKey]),
    ).toEqual([
      ['quote-1', key],
      ['quote-1', key],
    ])
    expect(state.order.value).toEqual(pendingOrder)
    expect(uuid).toHaveBeenCalledOnce()
    scope.stop()
  })

  it('uses an existing current order after a checkout conflict without creating another payment', async () => {
    const service = makeService({
      createOrder: vi
        .fn()
        .mockRejectedValue(
          new ServiceError('conflict', 'Already created', 409),
        ),
      current: vi
        .fn()
        .mockResolvedValueOnce(null)
        .mockResolvedValueOnce(pendingOrder),
    })
    const scope = effectScope()
    const state = scope.run(() => useInstallationOrder(service, 'live'))!
    await settle()
    Object.assign(state.address, validAddress)
    await state.checkAddress()
    await state.createOrder()

    expect(service.createOrder).toHaveBeenCalledOnce()
    expect(service.current).toHaveBeenCalledTimes(2)
    expect(state.order.value).toEqual(pendingOrder)
    scope.stop()
  })
})
