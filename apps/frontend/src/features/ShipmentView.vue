<script setup lang="ts">
import { computed, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import outForDelivery from '../assets/riri/out-for-delivery.webp'
import packageDelivered from '../assets/riri/package-delivered.webp'
import AppIcon from '../components/AppIcon.vue'
import BackButton from '../components/BackButton.vue'
import DeliveryCard from '../components/DeliveryCard.vue'
import DeliveryCardSkeleton from '../components/DeliveryCardSkeleton.vue'
import DeliverySummaryCard from '../components/DeliverySummaryCard.vue'
import EmptyState from '../components/EmptyState.vue'
import PullToRefresh from '../components/PullToRefresh.vue'
import SearchInput from '../components/SearchInput.vue'
import type { ApiServices, Shipment, User } from './api/contracts'
import { deliveryCopy as copy } from '../lib/delivery-copy'
import { getCalendarDate } from '../lib/delivery-date'
import { normalizeDeliverySearch } from '../lib/delivery-search'
import { errorMessage, formatTime } from '../lib/strings'
import { ServiceError } from '../services/contracts'
import type { DeliveryTotals } from '../types/app'
import AddPackageDialog from './AddPackageDialog.vue'
import { courierName } from './package-draft'
import parcelArt from '../assets/dashboard/riri-delivery.webp'
const props = defineProps<{
  services: ApiServices
  user: User
  id: string | null
  revision: number
  notifiedShipmentId?: string
}>()
const emit = defineEmits<{ open: [id: string]; back: [] }>()
const router = useRouter()
const items = shallowRef<Shipment[]>([])
const selected = ref<Shipment | null>(null)
const showAllHistory = ref(false)
const orderedHistory = computed(() =>
  [...(selected.value?.history ?? [])].sort((left, right) => {
    const leftTime = Date.parse(left.occurred_at)
    const rightTime = Date.parse(right.occurred_at)
    if (!Number.isFinite(leftTime)) return Number.isFinite(rightTime) ? 1 : 0
    if (!Number.isFinite(rightTime)) return -1
    return rightTime - leftTime
  }),
)
const visibleHistory = computed(() =>
  showAllHistory.value
    ? orderedHistory.value
    : orderedHistory.value.slice(0, 3),
)
const cctvImageNumber = ref(1)
const loading = ref(false)
const historyLoading = ref(false)
const historyError = ref('')
const mutation = ref(false)
const trackingUpdated = ref(false)
const error = ref('')
const addingPackage = ref(false)
const next = ref<number | null>(null)
const displayPageSize = 20
const visibleLimit = ref(displayPageSize)
const searchQuery = ref('')
const query = computed(() => normalizeDeliverySearch(searchQuery.value))
const matching = computed(() => {
  if (!query.value) return items.value
  return items.value.filter(({ resi_number, courier }) =>
    normalizeDeliverySearch(`${resi_number} ${courier}`).includes(query.value),
  )
})
const visibleItems = computed(() => matching.value.slice(0, visibleLimit.value))
const reportingDay = shallowRef(new Date())
const timeZone = new Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
const totalsQuery = computed(() => ({
  date: getCalendarDate(reportingDay.value, timeZone),
  timeZone,
}))
const busy = computed(() => loading.value || historyLoading.value)
const emptyInventory = computed(
  () =>
    !busy.value &&
    !error.value &&
    !historyError.value &&
    items.value.length === 0 &&
    !query.value,
)
const totals = computed<DeliveryTotals | null>((previous) => {
  if (error.value || historyError.value) return null
  if (busy.value) return previous ?? null
  if (next.value !== null) return null
  const today = reportingDay.value.toDateString()
  const received = items.value.filter((item) => item.status === 'delivered')
  return {
    ...totalsQuery.value,
    receivedToday: received.filter(
      ({ created_at }) => new Date(created_at).toDateString() === today,
    ).length,
    receivedAllTime: received.length,
  }
})
const sourceLabels: Record<Shipment['source'], string> = {
  camera: 'Kamera',
  manual: 'Manual',
  screenshot: 'Tangkapan layar',
}
const statusLabels = {
  pending: 'Menunggu',
  in_transit: 'Dalam perjalanan',
  delivered: 'Terkirim',
  exception: 'Kendala',
}
const statusIllustrations = {
  pending: undefined,
  in_transit: { src: outForDelivery, width: 1774, height: 887 },
  delivered: { src: packageDelivered, width: 1536, height: 1024 },
  exception: undefined,
} satisfies Record<Shipment['status'], unknown>
const selectedIllustration = computed(() =>
  selected.value ? statusIllustrations[selected.value.status] : undefined,
)
let controller: AbortController | null = null
let version = 0
const unique = (values: Shipment[]) => [
  ...new Map(values.map((item) => [item.id, item])).values(),
]
function shipmentErrorMessage(cause: unknown) {
  return cause instanceof ServiceError && cause.status === 503
    ? 'Layanan paket sedang tidak tersedia. Coba lagi.'
    : errorMessage(cause)
}

function randomCctvImageNumber() {
  return Math.floor(Math.random() * 5) + 1
}

function deliveryCard(item: Shipment) {
  return {
    id: item.id,
    trackingNumber: item.resi_number,
    courier: item.courier
      ? { code: item.courier, name: courierName(item.courier) }
      : null,
    scannedAt: item.created_at,
    photoState: 'unavailable' as const,
    trackingState: 'ready' as const,
  }
}
watch(query, () => {
  visibleLimit.value = displayPageSize
})
async function load(fresh = false) {
  controller?.abort()
  controller = new AbortController()
  const current = ++version
  loading.value = true
  error.value = ''
  trackingUpdated.value = false
  historyLoading.value = false
  historyError.value = ''
  next.value = null
  try {
    if (props.id) {
      const result = await props.services.shipments.find(
        props.id,
        controller.signal,
        fresh,
      )
      if (current === version) {
        selected.value = result
        cctvImageNumber.value = randomCctvImageNumber()
      }
    } else {
      reportingDay.value = new Date()
      const result = await props.services.shipments.list(0, controller.signal)
      if (current !== version) return
      items.value = unique(result.items)
      next.value = result.nextOffset
      loading.value = false
      await loadHistory()
    }
  } catch (cause) {
    if (
      current === version &&
      !(cause instanceof ServiceError && cause.code === 'cancelled')
    )
      error.value = shipmentErrorMessage(cause)
  } finally {
    if (current === version) loading.value = false
  }
}
async function loadHistory() {
  if (
    !controller ||
    next.value === null ||
    loading.value ||
    historyLoading.value
  )
    return
  const current = version
  const signal = controller.signal
  const loaded = new Map(items.value.map((item) => [item.id, item]))
  historyLoading.value = true
  historyError.value = ''
  try {
    while (next.value !== null) {
      const result = await props.services.shipments.list(next.value, signal)
      if (current !== version) return
      for (const item of result.items) loaded.set(item.id, item)
      next.value = result.nextOffset
    }
  } catch (cause) {
    if (current === version) historyError.value = shipmentErrorMessage(cause)
  } finally {
    if (current === version) {
      items.value = [...loaded.values()]
      historyLoading.value = false
    }
  }
}
function retryTotals() {
  return historyError.value ? loadHistory() : load(true)
}
const refresh = () => load(true)
async function refreshTracking() {
  const current = version
  if (!selected.value || loading.value || mutation.value) return
  mutation.value = true
  error.value = ''
  trackingUpdated.value = false
  try {
    const result = await props.services.shipments.refresh(selected.value.id)
    if (current === version) {
      selected.value = result
      cctvImageNumber.value = randomCctvImageNumber()
      trackingUpdated.value = true
    }
  } catch (cause) {
    if (current === version) error.value = shipmentErrorMessage(cause)
  } finally {
    mutation.value = false
  }
}
function openSavedPackage(id: string) {
  addingPackage.value = false
  emit('open', id)
}
watch(
  () => [props.id, props.revision],
  (value, previous) => {
    selected.value = null
    showAllHistory.value = false
    void load(Boolean(previous && value[1] !== previous[1]))
  },
  { immediate: true },
)
watch(
  () => [props.id, props.user.id],
  () => {
    addingPackage.value = false
  },
)
onUnmounted(() => {
  version++
  controller?.abort()
})
</script>
<template>
  <section
    :class="id ? 'focused-page' : 'shipments-home'"
    :aria-labelledby="id ? 'shipments-title' : undefined"
    :aria-label="id ? undefined : 'Paket'"
  >
    <div
      :key="id ?? undefined"
      :class="id ? 'focused-page__content' : 'shipments-home__content'"
    >
      <header v-if="id" class="shipment-detail-header">
        <BackButton label="Kembali ke semua paket" @click="emit('back')" />
        <h1 id="shipments-title">Detail paket</h1>
      </header>
      <PullToRefresh
        v-if="id"
        :busy="busy || mutation"
        :on-refresh="refresh"
        :labels="{
          pull: copy.pullHint,
          release: copy.pullRelease,
          refreshing: copy.detailsRefreshing,
        }"
      >
        <p
          v-if="error"
          class="banner banner--error shipment-notice"
          role="alert"
        >
          {{ error }}
          <button class="text-button" @click="load(true)">Coba lagi</button>
        </p>
        <p v-if="loading && !selected" class="content-inset" role="status">
          Memuat paket…
        </p>
        <article v-if="selected" class="shipment-detail">
          <section class="shipment-detail__hero" aria-label="Status paket">
            <div class="shipment-detail__identity">
              <p class="shipment-detail__number">{{ selected.resi_number }}</p>
              <p class="shipment-detail__courier">
                {{ courierName(selected.courier) }}
              </p>
              <p
                class="shipment-detail__status"
                :class="`shipment-detail__status--${selected.status}`"
              >
                <span aria-hidden="true"></span
                >{{ statusLabels[selected.status] }}
              </p>
            </div>
            <img
              v-bind="selectedIllustration ?? { src: parcelArt }"
              alt=""
              class="shipment-detail__art"
            />
          </section>
          <figure
            v-if="selected.status === 'delivered'"
            class="shipment-detail__cctv"
          >
            <img
              :src="`/cctv-${cctvImageNumber}.webp`"
              alt="Contoh cuplikan rekaman CCTV"
              loading="lazy"
            />
          </figure>
          <p class="shipment-detail__summary">{{ selected.summary }}</p>
          <p v-if="selected.provider === 'demo'" class="banner">
            Pelacakan demo — contoh data, bukan hasil kurir langsung.
          </p>
          <section
            class="shipment-detail__timeline"
            aria-labelledby="shipment-history-title"
          >
            <h2 id="shipment-history-title">Riwayat pelacakan</h2>
            <p v-if="!selected.history.length" class="supporting">
              Belum ada riwayat pelacakan.
            </p>
            <ol
              v-else
              id="shipment-history-list"
              class="shipment-timeline"
            >
              <li
                v-for="(event, index) in visibleHistory"
                :key="`${event.occurred_at}:${event.description}:${index}`"
              >
                <span
                  class="shipment-timeline__marker"
                  aria-hidden="true"
                ></span>
                <div>
                  <p class="shipment-timeline__title">
                    {{ event.description }}
                  </p>
                  <time>{{ formatTime(event.occurred_at) }}</time>
                  <p v-if="event.location" class="supporting">
                    {{ event.location }}
                  </p>
                </div>
              </li>
            </ol>
            <button
              v-if="orderedHistory.length > 3"
              class="text-button shipment-timeline__toggle"
              type="button"
              :aria-expanded="showAllHistory"
              aria-controls="shipment-history-list"
              @click="showAllHistory = !showAllHistory"
            >
              {{
                showAllHistory
                  ? 'Tampilkan lebih sedikit'
                  : `Tampilkan semua (${orderedHistory.length})`
              }}
            </button>
          </section>
          <details class="shipment-detail__disclosure">
            <summary>
              <img
                src="../assets/dashboard/parcel.webp"
                width="26"
                height="26"
                alt=""
              />
              Informasi paket <AppIcon class="disclosure-arrow" name="next" />
            </summary>
            <div class="shipment-detail__information">
              <section
                v-if="selected.sender_name || selected.product_names?.length"
              >
                <h3>Detail pesanan</h3>
                <dl class="api-facts">
                  <div v-if="selected.sender_name">
                    <dt>Nama pengirim</dt>
                    <dd>{{ selected.sender_name }}</dd>
                  </div>
                  <div v-if="selected.product_names?.length">
                    <dt>Nama produk</dt>
                    <dd>
                      <ul class="package-product-list">
                        <li
                          v-for="(name, index) in selected.product_names"
                          :key="index"
                        >
                          {{ name }}
                        </li>
                      </ul>
                    </dd>
                  </div>
                </dl>
              </section>
              <dl class="api-facts">
                <div>
                  <dt>Sumber</dt>
                  <dd>{{ sourceLabels[selected.source] }}</dd>
                </div>
                <div>
                  <dt>Ditambahkan</dt>
                  <dd>{{ formatTime(selected.created_at) }}</dd>
                </div>
                <div>
                  <dt>Deteksi terakhir</dt>
                  <dd>
                    {{
                      selected.last_detected_at
                        ? formatTime(selected.last_detected_at)
                        : 'Belum ada'
                    }}
                  </dd>
                </div>
                <div>
                  <dt>Pelacakan diperiksa</dt>
                  <dd>{{ formatTime(selected.checked_at) }}</dd>
                </div>
                <div>
                  <dt>Penyedia</dt>
                  <dd>{{ selected.provider }}</dd>
                </div>
              </dl>
            </div>
          </details>
          <div v-if="user.role === 'admin'" class="shipment-tracking">
            <button
              class="button button--primary"
              type="button"
              :disabled="loading"
              :aria-disabled="mutation || undefined"
              @click="refreshTracking"
            >
              {{ mutation ? 'Memeriksa…' : 'Periksa pelacakan' }}
            </button>
            <p class="shipment-tracking__status" role="status">
              {{ trackingUpdated ? 'Pemeriksaan pelacakan selesai.' : '' }}
            </p>
          </div>
        </article>
        <p v-else-if="!loading && !error" class="banner shipment-notice">
          Paket tidak ditemukan dalam daftar yang tersedia.
        </p>
      </PullToRefresh>
      <AddPackageDialog
        v-if="!id && addingPackage"
        :analyze-screenshot="services.shipments.analyzeScreenshot"
        :add-expected="services.shipments.addExpected"
        :mock="services.mode === 'mock'"
        @close="addingPackage = false"
        @saved="openSavedPackage"
      />
      <p
        v-if="!id && error"
        class="banner banner--error shipment-notice"
        role="alert"
      >
        {{ error }}
        <button class="text-button" @click="load(true)">Coba lagi</button>
      </p>
      <PullToRefresh
        v-if="!id"
        :class="{ 'shipment-list--empty': emptyInventory }"
        :busy="busy"
        :on-refresh="refresh"
        :labels="{
          pull: copy.pullHint,
          release: copy.pullRelease,
          refreshing: copy.pullRefreshing,
        }"
      >
        <DeliverySummaryCard
          v-if="!emptyInventory"
          :compact="true"
          :query="totals ?? totalsQuery"
          :totals="totals"
          :pending="busy && !totals"
          :failed="!!(error || historyError)"
          @retry="retryTotals"
        />

        <slot name="after-summary" />

        <section class="shipment-list-panel" aria-label="Daftar paket">
          <div id="shipment-results" :aria-busy="busy">
            <div v-if="busy && !items.length" class="shipment-cards">
              <DeliveryCardSkeleton
                v-for="index in 3"
                :key="index"
                :compact="true"
              />
            </div>
            <p
              v-else-if="busy && !visibleItems.length"
              class="content-inset"
              role="status"
            >
              Memeriksa riwayat paket…
            </p>
            <section
              v-else-if="emptyInventory"
              class="shipment-inventory-empty"
              aria-labelledby="shipment-empty-title"
            >
              <img
                class="shipment-inventory-empty__icon"
                :src="parcelArt"
                alt=""
              />
              <h2 id="shipment-empty-title">{{ copy.emptyTitle }}</h2>
              <p>Gunakan nomor resi untuk melacak paket pertama Anda.</p>
              <button
                class="button button--primary shipment-inventory-empty__add"
                type="button"
                @click="addingPackage = true"
              >
                <AppIcon name="plus" />
                Tambah paket
              </button>
            </section>
            <EmptyState
              v-else-if="
                query && !visibleItems.length && !error && !historyError
              "
              class="shipment-list-panel__empty"
              icon="search"
              :title="copy.noResultsTitle"
              :description="copy.noResultsDescription"
            />
            <ol v-else-if="visibleItems.length" class="shipment-cards">
              <li v-for="item in visibleItems" :key="item.id">
                <DeliveryCard
                  :compact="true"
                  :delivery="deliveryCard(item)"
                  :href="
                    router.resolve({
                      name: 'shipment-detail',
                      params: { id: item.id },
                    }).href
                  "
                  :is-new="item.id === notifiedShipmentId"
                  :status-label="statusLabels[item.status]"
                  :shipment-status="item.status"
                  timestamp-label="Ditambahkan"
                  @open="emit('open', $event)"
                />
              </li>
            </ol>
            <p
              v-if="historyError && query"
              class="banner banner--error shipment-notice"
              role="alert"
            >
              Sebagian riwayat paket belum dimuat. {{ historyError }}
              <button class="text-button" type="button" @click="retryTotals">
                {{ copy.retryMore }}
              </button>
            </p>
          </div>
          <button
            v-if="matching.length > visibleLimit"
            class="button button--quiet shipment-list-panel__more"
            type="button"
            @click="visibleLimit += displayPageSize"
          >
            {{ copy.loadMore }}
          </button>
        </section>
      </PullToRefresh>
      <div
        v-if="!id && !emptyInventory"
        class="shipment-actions"
        aria-label="Aksi paket"
      >
        <SearchInput
          v-model="searchQuery"
          label="Cari paket"
          placeholder="Cari paket"
          :clear-label="copy.searchClear"
          controls="shipment-results"
        />
        <button
          class="shipment-actions__add"
          type="button"
          aria-label="Tambah paket"
          @click="addingPackage = true"
        >
          <AppIcon name="plus" />
        </button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.shipment-detail-header {
  position: relative;
  display: grid;
  grid-template-columns: 48px 1fr 48px;
  align-items: center;
  gap: 12px;
  max-width: 680px;
  margin: 0 auto 1rem;
  padding: 8px 0;
  color: #064b36;
}

