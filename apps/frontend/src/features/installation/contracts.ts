import { ServiceError } from '../../services/contracts'

export interface InstallationAddress {
  recipient_name: string
  phone: string
  street_address: string
  city: string
  province: string
  postal_code: string
}

export type AddressErrors = Partial<Record<keyof InstallationAddress, string>>

export interface InstallationQuote {
  id: string
  amount: number
  currency: 'IDR'
  expires_at: string
}

export interface InstallationQris {
  order_id: string
  environment: 'sandbox' | 'production'
  status: 'creating' | 'pending' | 'settlement'
}

export interface InstallationOrder {
  id: string
  amount: number
  currency: 'IDR'
  status: 'pending' | 'paid' | 'failed' | 'expired'
  checkout_url: string | null
  qris?: InstallationQris | null
}

export interface InstallationService {
  quote(
    address: InstallationAddress,
    signal: AbortSignal,
  ): Promise<InstallationQuote>
  current(signal: AbortSignal): Promise<InstallationOrder | null>
  createOrder(
    quoteId: string,
    key: string,
    signal: AbortSignal,
  ): Promise<InstallationOrder>
  getOrder(id: string, signal: AbortSignal): Promise<InstallationOrder>
  demoPayment?: {
    qrUrl: string
    confirm(id: string, signal: AbortSignal): Promise<InstallationOrder>
  }
  qris?: {
    image(orderId: string, signal: AbortSignal): Promise<Blob>
    refreshStatus(orderId: string, signal: AbortSignal): Promise<void>
  }
}

export function validateInstallationAddress(input: InstallationAddress) {
  const address: InstallationAddress = {
    recipient_name: input.recipient_name.trim(),
    phone: input.phone.trim(),
    street_address: input.street_address.trim(),
    city: input.city.trim(),
    province: input.province.trim(),
    postal_code: input.postal_code.trim(),
  }
  const errors: AddressErrors = {}
  if (!address.recipient_name || address.recipient_name.length > 100)
    errors.recipient_name = 'Isi nama penerima, maksimal 100 karakter.'
  if (
    address.phone.length > 40 ||
    !/^\+?[0-9 ()-]+$/.test(address.phone) ||
    !/^\+?\d{8,15}$/.test(address.phone.replace(/[ ()-]/g, ''))
  )
    errors.phone = 'Masukkan nomor telepon yang berisi 8–15 angka.'
  if (!address.street_address || address.street_address.length > 300)
    errors.street_address = 'Isi alamat lengkap, maksimal 300 karakter.'
  if (!address.city || address.city.length > 100)
    errors.city = 'Isi kota atau kabupaten, maksimal 100 karakter.'
  if (!address.province || address.province.length > 100)
    errors.province = 'Isi provinsi, maksimal 100 karakter.'
  if (!/^\d{5}$/.test(address.postal_code))
    errors.postal_code = 'Masukkan 5 angka kode pos.'
  return { address, errors }
}

function parsePrice(value: unknown) {
  const result = value as Partial<InstallationQuote> | null
  if (
    !result ||
    typeof result.id !== 'string' ||
    !result.id.trim() ||
    typeof result.amount !== 'number' ||
    !Number.isSafeInteger(result.amount) ||
    result.amount <= 0 ||
    result.currency !== 'IDR'
  )
    throw new ServiceError(
      'invalid_installation_response',
      'Rincian biaya belum dapat ditampilkan. Coba lagi.',
    )
  return { id: result.id, amount: result.amount, currency: result.currency }
}

export function parseInstallationQuote(value: unknown): InstallationQuote {
  const price = parsePrice(value)
  const { expires_at } = value as Partial<InstallationQuote>
  if (
    typeof expires_at !== 'string' ||
    !Number.isFinite(Date.parse(expires_at))
  )
    throw new ServiceError(
      'invalid_installation_response',
      'Masa berlaku penawaran belum dapat ditampilkan. Coba lagi.',
    )
  return { ...price, expires_at }
}

function secureCheckoutUrl(value: unknown): string | null {
  if (typeof value !== 'string') return null
  try {
    const url = new URL(value)
    return url.protocol === 'https:' && !url.username && !url.password
      ? url.href
      : null
  } catch {
    return null
  }
}

function parseQris(value: unknown): InstallationQris | null {
  const qris = value as Partial<InstallationQris> | null
  if (
    !qris ||
    typeof qris.order_id !== 'string' ||
    !/^[a-zA-Z0-9_-]{1,50}$/.test(qris.order_id) ||
    (qris.environment !== 'sandbox' && qris.environment !== 'production') ||
    (qris.status !== 'creating' &&
      qris.status !== 'pending' &&
      qris.status !== 'settlement')
  )
    return null
  return {
    order_id: qris.order_id,
    environment: qris.environment,
    status: qris.status,
  }
}

export function parseInstallationOrder(value: unknown): InstallationOrder {
  const price = parsePrice(value)
  const { status, checkout_url, qris } = value as Partial<InstallationOrder>
  if (
    status !== 'pending' &&
    status !== 'paid' &&
    status !== 'failed' &&
    status !== 'expired'
  )
    throw new ServiceError(
      'invalid_installation_response',
      'Status pembayaran belum dapat ditampilkan. Coba lagi.',
    )
  let checkoutUrl = null
  if (status === 'pending' && checkout_url != null) {
    checkoutUrl = secureCheckoutUrl(checkout_url)
    if (!checkoutUrl)
      throw new ServiceError(
        'invalid_installation_response',
        'Halaman pembayaran belum tersedia. Coba lagi.',
      )
  }
  const payment = parseQris(qris)
  return {
    ...price,
    status,
    checkout_url: checkoutUrl,
    qris:
      (status === 'pending' && payment?.status !== 'settlement') ||
      (status === 'paid' && payment?.status === 'settlement')
        ? payment
        : null,
  }
}
