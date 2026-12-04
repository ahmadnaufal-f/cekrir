<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from './AppIcon.vue'
import DeliveryResourceStates from './DeliveryResourceStates.vue'
import { deliveryCopy, formatDeliveryTimestamp } from '../lib/delivery-copy'
import { deliveryRoute } from '../lib/navigation'
import { ui } from '../lib/strings'
import type { Shipment } from '../features/api/contracts'
import type { DeliverySummary } from '../types/app'

const props = defineProps<{
  delivery: Pick<
    DeliverySummary,
    | 'id'
    | 'trackingNumber'
    | 'courier'
    | 'scannedAt'
    | 'photoState'
    | 'trackingState'
  >
  href?: string
  isNew?: boolean
  timestampLabel?: string
  compact?: boolean
  statusLabel?: string
  shipmentStatus?: Shipment['status']
}>()
const emit = defineEmits<{ open: [id: string] }>()
const timestamp = computed(() =>
  formatDeliveryTimestamp(props.delivery.scannedAt),
)
const compactTimestamp = computed(() => {
  const date = new Date(props.delivery.scannedAt)
  return Number.isNaN(date.getTime())
    ? timestamp.value
    : new Intl.DateTimeFormat('id-ID', {
        day: 'numeric',
        month: 'short',
      }).format(date)
})
const statusTone = computed(() => {
  if (props.shipmentStatus === 'exception') return 'exception'
  if (props.shipmentStatus === 'pending') return 'pending'
  return 'positive'
})
function openDelivery(event: MouseEvent) {
  if (
    event.button !== 0 ||
    event.ctrlKey ||
    event.metaKey ||
    event.shiftKey ||
    event.altKey
  )
    return
  event.preventDefault()
  emit('open', props.delivery.id)
}
</script>

<template>
  <a
    class="delivery-card"
    :class="{ 'delivery-card--compact': compact }"
    :href="href ?? `#${deliveryRoute(delivery.id)}`"
    @click="openDelivery"
  >
    <img
      v-if="compact"
      class="delivery-card__parcel"
      src="../assets/dashboard/parcel.webp"
      alt=""
    />
    <div class="delivery-card__information">
      <div class="delivery-card__heading">
        <strong class="delivery-card__number">{{
          delivery.trackingNumber
        }}</strong>
        <span v-if="isNew && !compact" class="delivery-card__badge">{{
          deliveryCopy.newBadge
        }}</span>
      </div>
      <div v-if="compact" class="delivery-card__metadata">
        <span class="delivery-card__courier">{{
          delivery.courier?.name || deliveryCopy.unknownCourier
        }}</span>
        <span class="delivery-card__separator" aria-hidden="true">·</span>
        <time
          class="delivery-card__time"
          :datetime="delivery.scannedAt"
          :aria-label="`${timestampLabel ?? ui.scannedAt}: ${timestamp}`"
          >{{ compactTimestamp }}</time
        >
      </div>
      <span v-else class="delivery-card__courier">{{
        delivery.courier?.name || deliveryCopy.unknownCourier
      }}</span>
      <time
        v-if="!compact"
        class="delivery-card__time"
        :datetime="delivery.scannedAt"
        :aria-label="`${timestampLabel ?? ui.scannedAt}: ${timestamp}`"
        >{{ timestamp }}</time
      >
      <span
        v-if="compact && statusLabel"
        class="delivery-card__status"
        :class="`delivery-card__status--${statusTone}`"
      >
        <span class="delivery-card__status-dot" aria-hidden="true" />{{
          statusLabel
        }}
      </span>
      <slot />
    </div>
    <div class="delivery-card__trailing">
      <DeliveryResourceStates
        v-if="!compact"
        :photo-state="delivery.photoState"
        :tracking-state="delivery.trackingState"
      />
      <AppIcon class="delivery-card__arrow" name="next" />
    </div>
  </a>
</template>