.shipment-detail-header h1 {
  margin: 0;
  font-size: 1.35rem;
  font-weight: 750;
}

.shipment-detail {
  display: grid;
  gap: 20px;
  max-width: 680px;
  margin: 0 auto;
  padding: 0 0 calc(2rem + env(safe-area-inset-bottom, 0px));
}

.shipment-detail__hero {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(110px, 38%);
  align-items: center;
  min-height: 170px;
  padding: 12px 8px;
  border-bottom: 1px solid #dce3d5;
}

.shipment-detail__identity {
  min-width: 0;
}
.shipment-detail__number {
  margin: 0;
  overflow-wrap: anywhere;
  color: #064b36;
  font-size: clamp(1.4rem, 6vw, 2rem);
  font-weight: 800;
}
.shipment-detail__courier {
  margin: 4px 0 8px;
  color: #69756c;
}
.shipment-detail__status {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0;
  color: #438b10;
  font-weight: 700;
}
.shipment-detail__status span {
  width: 12px;
  height: 12px;
  flex: none;
  border-radius: 50%;
  background: currentColor;
}
.shipment-detail__status--pending {
  color: #9a7010;
}
.shipment-detail__status--exception {
  color: #b4432f;
}
.shipment-detail__status--delivered {
  color: #438b10;
}
.shipment-detail__art {
  width: 100%;
  max-height: 150px;
  object-fit: contain;
}

