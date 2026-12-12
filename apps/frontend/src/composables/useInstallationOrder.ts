import { computed, onScopeDispose, reactive, shallowRef, watch } from 'vue'
import {
  validateInstallationAddress,
  type AddressErrors,
  type InstallationAddress,
  type InstallationOrder,
  type InstallationQuote,
  type InstallationService,
} from '../features/installation/contracts'
import { ServiceError } from '../services/contracts'

type Operation = 'restore' | 'quote' | 'checkout' | 'status'
type QrisImage =
  | { status: 'loading' | 'failed' }
  | { status: 'ready'; url: string }

export function useInstallationOrder(
  service: InstallationService | undefined,
  mode: 'live' | 'mock',
) {
  const address = reactive<InstallationAddress>({
    recipient_name: '',
    phone: '',
    street_address: '',
    city: '',
    province: '',
    postal_code: '',
  })
  const fieldErrors = shallowRef<AddressErrors>({})
  const quote = shallowRef<InstallationQuote | null>(null)
  const order = shallowRef<InstallationOrder | null>(null)
  const operation = shallowRef<Operation | null>(null)
  const error = shallowRef('')
  const restoreFailed = shallowRef(false)
  const qrisImage = shallowRef<QrisImage | null>(null)
  const qrisAttempt = shallowRef(0)
  const qrisOrderId = computed(() => {
    const qris = order.value?.qris
    return mode === 'live' &&
      order.value?.status === 'pending' &&
      qris?.status === 'pending'
      ? qris.order_id
      : null
  })
  const controller = new AbortController()
  const { signal } = controller
  let checkoutKey: string | null = null

  onScopeDispose(() => controller.abort())

  watch([qrisOrderId, qrisAttempt], async ([id], _previous, onCleanup) => {
    const qris = service?.qris
    if (!id || !qris) {
      qrisImage.value = null
      return
    }
    const imageController = new AbortController()
    let objectUrl: string | undefined
    onCleanup(() => {
      imageController.abort()
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    })
    qrisImage.value = { status: 'loading' }
    try {
      const image = await qris.image(id, imageController.signal)
      if (imageController.signal.aborted) return
      objectUrl = URL.createObjectURL(image)
      qrisImage.value = { status: 'ready', url: objectUrl }
    } catch {
      if (!imageController.signal.aborted)
        qrisImage.value = { status: 'failed' }
    }
  })

  function retryQrisImage() {
    qrisAttempt.value++
  }

  async function run(
    kind: Operation,
    work: (api: InstallationService) => Promise<void>,
  ) {
    if (!service || operation.value || signal.aborted) return
    operation.value = kind
    error.value = ''
    try {
      await work(service)
    } catch (cause) {
      if (signal.aborted) return
      if (kind === 'restore') restoreFailed.value = true
      if (
        cause instanceof ServiceError &&
        cause.status === 422 &&
        kind === 'quote'
      ) {
        const errors: AddressErrors = {}
        for (const key of Object.keys(address) as Array<
          keyof InstallationAddress
        >) {
          const message = cause.fieldErrors[`address.${key}`]
          if (message) errors[key] = message
        }
        fieldErrors.value = errors
        error.value = Object.keys(errors).length
          ? 'Periksa kembali alamat pemasangan.'
          : 'Layanan belum tersedia untuk alamat ini. Periksa kembali alamat pemasangan.'
      } else {
        error.value =
          kind === 'status' || kind === 'restore'
            ? 'Status pesanan belum dapat diperiksa. Coba lagi.'
            : cause instanceof ServiceError && cause.status === 0
              ? cause.message
              : kind === 'quote'
                ? 'Biaya pemasangan belum dapat ditampilkan. Coba lagi.'
                : 'Pembayaran belum dapat disiapkan. Coba lagi untuk memeriksa pesanan Anda.'
      }
    } finally {
      operation.value = null
    }
  }

  function checkAddress() {
    if (operation.value || order.value || restoreFailed.value) return
    const { address: normalized, errors } = validateInstallationAddress(address)
    error.value = ''
    fieldErrors.value = errors
    if (Object.keys(errors).length) return
    return run('quote', async (api) => {
      const result = await api.quote(normalized, signal)
      if (signal.aborted) return
      Object.assign(address, normalized)
      quote.value = result
      checkoutKey = null
    })
  }

  function editAddress() {
    if (operation.value || order.value) return
    quote.value = null
    checkoutKey = null
    error.value = ''
  }

  function createOrder() {
    const currentQuote = quote.value
    if (!currentQuote || order.value || operation.value) return
    if (!checkoutKey && Date.parse(currentQuote.expires_at) <= Date.now()) {
      editAddress()
      error.value =
        'Penawaran sudah kedaluwarsa. Periksa biaya pemasangan kembali.'
      return
    }
    return run('checkout', async (api) => {
      const retry = checkoutKey !== null
      checkoutKey ??= crypto.randomUUID()
      let result: InstallationOrder | null = retry
        ? await api.current(signal)
        : null
      if (!result) {
        try {
          result = await api.createOrder(currentQuote.id, checkoutKey, signal)
        } catch (cause) {
          if (
            signal.aborted ||
            !(cause instanceof ServiceError) ||
            (cause.status !== 0 && cause.status !== 409 && cause.status < 500)
          )
            throw cause
          result = await api.current(signal)
          if (!result && cause.status !== 409) throw cause
        }
      }
      if (signal.aborted) return
      quote.value = null
      checkoutKey = null
      order.value = result
      if (!result)
        error.value =
          'Penawaran sudah tidak berlaku. Periksa biaya pemasangan kembali.'
    })
  }

  function refreshOrder() {
    const current = order.value
    const id = current?.id
    return run(id ? 'status' : 'restore', async (api) => {
      if (mode === 'live' && current?.status === 'pending' && current.qris)
        await api.qris?.refreshStatus(current.qris.order_id, signal)
      const result = id
        ? await api.getOrder(id, signal)
        : await api.current(signal)
      if (signal.aborted) return
      order.value = result
      restoreFailed.value = false
    })
  }

  function startOver() {
    if (
      operation.value ||
      (order.value?.status !== 'failed' && order.value?.status !== 'expired')
    )
      return
    order.value = null
    editAddress()
  }

  function simulatePayment() {
    const pending = order.value
    if (mode !== 'mock' || pending?.status !== 'pending') return
    // Switch the mock UI to success immediately; the animation should not wait
    // for the demo confirmation service.
    order.value = { ...pending, status: 'paid' }
    void service?.demoPayment?.confirm(pending.id, signal).catch(() => {})
  }

  return {
    address,
    fieldErrors,
    quote,
    order,
    operation,
    error,
    restoreFailed,
    qrisImage,
    retryQrisImage,
    checkAddress,
    createOrder,
    refreshOrder,
    startOver,
    editAddress,
    simulatePayment,
  }
}
