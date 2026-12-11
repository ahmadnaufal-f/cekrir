<script setup lang="ts">
import { App } from '@capacitor/app'
import { Capacitor, type PluginListenerHandle } from '@capacitor/core'
import {
  computed,
  nextTick,
  onMounted,
  onUnmounted,
  ref,
  useTemplateRef,
  watch,
} from 'vue'
import { useInstallationOrder } from '../composables/useInstallationOrder'
import type { InstallationService } from '../features/installation/contracts'
import installationIllustration from '../assets/dashboard/riri-installation.webp'
import AppIcon from '../components/AppIcon.vue'
import PaymentConfirmationAnimation from '../components/PaymentConfirmationAnimation.vue'

const paidOrderMessage =
  'Pembayaran telah diterima. Tim kami akan menghubungi Anda untuk mengatur waktu pemasangan.'

const props = defineProps<{
  service?: InstallationService
  mode: 'live' | 'mock'
}>()

const emit = defineEmits<{ back: [] }>()

const {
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
} = useInstallationOrder(props.service, props.mode)

const busy = computed(() => operation.value !== null)
const demoPaymentPreview = ref(false)
const demoPaymentLoading = ref(false)
const demoPayment = computed(() =>
  props.mode === 'mock' ? props.service?.demoPayment : undefined,
)
const midtransPayment = computed(() =>
  props.mode === 'live' ? order.value?.qris : undefined,
)
const showPaymentCard = computed(
  () =>
    (demoPayment.value || midtransPayment.value) &&
    (order.value?.status === 'pending' || order.value?.status === 'paid'),
)
const paymentQrUrl = computed(
  () =>
    demoPayment.value?.qrUrl ??
    (qrisImage.value?.status === 'ready' ? qrisImage.value.url : undefined),
)
const sandboxPayment = computed(
  () => midtransPayment.value?.environment === 'sandbox',
)
const checkingPayment = computed(
  () => operation.value === 'status' && order.value?.status === 'pending',
)
const showPaymentAnimation = computed(
  () =>
    checkingPayment.value ||
    order.value?.status === 'paid' ||
    demoPaymentPreview.value ||
    demoPaymentLoading.value,
)
const rupiah = new Intl.NumberFormat('id-ID', {
  style: 'currency',
  currency: 'IDR',
  maximumFractionDigits: 0,
})
const checkoutTarget = Capacitor.isNativePlatform() ? undefined : '_blank'
const form = useTemplateRef<HTMLFormElement>('addressForm')
const stepHeading = useTemplateRef<HTMLElement>('stepHeading')

watch(
  () =>
    order.value ? `${order.value.id}:${order.value.status}` : quote.value?.id,
  () => {
    stepHeading.value?.focus()
  },
  { flush: 'post' },
)

async function submitAddress() {
  await checkAddress()
  await nextTick()
  form.value?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
}
const orderStatusLabel = computed(() => {
  switch (order.value?.status) {
    case 'paid':
      return 'Pembayaran berhasil'
    case 'failed':
      return 'Pembayaran gagal'
    case 'expired':
      return 'Pesanan kedaluwarsa'
    default:
      return 'Menunggu pembayaran'
  }
})
const quoteExpiry = computed(() => {
  if (!quote.value) return ''
  const date = new Date(quote.value.expires_at)
  return Number.isNaN(date.getTime())
    ? ''
    : new Intl.DateTimeFormat('id-ID', {
        dateStyle: 'medium',
        timeStyle: 'short',
      }).format(date)
})

function fieldError(name: keyof typeof address) {
  return fieldErrors.value[name]
}

async function handlePaymentClick() {
  if (demoPaymentLoading.value) return
  if (demoPaymentPreview.value) {
    emit('back')
    return
  }
  demoPaymentLoading.value = true
  await new Promise((resolve) => window.setTimeout(resolve, 2_000))
  demoPaymentLoading.value = false
  if (props.mode === 'mock') {
    void simulatePayment()
    return
  }
  // Live mode keeps the server status authoritative. This preview is clearly
  // labeled for demos and does not change the payment record.
  demoPaymentPreview.value = true
}

function refreshPendingOrder() {
  if (props.mode === 'live' && order.value?.status === 'pending')
    void refreshOrder()
}

function refreshVisibleOrder() {
  if (!document.hidden) refreshPendingOrder()
}