.shipment-detail__cctv {
  display: grid;
  gap: 8px;
  margin: 0 0 20px;
}

.shipment-detail__cctv img {
  display: block;
  width: 100%;
  max-height: 520px;
  border: 1px solid #dfe4d9;
  border-radius: 12px;
  object-fit: cover;
}

.shipment-detail__cctv figcaption {
  color: #667366;
  font-size: 0.8125rem;
  line-height: 1.5;
}
.shipment-detail__summary {
  margin: 0;
  color: #53675a;
}
.shipment-detail__timeline h2 {
  margin: 0 0 16px;
  color: #064b36;
  font-size: 1.2rem;
}
.shipment-timeline {
  display: grid;
  gap: 0;
  margin: 0;
  padding: 0;
  list-style: none;
}
.shipment-timeline__toggle {
  display: block;
  width: fit-content;
  margin-top: 2px;
  margin-inline: auto;
}
.shipment-timeline li {
  position: relative;
  display: grid;
  grid-template-columns: 22px 1fr;
  gap: 12px;
  min-height: 70px;
  padding-bottom: 16px;
}
.shipment-timeline li:not(:last-child)::after {
  position: absolute;
  top: 18px;
  bottom: 0;
  left: 8px;
  width: 2px;
  background: #b9d995;
  content: '';
}
.shipment-timeline__marker {
  z-index: 1;
  width: 18px;
  height: 18px;
  margin-top: 2px;
  border: 2px solid #68ac18;
  border-radius: 50%;
  background: #fffefa;
}
.shipment-timeline li:first-child .shipment-timeline__marker {
  background: #68ac18;
}
.shipment-timeline__title {
  margin: 0 0 2px;
  color: #064b36;
  font-weight: 700;
}
.shipment-timeline time {
  color: #53675a;
  font-size: 0.875rem;
}
.shipment-timeline .supporting {
  margin: 3px 0 0;
}
.shipment-detail__disclosure {
  overflow: hidden;
  border: 1px solid #e2e1d5;
  border-radius: 18px;
  background: #fffefa;
  font-size: 0.9rem;
}
.shipment-detail__disclosure summary {
  display: flex;
  min-height: 58px;
  align-items: center;
  gap: 12px;
  padding: 12px 18px;
  color: #064b36;
  font-weight: 750;
  cursor: pointer;
}
.shipment-detail__disclosure summary::marker {
  color: #064b36;
}
.disclosure-arrow {
  margin-inline-start: auto;
}
.shipment-detail__disclosure[open] .disclosure-arrow {
  transform: rotate(90deg);
}
.shipment-detail__information {
  padding: 0 18px 16px;
}
.shipment-detail__information h3 {
  margin: 12px 0;
  color: #064b36;
}
.shipment-detail__information .api-facts {
  grid-template-columns: 1fr;
  gap: 12px;
}

