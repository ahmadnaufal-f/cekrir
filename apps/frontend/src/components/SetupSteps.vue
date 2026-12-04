<script setup lang="ts">
import { useId } from 'vue'
import AppIcon from './AppIcon.vue'
import type { DeviceGuideStep } from '../types/device-ui'
defineProps<{ label: string; steps: readonly DeviceGuideStep[] }>()
const activeIndex = defineModel<number>('activeIndex', { required: true })
const groupId = useId()
</script>
<template>
  <ol class="setup-steps" :aria-label="label">
    <li v-for="(step, index) in steps" :key="step.id">
      <button
        type="button"
        :aria-expanded="activeIndex === index"
        :aria-controls="`${groupId}-${index}`"
        @click="activeIndex = activeIndex === index ? -1 : index"
      >
        <span class="step-number">{{ index + 1 }}</span>{{ step.title }}
        <AppIcon class="chevron" name="next" />
      </button>
      <div
        v-show="activeIndex === index"
        :id="`${groupId}-${index}`"
        class="step-body"
      >
        <figure
          class="setup-step__illustration"
          :class="{ 'setup-step__illustration--qr': step.download }"
        >
          <img
            :src="step.image"
            :alt="step.imageAlt"
            :width="step.download ? 320 : 800"
            :height="step.download ? 320 : 500"
          />
        </figure>
        <div class="setup-step__copy">
          <p>{{ step.description }}</p>
          <a
            v-if="step.download"
            class="setup-step__download"
            :href="step.download.href"
            target="_blank"
            rel="noopener noreferrer"
          >
            {{ step.download.label }}
            <AppIcon name="external" />
          </a>
        </div>
        <slot :index="index" />
      </div>
    </li>
  </ol>
</template>
<style scoped>
.setup-steps {
  display: grid;
  gap: 10px;
  list-style: none;
  padding: 0;
  margin: 0;
}
.setup-steps li {
  border: 1px solid #dedfd2;
  border-radius: 14px;
  background: #fffefa;
  overflow: hidden;
}
.setup-steps button {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 12px;
  text-align: start;
  padding: 10px 14px;
  min-height: 50px;
  border: 0;
  background: transparent;
  color: #064b36;
  font-weight: 650;
}
.setup-steps button:focus-visible {
  outline-offset: -4px;
}
.step-number {
  display: grid;
  place-items: center;
  flex: none;
  border-radius: 50%;
  background: #e7f0cb;
  width: 28px;
  height: 28px;
}
.chevron {
  margin-inline-start: auto;
}
button[aria-expanded='true'] .chevron {
  transform: rotate(90deg);
}
.step-body {
  padding: 0 14px 14px;
  color: var(--muted);
  line-height: 1.5;
}
figure {
  margin: 0 0 8px;
}
figure img {
  display: block;
  width: 100%;
  height: clamp(90px, 24vw, 150px);
  object-fit: contain;
}
.setup-step__illustration--qr img {
  height: 160px;
}
.setup-step__download {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 44px;
  color: var(--accent);
}
</style>