let resumeListener: Promise<PluginListenerHandle | undefined> | undefined
onMounted(() => {
  if (props.mode !== 'live' || !props.service) return
  if (Capacitor.isNativePlatform() && Capacitor.isPluginAvailable('App')) {
    resumeListener = App.addListener('resume', refreshPendingOrder).catch(
      () => undefined,
    )
    return
  }
  document.addEventListener('visibilitychange', refreshVisibleOrder)
  window.addEventListener('focus', refreshVisibleOrder)
})
onUnmounted(() => {
  document.removeEventListener('visibilitychange', refreshVisibleOrder)
  window.removeEventListener('focus', refreshVisibleOrder)
  void resumeListener?.then((listener) => listener?.remove()).catch(() => {})
})
</script>

<template>
  <section
    class="installation-order"
    aria-labelledby="installation-order-title"
  >
    <header class="installation-heading">
      <button
        class="installation-order__back"
        type="button"
        aria-label="Kembali ke perangkat"
        @click="emit('back')"
      >
        <AppIcon name="back" />
      </button>
      <h1 id="installation-order-title">Pesan jasa pemasangan</h1>
    </header>
    <div
      class="installation-order__layout"
      :class="{
        'installation-order__layout--payment': showPaymentCard,
      }"
    >
      <aside class="installation-order__aside">
        <div class="installation-order__illustration">
          <img
            :src="installationIllustration"
            alt="Riri teknisi siap membantu pemasangan di rumah"
          />
        </div>
      </aside>

      <section class="installation-order__main">
        <div
          v-if="!props.service"
          class="installation-order__notice"
          role="status"
        >
          <h2>Layanan instalasi belum tersedia</h2>
          <p>
            Silakan kembali lagi nanti atau hubungi tim Cekrir untuk bantuan.
          </p>
        </div>

        <section
          v-else-if="operation === 'restore' && !order"
          class="installation-order__notice"
          aria-live="polite"
        >
          <h2>Memeriksa pesanan Anda</h2>
          <p>Kami memastikan tidak ada pembayaran yang perlu dilanjutkan.</p>
        </section>

        <section
          v-else-if="restoreFailed && !order"
          class="installation-order__notice installation-order__notice--error"
          role="alert"
        >
          <h2>Pesanan belum dapat diperiksa</h2>
          <p>{{ error || 'Periksa koneksi Anda, lalu coba lagi.' }}</p>
          <button
            class="installation-order__button"
            type="button"
            :disabled="busy"
            @click="refreshOrder"
          >
            {{ busy ? 'Memeriksa…' : 'Coba periksa lagi' }}
          </button>
        </section>

        <section
          v-else-if="order && showPaymentCard"
          class="installation-order__order installation-order__payment"
          aria-labelledby="installation-payment-title"
        >
          <h2
            id="installation-payment-title"
            ref="stepHeading"
            tabindex="-1"
            aria-live="polite"
          >
            {{
              demoPaymentLoading
                ? 'Memeriksa pembayaran…'
                : demoPaymentPreview
                  ? 'Simulasi berhasil'
                  : order.status === 'paid'
                    ? sandboxPayment
                      ? 'Simulasi berhasil'
                      : 'Pembayaran berhasil'
                    : 'Bayar dengan QRIS'
            }}
          </h2>
          <p class="installation-order__payment-amount">
            {{ rupiah.format(order.amount) }}
          </p>
          <div
            class="installation-order__payment-code"
            :class="{
              'installation-order__payment-code--animation':
                showPaymentAnimation,
            }"
          >
            <PaymentConfirmationAnimation
              v-if="showPaymentAnimation"
              :confirmed="
                (order.status === 'paid' && !demoPaymentLoading) ||
                demoPaymentPreview
              "
            />
            <img
              v-else-if="
                paymentQrUrl && !demoPaymentPreview && !demoPaymentLoading
              "
              :src="paymentQrUrl"
              alt="Kode pembayaran QRIS Cekrir"
            />
            <p v-else-if="qrisImage?.status === 'failed'" role="alert">
              Kode QRIS belum dapat dimuat.
            </p>
            <p v-else role="status">
              {{
                midtransPayment?.status === 'creating'
                  ? 'Kode QRIS sedang disiapkan.'
                  : 'Memuat kode QRIS…'
              }}
            </p>
          </div>
          <p
            v-if="checkingPayment || demoPaymentLoading"
            class="installation-order__order-copy"
            role="status"
          >
            Memeriksa pembayaran…
          </p>
          <template v-if="order.status === 'paid'">
            <dl class="installation-order__payment-reference">
              <dt>Nomor pesanan</dt>
              <dd>{{ order.id }}</dd>
            </dl>
            <p v-if="!sandboxPayment" class="installation-order__order-copy">
              {{ paidOrderMessage }}
            </p>
            <button
              class="installation-order__button"
              type="button"
              @click="emit('back')"
            >
              Kembali ke perangkat
            </button>
          </template>
          <template v-else>
            <p
              v-if="
                midtransPayment &&
                !sandboxPayment &&
                paymentQrUrl &&
                !checkingPayment
              "
              class="installation-order__order-copy"
            >
              Pindai kode dengan aplikasi bank atau dompet digital yang
              mendukung QRIS.
            </p>
            <button
              v-if="!checkingPayment && qrisImage?.status === 'failed'"
              class="installation-order__text-button"
              type="button"
              :disabled="busy"
              @click="retryQrisImage"
            >
              Muat ulang kode QRIS
            </button>
            <button
              class="installation-order__button"
              type="button"
              :disabled="busy || demoPaymentLoading"
              @click="
                demoPayment
                  ? handlePaymentClick()
                  : mode === 'live'
                    ? handlePaymentClick()
                    : refreshOrder()
              "
            >
              {{
                demoPaymentLoading
                  ? 'Memeriksa…'
                  : demoPaymentPreview
                    ? 'Pembayaran berhasil'
                    : 'Saya sudah bayar'
              }}
            </button>
          </template>
          <p v-if="error" class="installation-order__error" role="alert">
            {{ error }}
          </p>
        </section>

        <template v-else-if="order">
          <section
            class="installation-order__order"
            aria-labelledby="order-summary-title"
          >
            <div
              class="installation-order__status"
              :class="`installation-order__status--${order.status}`"
              role="status"
              aria-live="polite"
            >
              <span
                class="installation-order__status-dot"
                aria-hidden="true"
              ></span>
              {{ orderStatusLabel }}
            </div>
            <h2 id="order-summary-title" ref="stepHeading" tabindex="-1">
              {{
                order.status !== 'paid'
                  ? 'Pesanan pemasangan Anda'
                  : mode === 'mock'
                    ? 'Pembayaran berhasil'
                    : 'Terima kasih atas pesanan Anda'
              }}
            </h2>
            <dl class="installation-order__details">
              <div>
                <dt>Nomor pesanan</dt>
                <dd>{{ order.id }}</dd>
              </div>
              <div>
                <dt>Total pembayaran</dt>
                <dd class="installation-order__amount">
                  {{ rupiah.format(order.amount) }}
                </dd>
              </div>
            </dl>
            <template v-if="order.status === 'paid'">
              <p class="installation-order__order-copy">
                {{ paidOrderMessage }}
              </p>
              <button
                v-if="mode === 'mock'"
                class="installation-order__button"
                type="button"
                @click="emit('back')"
              >
                Kembali ke perangkat
              </button>
            </template>
            <template v-else-if="order.status === 'pending'">
              <p
                v-if="order.checkout_url"
                class="installation-order__order-copy"
              >
                Buka halaman penyedia pembayaran untuk mengonfirmasi pesanan.
              </p>
              <p
                v-else-if="mode === 'live'"
                class="installation-order__order-copy"
              >
                Halaman pembayaran belum tersedia. Periksa kembali status
                pembayaran.
              </p>
              <a
                v-if="order.checkout_url"
                class="installation-order__button installation-order__button--link"
                :href="order.checkout_url"
                :target="checkoutTarget"
                rel="noopener noreferrer"
              >
                Lanjutkan ke pembayaran
                <AppIcon name="external" />
              </a>
              <button
                class="installation-order__button installation-order__button--secondary"
                type="button"
                :disabled="busy"
                @click="refreshOrder"
              >
                {{ busy ? 'Memeriksa…' : 'Periksa status pembayaran' }}
              </button>
            </template>
            <template v-else>
              <p class="installation-order__order-copy">
                Anda dapat memperbarui alamat dan meminta penawaran baru untuk
                melanjutkan.
              </p>
              <button
                class="installation-order__button"
                type="button"
                @click="startOver"
              >
                Buat pesanan baru
              </button>
            </template>
            <p v-if="error" class="installation-order__error" role="alert">
              {{ error }}
            </p>
          </section>
        </template>

        <template v-else>
          <form
            v-if="!quote"
            class="installation-order__form"
            novalidate
            ref="addressForm"
            @submit.prevent="submitAddress"
          >
            <div class="installation-order__form-heading">
              <h2>Alamat pemasangan</h2>
              <p>
                Lengkapi alamat agar kami dapat menghitung biaya kunjungan
                teknisi.
              </p>
            </div>
            <fieldset
              class="installation-order__fields"
              :disabled="busy"
              aria-label="Alamat pemasangan"
            >
              <label class="installation-order__field">
                <span>Nama penerima</span>
                <input
                  v-model="address.recipient_name"
                  autocomplete="name"
                  maxlength="100"
                  required
                  :aria-invalid="!!fieldError('recipient_name')"
                  :aria-describedby="
                    fieldError('recipient_name')
                      ? 'recipient-name-error'
                      : undefined
                  "
                  placeholder="Nama lengkap"
                />
                <small
                  v-if="fieldError('recipient_name')"
                  id="recipient-name-error"
                  class="installation-order__field-error"
                  >{{ fieldError('recipient_name') }}</small
                >
              </label>
              <label class="installation-order__field">
                <span>Nomor telepon</span>
                <input
                  v-model="address.phone"
                  type="tel"
                  inputmode="tel"
                  autocomplete="tel"
                  maxlength="40"
                  required
                  :aria-invalid="!!fieldError('phone')"
                  :aria-describedby="
                    fieldError('phone') ? 'phone-error' : undefined
                  "
                  placeholder="Contoh: 0812 3456 7890"
                />
                <small
                  v-if="fieldError('phone')"
                  id="phone-error"
                  class="installation-order__field-error"
                  >{{ fieldError('phone') }}</small
                >
              </label>
              <label
                class="installation-order__field installation-order__field--wide"
              >
                <span>Alamat jalan</span>
                <textarea
                  v-model="address.street_address"
                  autocomplete="street-address"
                  required
                  rows="3"
                  maxlength="300"
                  :aria-invalid="!!fieldError('street_address')"
                  :aria-describedby="
                    fieldError('street_address') ? 'street-error' : undefined
                  "
                  placeholder="Nama jalan, nomor rumah, RT/RW, kelurahan"
                ></textarea>
                <small
                  v-if="fieldError('street_address')"
                  id="street-error"
                  class="installation-order__field-error"
                  >{{ fieldError('street_address') }}</small
                >
              </label>
              <label class="installation-order__field">
                <span>Kota atau kabupaten</span>
                <input
                  v-model="address.city"
                  autocomplete="address-level2"
                  maxlength="100"
                  required
                  :aria-invalid="!!fieldError('city')"
                  :aria-describedby="
                    fieldError('city') ? 'city-error' : undefined
                  "
                  placeholder="Nama kota"
                />
                <small
                  v-if="fieldError('city')"
                  id="city-error"
                  class="installation-order__field-error"
                  >{{ fieldError('city') }}</small
                >
              </label>
              <label class="installation-order__field">
                <span>Provinsi</span>
                <input
                  v-model="address.province"
                  autocomplete="address-level1"
                  maxlength="100"
                  required
                  :aria-invalid="!!fieldError('province')"
                  :aria-describedby="
                    fieldError('province') ? 'province-error' : undefined
                  "
                  placeholder="Nama provinsi"
                />
                <small
                  v-if="fieldError('province')"
                  id="province-error"
                  class="installation-order__field-error"
                  >{{ fieldError('province') }}</small
                >
              </label>
              <label class="installation-order__field">
                <span>Kode pos</span>
                <input
                  v-model="address.postal_code"
                  inputmode="numeric"
                  autocomplete="postal-code"
                  maxlength="5"
                  required
                  :aria-invalid="!!fieldError('postal_code')"
                  :aria-describedby="
                    fieldError('postal_code') ? 'postal-error' : undefined
                  "
                  placeholder="Contoh: 12345"
                />
                <small
                  v-if="fieldError('postal_code')"
                  id="postal-error"
                  class="installation-order__field-error"
                  >{{ fieldError('postal_code') }}</small
                >
              </label>
            </fieldset>
            <p v-if="error" class="installation-order__error" role="alert">
              {{ error }}
            </p>
            <button
              class="installation-order__button"
              type="submit"
              :disabled="busy"
            >
              {{
                operation === 'quote'
                  ? 'Memeriksa biaya…'
                  : 'Lihat biaya pemasangan'
              }}
              <AppIcon v-if="operation !== 'quote'" name="next" />
            </button>
            <p class="installation-order__privacy">
              Alamat digunakan untuk menghitung biaya dan mengatur kunjungan
              teknisi.
            </p>
          </form>

          <section
            v-else
            class="installation-order__quote"
            aria-labelledby="quote-title"
          >
            <div class="installation-order__form-heading">
              <h2 id="quote-title" ref="stepHeading" tabindex="-1">
                Ringkasan biaya
              </h2>
              <p>Periksa kembali rincian sebelum mengonfirmasi pesanan.</p>
            </div>
            <dl
              class="installation-order__details installation-order__details--quote"
            >
              <div class="installation-order__address-summary">
                <dt>Alamat pemasangan</dt>
                <dd>
                  <strong>{{ address.recipient_name }}</strong><br />
                  {{ address.phone }}<br />
                  {{ address.street_address }}<br />
                  {{ address.city }}, {{ address.province }}
                  {{ address.postal_code }}
                </dd>
              </div>
              <div class="installation-order__quote-line">
                <dt>Jasa pemasangan perangkat</dt>
                <dd>{{ rupiah.format(quote.amount) }}</dd>
              </div>
              <div class="installation-order__quote-total">
                <dt>Total</dt>
                <dd class="installation-order__amount">
                  {{ rupiah.format(quote.amount) }}
                </dd>
              </div>
            </dl>
            <p v-if="quoteExpiry" class="installation-order__expiry">
              Penawaran berlaku hingga {{ quoteExpiry }}.
            </p>
            <button
              class="installation-order__button"
              type="button"
              :disabled="busy"
              @click="createOrder"
            >
              {{
                operation === 'checkout'
                  ? 'Menyiapkan pembayaran…'
                  : 'Buat pesanan & lanjutkan'
              }}
              <AppIcon v-if="operation !== 'checkout'" name="next" />
            </button>
            <button
              class="installation-order__text-button"
              type="button"
              :disabled="busy"
              @click="editAddress"
            >
              Ubah alamat
            </button>
            <p v-if="error" class="installation-order__error" role="alert">
              {{ error }}
            </p>
          </section>
        </template>
      </section>
    </div>
  </section>
