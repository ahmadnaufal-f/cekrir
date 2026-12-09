import demoQrUrl from '../../assets/installation-qris-demo.png'
import { ServiceError } from '../../services/contracts'
import type {
  InstallationOrder,
  InstallationQuote,
  InstallationService,
} from './contracts'

export function createInstallationMock(
  isAdmin: () => boolean,
): InstallationService {
  const quotes = new Map<string, InstallationQuote>()
  let order: InstallationOrder | null = null

  function requireAdmin() {
    if (!isAdmin())
      throw new ServiceError(
        'forbidden',
        'Hanya admin yang dapat memesan pemasangan.',
        403,
      )
  }

  function findOrder(id: string) {
    requireAdmin()
    if (!order || order.id !== id)
      throw new ServiceError('not_found', 'Pesanan tidak ditemukan.', 404)
    return order
  }

  return {
    async quote() {
      requireAdmin()
      const quote: InstallationQuote = {
        id: crypto.randomUUID(),
        amount: 250000,
        currency: 'IDR',
        expires_at: new Date(Date.now() + 15 * 60_000).toISOString(),
      }
      quotes.set(quote.id, quote)
      return quote
    },
    async current() {
      requireAdmin()
      return order
    },
    async createOrder(quoteId) {
      requireAdmin()
      if (order) return order
      const quote = quotes.get(quoteId)
      if (!quote || Date.parse(quote.expires_at) <= Date.now())
        throw new ServiceError(
          'quote_expired',
          'Penawaran sudah kedaluwarsa.',
          409,
        )
      order = {
        id: crypto.randomUUID(),
        amount: quote.amount,
        currency: quote.currency,
        status: 'pending',
        checkout_url: null,
      }
      return order
    },
    async getOrder(id) {
      return findOrder(id)
    },
    demoPayment: {
      qrUrl: demoQrUrl,
      async confirm(id, signal) {
        signal.throwIfAborted()
        const pending = findOrder(id)
        if (pending.status !== 'pending') return pending
        await new Promise<void>((resolve) => setTimeout(resolve, 2_200))
        signal.throwIfAborted()
        order = { ...findOrder(id), status: 'paid' }
        return order
      },
    },
  }
}