.package-product-list {
  margin: 0;
  padding-inline-start: 1.25rem;
}

.shipment-notice {
  padding-inline: var(--card-inset);
}

.shipment-tracking {
  display: grid;
  gap: 6px;
}

.shipment-tracking .button {
  width: 100%;
}

.shipment-tracking__status {
  min-height: 1.65em;
  color: var(--accent);
  font-size: 0.875rem;
}

.shipment-list-panel {
  display: grid;
  padding-bottom: calc(var(--shipment-actions-bottom) + 70px);
}

.shipments-home {
  --shipment-actions-bottom: calc(
    max(18px, env(safe-area-inset-bottom, 0px)) + 22px
  );
}

.shipments-home,
.shipments-home__content,
.shipment-list--empty,
.shipment-list--empty :deep(.pull-to-refresh__content),
.shipment-list--empty .shipment-list-panel,
.shipment-list--empty #shipment-results {
  display: flex;
  flex: 1;
  flex-direction: column;
}

.shipment-list--empty .shipment-list-panel {
  padding-block-end: 0;
}

.shipment-list--empty :deep(.pull-to-refresh__content) {
  min-height: 100%;
}

.shipment-list-panel__empty {
  align-items: flex-start;
  padding-inline: var(--card-inset);
  text-align: start;
}