</template>

<style scoped>
.installation-heading {
  display: flex;
  gap: 6px;
  align-items: center;
  min-height: 64px;
}
.installation-heading h1 {
  font-size: 1.3rem;
  letter-spacing: -0.025em;
  margin: 0;
}

.installation-order {
  --order-ink: #233d37;
  --order-muted: #53675a;
  --order-line: #d5decf;
  --order-paper: #fffefa;
  --order-accent: #234e41;
  width: min(100%, 1060px);
  margin-inline: auto;
  padding: 0 0 48px;
  color: var(--order-ink);
}

.installation-order__back {
  display: inline-flex;
  min-height: 48px;
  align-items: center;
  gap: 8px;
  width: 48px;
  justify-content: center;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--order-muted);
  font-size: 0.875rem;
  font-weight: 600;
}

.installation-order__back:hover,
.installation-order__text-button:hover {
  color: var(--order-accent);
  text-decoration: underline;
  text-underline-offset: 3px;
}

.installation-order__layout {
  display: grid;
  grid-template: 'main illustration' auto / minmax(0, 1.25fr) minmax(
      260px,
      0.75fr
    );
  align-items: start;
  gap: 24px clamp(28px, 5vw, 64px);
}

.installation-order__main {
  grid-area: main;
  min-width: 0;
}

