<script setup lang="ts">
import { useId } from 'vue'
import AppIcon from './AppIcon.vue'
import { adminCopy } from '../lib/admin-copy'

defineProps<{
  id: string
  name: string
  description: string
  editLabel: string
  busy?: boolean
  compact?: boolean
  image?: string
  cameraIcon?: boolean
  imageAlt?: string
}>()
const emit = defineEmits<{ edit: []; remove: [] }>()
const copy = adminCopy.devices
const headingId = `device-card-${useId()}`
</script>

<template>
  <article class="device-card" :class="{ 'device-card--compact': compact }">
    <img
      v-if="image"
      class="device-card__image"
      :src="image"
      :alt="imageAlt ?? ''"
    />
    <AppIcon v-else-if="cameraIcon" class="device-card__image" name="camera" />
    <header class="device-card__heading">
      <h3 :id="headingId">{{ name }}</h3>
      <slot name="badge" />
    </header>
    <p>{{ description }}</p>
    <small>{{ copy.identity }} · {{ id }}</small>
    <div class="device-card__actions">
      <slot name="actions" />
      <button
        class="button button--quiet device-card__icon-button device-card__edit"
        type="button"
        :aria-label="editLabel"
        :aria-describedby="headingId"
        :title="editLabel"
        :disabled="busy"
        @click="emit('edit')"
      >
        <AppIcon name="edit" />
      </button>
      <button
        class="button button--quiet device-card__icon-button device-card__remove"
        type="button"
        :aria-label="copy.removeDevice"
        :aria-describedby="headingId"
        :title="copy.removeDevice"
        :disabled="busy"
        @click="emit('remove')"
      >
        <AppIcon name="trash" />
      </button>
    </div>
  </article>
</template>

<style scoped>
.device-card {
  display: grid;
  min-width: 0;
  gap: 7px;
  padding: 24px var(--card-inset);
  border: 1px solid #dfe4d9;
  border-radius: 12px;
  background: #fffefa;
  overflow-wrap: anywhere;
}
.device-card--compact {
  grid-template-columns: 64px minmax(0, 1fr);
  align-items: center;
  column-gap: 12px;
  row-gap: 3px;
  min-height: 92px;
  padding: 12px 16px;
  border-color: #e8e4d8;
  border-radius: 16px;
  background: #fffdf7;
}
.device-card__image {
  grid-row: 1 / span 4;
  align-self: start;
  width: 64px;
  height: 64px;
  object-fit: contain;
}
.device-card--compact .device-card__heading {
  grid-column: 2;
}
.device-card--compact p,
.device-card--compact small,
.device-card--compact .device-card__actions {
  grid-column: 2;
}
.device-card--compact .device-card__heading h3 {
  color: #075b43;
  font-size: 1rem;
}
.device-card--compact p {
  font-size: 0.8125rem;
}
.device-card--compact small {
  font-size: 0.6875rem;
}
.device-card--compact .device-card__actions {
  margin-top: 5px;
}
.device-card__heading,
.device-card__actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.device-card__heading h3 {
  min-width: 0;
  flex: 1 1 8rem;
  font-size: 1rem;
  line-height: 1.4;
}
.device-card p,
.device-card small {
  color: #53675a;
  font-size: 0.8125rem;
  line-height: 1.6;
}
.device-card__actions {
  margin-top: 9px;
}
.device-card__actions .button {
  max-width: 100%;
}
.device-card__icon-button {
  width: 44px;
  flex: none;
  padding: 0;
}
.device-card__icon-button .app-icon {
  width: 1.125rem;
  height: 1.125rem;
}
.device-card__remove {
  background: #f5e9e2;
  color: #8d3729;
}
.device-card__remove:hover:not(:disabled) {
  background: #eedcd3;
}
</style>
