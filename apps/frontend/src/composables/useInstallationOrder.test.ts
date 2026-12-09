import { effectScope } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type {
  InstallationOrder,
  InstallationQuote,
  InstallationService,
} from '../features/installation/contracts'
import { createInstallationMock } from '../features/installation/mock'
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
  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it('retries a QRIS image and removes it when the refreshed order is paid', async () => {
    const order: InstallationOrder = {
      ...pendingOrder,
      checkout_url: null,
      qris: {
        order_id: 'qris-order',
        environment: 'sandbox',
        status: 'pending',
      },
    }
    const qris = {
      image: vi
        .fn()
        .mockRejectedValueOnce(new Error('image unavailable'))
        .mockResolvedValueOnce(new Blob(['image'], { type: 'image/png' })),
      refreshStatus: vi.fn().mockResolvedValue(undefined),
    }
    const service = makeService({
      current: vi.fn().mockResolvedValue(order),
      getOrder: vi
        .fn()
        .mockResolvedValue({ ...order, status: 'paid', qris: null }),
      qris,
    })
    const createObjectURL = vi
      .spyOn(URL, 'createObjectURL')
      .mockReturnValue('blob:qris')
    const revokeObjectURL = vi.spyOn(URL, 'revokeObjectURL')
    const scope = effectScope()
    const state = scope.run(() => useInstallationOrder(service, 'live'))!
    await vi.waitFor(() => expect(state.qrisImage.value?.status).toBe('failed'))
    state.retryQrisImage()
    await vi.waitFor(() => {
      expect(state.qrisImage.value).toEqual({
        status: 'ready',
        url: 'blob:qris',
      })
    })
    expect(qris.image).toHaveBeenCalledTimes(2)
    expect(createObjectURL).toHaveBeenCalledOnce()

    await state.refreshOrder()
    expect(qris.refreshStatus).toHaveBeenCalledWith(
      'qris-order',
      expect.any(AbortSignal),
    )
    expect(qris.refreshStatus).toHaveBeenCalledBefore(
      vi.mocked(service.getOrder),
    )
    expect(state.order.value?.status).toBe('paid')
    expect(state.qrisImage.value).toBeNull()
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:qris')
    scope.stop()
  })

  it('validates the address before requesting a quote', async () => {
    const service = makeService()
    const scope = effectScope()
    const state = scope.run(() => useInstallationOrder(service, 'live'))!
    await settle()

    await state.checkAddress()
    expect(service.quote).not.toHaveBeenCalled()
    expect(state.fieldErrors.value.recipient_name).toBeTruthy()

    const formattedPhone = '+62  (812)  -  (345)  -  (  6789  )'
    Object.assign(state.address, validAddress, { phone: formattedPhone })
    await state.checkAddress()
    expect(service.quote).toHaveBeenCalledOnce()
    expect(vi.mocked(service.quote).mock.calls[0][0].recipient_name).toBe(
      'Sari',
    )
    expect(vi.mocked(service.quote).mock.calls[0][0].phone).toBe(formattedPhone)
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
    expect(service.current).toHaveBeenCalledTimes(2)
    expect(service.createOrder).toHaveBeenCalledWith(
      'quote-1',
      key,
      expect.any(AbortSignal),
    )

    await state.createOrder()
    expect(service.current).toHaveBeenCalledTimes(3)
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

  it('recovers a pending order immediately after a provider error', async () => {
    const pendingWithoutUrl = { ...pendingOrder, checkout_url: null }
    const paidOrder = { ...pendingWithoutUrl, status: 'paid' as const }
    const service = makeService({
      createOrder: vi
        .fn()
        .mockRejectedValue(new ServiceError('http_502', 'Provider error', 502)),
      current: vi
        .fn()
        .mockResolvedValueOnce(null)
        .mockResolvedValueOnce(pendingWithoutUrl),
      getOrder: vi.fn().mockResolvedValue(paidOrder),
    })
    const scope = effectScope()
    const state = scope.run(() => useInstallationOrder(service, 'live'))!
    await settle()
    Object.assign(state.address, validAddress)
    await state.checkAddress()
    await state.createOrder()

    expect(service.createOrder).toHaveBeenCalledOnce()
    expect(state.order.value).toEqual(pendingWithoutUrl)
    expect(state.quote.value).toBeNull()

    await state.refreshOrder()
    expect(service.getOrder).toHaveBeenCalledWith(
      'order-1',
      expect.any(AbortSignal),
    )
    expect(state.order.value).toEqual(paidOrder)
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

  it('keeps demo checkout pending while the payment confirmation is checked', async () => {
    vi.useFakeTimers()
    const service = createInstallationMock(() => true)
    const confirm = vi.spyOn(service.demoPayment!, 'confirm')
    const scope = effectScope()
    const state = scope.run(() => useInstallationOrder(service, 'mock'))!
    await settle()
    Object.assign(state.address, validAddress)
    await state.checkAddress()
    await state.createOrder()

    const payment = state.simulatePayment()
    await state.simulatePayment()
    await vi.advanceTimersByTimeAsync(2_000)
    expect(confirm).toHaveBeenCalledOnce()
    expect(state.operation.value).toBe('status')
    expect(state.order.value?.status).toBe('pending')

    await vi.advanceTimersByTimeAsync(300)
    await payment
    expect(state.operation.value).toBeNull()
    expect(state.order.value?.status).toBe('paid')
    scope.stop()
  })

  it('leaves demo checkout pending if the user leaves during confirmation', async () => {
    vi.useFakeTimers()
    const service = createInstallationMock(() => true)
    const scope = effectScope()
    const state = scope.run(() => useInstallationOrder(service, 'mock'))!
    await settle()
    Object.assign(state.address, validAddress)
    await state.checkAddress()
    await state.createOrder()

    const payment = state.simulatePayment()
    scope.stop()
    await vi.advanceTimersByTimeAsync(2_300)
    await payment
    expect((await service.current(new AbortController().signal))?.status).toBe(
      'pending',
    )
  })
})