.installation-order__intro {
  grid-area: intro;
}

.installation-order__intro h1 {
  max-width: 14ch;
  margin: 0 0 10px;
  font-size: 2rem;
  font-weight: 700;
  letter-spacing: -0.04em;
  line-height: 1.18;
}

.installation-order__intro p,
.installation-order__form-heading p,
.installation-order__order-copy,
.installation-order__privacy {
  color: var(--order-muted);
  font-size: 0.9rem;
  line-height: 1.65;
}

.installation-order__form,
.installation-order__quote,
.installation-order__order,
.installation-order__notice {
  padding: clamp(20px, 3vw, 30px);
  border: 1px solid var(--order-line);
  border-radius: 12px;
  background: var(--order-paper);
}

.installation-order__form-heading {
  margin-bottom: 22px;
}

.installation-order__form-heading h2,
.installation-order__notice h2,
.installation-order__order h2 {
  margin-bottom: 6px;
  font-size: 1.2rem;
  font-weight: 700;
  letter-spacing: -0.02em;
  line-height: 1.3;
}

.installation-order__fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 18px 16px;
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}

.installation-order__field {
  display: grid;
  align-content: start;
  gap: 7px;
  margin: 0;
  color: var(--order-ink);
  font-size: 0.875rem;
  font-weight: 620;
}