.shipment-inventory-empty {
  display: flex;
  flex: 1;
  min-height: 0;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 24px var(--card-inset);
  color: #233d37;
  text-align: center;
}

.shipment-inventory-empty__icon {
  width: clamp(10rem, 48vw, 14rem);
  height: auto;
  aspect-ratio: 480 / 256;
  margin-bottom: 16px;
  object-fit: contain;
}

.shipment-inventory-empty h2 {
  margin: 0 0 8px;
  color: #064b36;
  font-size: 1.125rem;
}

.shipment-inventory-empty p {
  max-width: 42ch;
  margin: 0;
  color: #53675a;
  line-height: 1.6;
}

.shipment-inventory-empty__add {
  margin-top: 20px;
  min-height: 48px;
  padding-inline: 20px;
  border-radius: 999px;
  justify-content: center;
}

.shipment-cards {
  display: grid;
  gap: 12px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.shipment-list-panel__more {
  width: 100%;
  justify-content: flex-start;
  padding-inline: var(--card-text-inset);
}

.shipment-actions {
  position: fixed;
  z-index: 20;
  inset-inline-start: max(16px, env(safe-area-inset-left, 0px));
  inset-inline-end: max(16px, env(safe-area-inset-right, 0px));
  bottom: var(--shipment-actions-bottom);
  display: flex;
  align-items: center;
  gap: 14px;
  max-width: 680px;
  margin-inline: auto;
  padding: 0 4px;
}

.shipment-actions :deep(.search-input) {
  flex: 1;
  min-width: 0;
}

.shipment-actions :deep(.search-input__label) {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
}

.shipment-actions :deep(.search-input__control) {
  min-height: 54px;
  padding-inline: 24px 8px;
  border: 0;
  border-radius: 999px;
  box-shadow: 0 6px 18px rgb(33 48 39 / 18%);
}

.shipment-actions :deep(.search-input__field) {
  font-size: 1.125rem;
}

.shipment-actions :deep(.search-input__action) {
  order: -1;
}

.shipment-actions
  :deep(
    .search-input__control:has(.search-input__clear) .search-input__action
  ) {
  order: 1;
}

.shipment-actions :deep(.search-input__icon) {
  width: 1.5rem;
  height: 1.5rem;
  color: #064b36;
}

.shipment-actions__add {
  display: grid;
  flex: 0 0 54px;
  width: 54px;
  height: 54px;
  place-items: center;
  border: 0;
  border-radius: 50%;
  background: #064b36;
  color: white;
  box-shadow: 0 6px 18px rgb(33 48 39 / 18%);
  cursor: pointer;
}

.shipment-actions__add :deep(svg) {
  width: 2rem;
  height: 2rem;
}

.shipment-actions__add:focus-visible {
  outline: 3px solid var(--focus-ring);
  outline-offset: 3px;
}

@media (max-width: 680px) {
  .shipment-detail {
    margin-inline: var(--page-inline, 16px);
  }
  .shipment-detail__hero {
    min-height: 150px;
  }

  .shipments-home {
    --shipment-actions-bottom: calc(
      clamp(32px, 5dvh, 92px) + env(safe-area-inset-bottom, 0px)
    );
  }

  .shipment-list-panel {
    padding-bottom: calc(var(--shipment-actions-bottom) + 78px);
  }

  .shipment-list--empty .shipment-list-panel {
    padding-bottom: 0;
  }

  .shipment-actions {
    gap: 10px;
    padding-inline: 0;
  }

  .shipment-actions :deep(.search-input__control) {
    min-height: 60px;
    padding-inline: 18px 8px;
  }

  .shipment-actions__add {
    flex-basis: 60px;
    width: 60px;
    height: 60px;
  }
}

@media (min-width: 720px) {
  .shipment-actions {
    max-width: min(680px, calc(100% - 48px));
  }
}
</style>