<style scoped>
.delivery-card {
  display: flex;
  min-width: 0;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  padding-block: 22px;
  padding-inline: var(--card-inset);
  border: 1px solid #dfe4d9;
  border-radius: 12px;
  background: #fffefa;
  color: #233d37;
  text-decoration: none;
}
.delivery-card:active {
  border-color: #a8b9a5;
  background: #e9f0e6;
}
.delivery-card--compact {
  min-height: 96px;
  padding: 14px 18px;
  border-color: #f1eee6;
  border-radius: 17px;
  box-shadow: 0 2px 8px rgb(69 55 32 / 6%);
  gap: 14px;
}
.delivery-card__parcel {
  display: none;
}
.delivery-card--compact .delivery-card__parcel {
  display: block;
  width: clamp(44px, 12vw, 64px);
  height: 52px;
  flex: none;
  object-fit: contain;
  padding-right: 12px;
  border-right: 1px solid #dce3d2;
}
.delivery-card--compact .delivery-card__information {
  flex: 1;
  grid-template-columns: minmax(0, 1fr);
  grid-template-areas: 'number' 'metadata' 'status';
  align-content: center;
  align-items: baseline;
  column-gap: 0;
  row-gap: 2px;
}
.delivery-card--compact .delivery-card__heading {
  grid-area: number;
}
.delivery-card--compact .delivery-card__metadata {
  grid-area: metadata;
  display: flex;
  min-width: 0;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0 5px;
  color: #737773;
  font-size: 0.875rem;
  line-height: 1.35;
}
.delivery-card--compact .delivery-card__courier {
  min-width: 0;
  overflow-wrap: anywhere;
}
.delivery-card--compact .delivery-card__time {
  margin: 0;
  white-space: nowrap;
}
.delivery-card--compact .delivery-card__status {
  grid-area: status;
  display: flex;
  align-items: center;
  gap: 8px;
  color: #23732e;
  font-size: 0.9375rem;
  font-weight: 600;
}
.delivery-card--compact .delivery-card__status--pending {
  color: #8a5b00;
}
.delivery-card--compact .delivery-card__status--exception {
  color: #a33d28;
}
.delivery-card__status-dot {
  width: 12px;
  height: 12px;
  flex: none;
  border-radius: 50%;
  background: #58d51c;
}
.delivery-card__status--pending .delivery-card__status-dot {
  background: #d18b12;
}
.delivery-card__status--exception .delivery-card__status-dot {
  background: #d15a3c;
}
.delivery-card--compact .delivery-card__number {
  color: #08713a;
  font-size: 1.25rem;
  line-height: 1.2;
}
.delivery-card--compact .delivery-card__trailing {
  margin-left: auto;
  width: auto;
  flex: none;
}
.delivery-card--compact .delivery-card__arrow {
  width: 24px;
  height: 24px;
  color: #08713a;
}

@media (hover: hover) and (pointer: fine) {
  .delivery-card:hover:not(:active) {
    border-color: #a8b9a5;
    background: #fafbf6;
  }
}
.delivery-card:focus-visible {
  outline-offset: 3px;
}
.delivery-card__information {
  display: grid;
  min-width: 0;
  gap: 5px;
}
.delivery-card__heading {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 8px;
}
.delivery-card__number {
  overflow-wrap: anywhere;
  font-size: 1.0625rem;
  font-weight: 650;
  font-variant-numeric: tabular-nums;
  line-height: 1.4;
}
.delivery-card__badge {
  padding: 2px 8px;
  border-radius: 999px;
  background: #e2eee4;
  color: var(--accent);
  font-size: 0.75rem;
  font-weight: 650;
  line-height: 1.45;
}
.delivery-card__courier {
  overflow-wrap: anywhere;
  color: #53675a;
  font-size: 0.875rem;
  line-height: 1.5;
}
.delivery-card__time {
  margin-top: 3px;
  color: #53675a;
  font-size: 0.8125rem;
  line-height: 1.5;
  overflow-wrap: anywhere;
}
.delivery-card__trailing {
  display: flex;
  min-width: 0;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.delivery-card__arrow {
  flex: none;
  color: var(--muted);
}

@media (max-width: 640px) {
  .delivery-card {
    flex-direction: column;
    align-items: flex-start;
    gap: 14px;
    padding-block: 20px;
  }
  .delivery-card--compact {
    flex-direction: row;
    align-items: center;
    padding: 12px;
  }
  .delivery-card__trailing {
    width: 100%;
  }
}
@media (prefers-reduced-motion: no-preference) {
  .delivery-card {
    transition:
      background-color var(--motion-feedback) ease,
      border-color var(--motion-feedback) ease,
      var(--press-transition);
  }

  .delivery-card__arrow {
    transition: transform var(--motion-feedback) var(--ease-enter);
  }

  .delivery-card:active .delivery-card__arrow {
    transform: translateX(7px);
  }

  @media (hover: hover) and (pointer: fine) {
    .delivery-card:hover:not(:active) .delivery-card__arrow {
      transform: translateX(4px);
    }
  }
}
</style>