.installation-order__field--wide {
  grid-column: 1 / -1;
}

.installation-order__field input,
.installation-order__field textarea {
  width: 100%;
  min-height: 48px;
  margin: 0;
  padding: 11px 12px;
  border: 1px solid #aebcaf;
  border-radius: 7px;
  background: #fff;
  color: var(--order-ink);
  font-family: inherit;
  font-size: 0.9375rem;
  font-weight: 400;
  line-height: 1.45;
  transition:
    border-color 150ms ease-out,
    box-shadow 150ms ease-out;
}

.installation-order__field textarea {
  min-height: 96px;
  resize: vertical;
}

.installation-order__field input::placeholder,
.installation-order__field textarea::placeholder {
  color: #627568;
  opacity: 1;
}

.installation-order__field input:focus,
.installation-order__field textarea:focus {
  border-color: var(--order-accent);
  outline: 3px solid #dce9de;
  outline-offset: 1px;
}

.installation-order__field [aria-invalid='true'] {
  border-color: #a44232;
}

.installation-order__field-error,
.installation-order__error {
  color: #8a352a;
  font-size: 0.8125rem;
  line-height: 1.5;
}

.installation-order__error {
  margin-top: 14px;
}

.installation-order__button {
  display: inline-flex;
  width: 100%;
  min-height: 50px;
  align-items: center;
  justify-content: center;
  gap: 10px;
  margin-top: 20px;
  padding: 12px 18px;
  border: 1px solid var(--order-accent);
  border-radius: 7px;
  background: var(--order-accent);
  color: #fffefa;
  font-size: 0.9375rem;
  font-weight: 680;
  line-height: 1.3;
  text-align: center;
  text-decoration: none;
  transition:
    background-color 160ms ease-out,
    border-color 160ms ease-out,
    var(--press-transition);
}

.installation-order__button:hover:not(:disabled) {
  border-color: #173e32;
  background: #173e32;
}

.installation-order__button:focus-visible,
.installation-order__text-button:focus-visible,
.installation-order__back:focus-visible {
  outline: 3px solid #b88736;
  outline-offset: 3px;
}

.installation-order__button--secondary {
  border-color: var(--order-line);
  background: #fffefa;
  color: var(--order-accent);
}

.installation-order__button--secondary:hover:not(:disabled) {
  border-color: #9ead9b;
  background: #f0f3eb;
}

.installation-order__text-button {
  min-height: 44px;
  margin-top: 10px;
  padding: 8px 0;
  border: 0;
  background: transparent;
  color: var(--order-muted);
  font-size: 0.875rem;
  font-weight: 620;
}

.installation-order__privacy {
  margin-top: 12px;
  font-size: 0.8125rem;
}

.installation-order__details {
  display: grid;
  gap: 18px;
  margin: 22px 0;
}

.installation-order__details > div {
  display: grid;
  grid-template-columns: minmax(110px, 0.7fr) minmax(0, 1.3fr);
  gap: 12px;
  padding-bottom: 16px;
  border-bottom: 1px solid #e4e9e0;
}

.installation-order__details dt {
  color: var(--order-muted);
  font-size: 0.875rem;
}

.installation-order__details dd {
  min-width: 0;
  margin: 0;
  overflow-wrap: anywhere;
  font-size: 0.9rem;
  line-height: 1.6;
}

.installation-order__details .installation-order__amount {
  font-size: 1.375rem;
  font-weight: 720;
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.02em;
}

.installation-order__details--quote {
  gap: 0;
  padding: 4px 16px;
  border: 1px solid #e4e9e0;
  border-radius: 10px;
  background: #fffefa;
}

.installation-order__details--quote > div {
  grid-template-columns: minmax(0, 1fr) auto;
  padding-block: 14px;
}

.installation-order__details--quote .installation-order__quote-total {
  font-weight: 700;
}

.installation-order__details--quote .installation-order__quote-total dd {
  color: var(--order-accent);
}

.installation-order__address-summary {
  display: block !important;
  margin-top: 16px;
  padding: 15px 16px !important;
  border: 0 !important;
  border-radius: 10px;
  background: #f1f5ec;
}

.installation-order__address-summary dt {
  margin-bottom: 8px;
  color: var(--order-accent);
  font-weight: 700;
}

.installation-order__expiry {
  color: #6e5120;
  font-size: 0.8125rem;
}

.installation-order__order-copy {
  margin-top: 16px;
}

.installation-order__payment {
  text-align: center;
}

.installation-order__payment-amount {
  margin: 4px 0 18px;
  color: var(--order-accent);
  font-size: 1.875rem;
  font-weight: 720;
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.025em;
}

.installation-order__payment-code {
  display: grid;
  width: min(100%, 212px);
  place-items: center;
  margin-inline: auto;
  overflow: hidden;
  border: 1px solid var(--order-line);
  border-radius: 12px;
  background: #fff;
}

.installation-order__payment-code:not(:has(> img)) {
  aspect-ratio: 1;
}

.installation-order__payment-code img {
  display: block;
  width: 100%;
  height: auto;
}

.installation-order__payment-code--animation {
  border-color: transparent;
  background: transparent;
}

.installation-order__payment-reference {
  margin: 2px 0 0;
  color: var(--order-muted);
  font-size: 0.875rem;
}

.installation-order__payment-reference dd {
  margin: 3px 0 0;
  color: var(--order-ink);
  overflow-wrap: anywhere;
}

.installation-order__status {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 18px;
  padding: 7px 10px;
  border-radius: 999px;
  background: #f0f3eb;
  color: #53675a;
  font-size: 0.8125rem;
  font-weight: 650;
}

.installation-order__status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: currentColor;
}

.installation-order__status--paid {
  background: #e2f0e4;
  color: #255b39;
}

.installation-order__status--failed,
.installation-order__status--expired {
  background: #f8e9e4;
  color: #8a352a;
}

.installation-order__notice--error {
  border-color: #dbb5ac;
  background: #fffaf8;
}

.installation-order__aside {
  /* The first 96 pixels of the 600-pixel source are transparent padding. */
  --illustration-visible-width: 0.84;
  position: sticky;
  top: 24px;
  display: grid;
  grid-area: illustration;
  aspect-ratio: 3 / 2;
  place-items: center;
}

.installation-order__illustration {
  width: calc(100% * var(--illustration-visible-width));
  overflow: hidden;
}

.installation-order__illustration img {
  display: block;
  width: calc(100% / var(--illustration-visible-width));
  max-width: none;
  height: auto;
  margin-left: calc(100% - 100% / var(--illustration-visible-width));
}

@media (prefers-reduced-motion: reduce) {
  .installation-order__field input,
  .installation-order__field textarea,
  .installation-order__button {
    transition: none;
  }
}

@media (max-width: 760px) {
  .installation-order {
    padding: 0 0 40px;
  }

  .installation-order__layout {
    grid-template-columns: minmax(0, 1fr);
    grid-template-areas: 'illustration' 'main';
    gap: 18px;
  }

  .installation-order__layout--payment {
    grid-template-areas: 'main';
  }

  .installation-order__layout--payment .installation-order__aside {
    display: none;
  }

  .installation-order__intro h1 {
    font-size: 1.75rem;
  }

  .installation-order__aside {
    --illustration-height: clamp(110px, 32vw, 165px);
    position: static;
    height: var(--illustration-height);
    aspect-ratio: auto;
  }

  .installation-order__illustration {
    width: min(
      calc(100% * var(--illustration-visible-width)),
      calc(
        var(--illustration-height) * 600 / 317 *
          var(--illustration-visible-width)
      )
    );
  }
}

@media (max-width: 480px) {
  .installation-order__fields {
    grid-template-columns: minmax(0, 1fr);
  }

  .installation-order__field--wide {
    grid-column: auto;
  }

  .installation-order__form,
  .installation-order__quote,
  .installation-order__order,
  .installation-order__notice {
    padding: 18px;
  }

  .installation-order__details > div {
    grid-template-columns: minmax(0, 1fr);
    gap: 4px;
  }
}
</style>
