<script setup lang="ts">
import {
  computed,
  nextTick,
  onBeforeUnmount,
  ref,
  shallowRef,
  useId,
  useTemplateRef,
  type PropType,
} from 'vue'
import AppDialog from '../components/AppDialog.vue'
import AppIcon from '../components/AppIcon.vue'
import TabSelector from '../components/TabSelector.vue'
import { errorMessage } from '../lib/strings'
import type { ApiServices } from './api/contracts'
import {
  indonesiaCouriers,
  isValidResi,
  screenshotIssues,
  screenshotPackageDraft,
  type PackageDraft,
} from './package-draft'

const props = defineProps({
  analyzeScreenshot: {
    type: Function as PropType<ApiServices['shipments']['analyzeScreenshot']>,
    required: true,
  },
  addExpected: {
    type: Function as PropType<ApiServices['shipments']['addExpected']>,
    required: true,
  },
  mock: Boolean,
})
const emit = defineEmits<{ close: []; saved: [id: string] }>()

const tabId = `add-package-${useId()}`
const tabs = [
  { value: 'manual', label: 'Isi manual', panelId: `${tabId}-manual-panel` },
  { value: 'ai', label: 'Tangkapan layar', panelId: `${tabId}-ai-panel` },
]
const activeTab = ref('manual')

const maxScreenshotBytes = 5 * 1024 * 1024
const screenshotTypes = ['image/png', 'image/jpeg', 'image/webp']
const picker = useTemplateRef<HTMLInputElement>('screenshot-picker')
const pickerButton = useTemplateRef<HTMLButtonElement>('picker-button')
const reviewTitle = useTemplateRef<HTMLHeadingElement>('review-title')
const file = shallowRef<File | null>(null)
const preview = ref('')
const busy = ref(false)
const error = ref('')
const screenshotDraft = ref<PackageDraft | null>(null)
const saving = ref(false)
const saveError = ref('')
const screenshotSaveError = ref('')
const draft = ref<PackageDraft>({
  resiNumber: '',
  courier: 'spx',
  sender: '',
  products: '',
})
const reviewIssues = computed(() =>
  screenshotDraft.value ? screenshotIssues(screenshotDraft.value) : [],
)
let request: AbortController | null = null

function clearScreenshot() {
  request?.abort()
  request = null
  busy.value = false
  file.value = null
  if (preview.value) URL.revokeObjectURL(preview.value)
  preview.value = ''
  error.value = ''
  screenshotDraft.value = null
  screenshotSaveError.value = ''
}

async function removeScreenshot() {
  clearScreenshot()
  await nextTick()
  pickerButton.value?.focus()
}

function selectScreenshot(event: Event) {
  const input = event.currentTarget as HTMLInputElement
  const next = input.files?.[0]
  input.value = ''
  if (!next) return

  clearScreenshot()
  if (!screenshotTypes.includes(next.type)) {
    error.value = 'Pilih tangkapan layar dalam format PNG, JPEG, atau WebP.'
  } else if (next.size > maxScreenshotBytes) {
    error.value =
      'Ukuran tangkapan layar melebihi 5 MiB. Pilih gambar yang lebih kecil.'
  } else if (!next.size) {
    error.value = 'File gambar kosong. Pilih tangkapan layar lain.'
  } else {
    file.value = next
    preview.value = URL.createObjectURL(next)
  }
}

async function autofill() {
  if (!file.value || busy.value) return
  const current = new AbortController()
  request = current
  busy.value = true
  screenshotDraft.value = null
  screenshotSaveError.value = ''
  error.value = ''
  try {
    const result = await props.analyzeScreenshot(file.value, current.signal)
    if (request !== current) return

    screenshotDraft.value = screenshotPackageDraft(result)
    await nextTick()
    if (activeTab.value === 'ai' && request === current)
      reviewTitle.value?.focus()
  } catch (cause) {
    if (request === current) error.value = errorMessage(cause)
  } finally {
    if (request === current) {
      request = null
      busy.value = false
    }
  }
}

async function savePackage(automatic = false) {
  if (saving.value || busy.value) return
  const selectedDraft = automatic ? screenshotDraft.value : draft.value
  if (!selectedDraft) return
  const resi = selectedDraft.resiNumber.trim()
  const sender = selectedDraft.sender.trim()
  const products = selectedDraft.products
    .split('\n')
    .map((name) => name.trim())
    .filter(Boolean)
  const targetError = automatic ? screenshotSaveError : saveError
  targetError.value = ''
  if (
    !isValidResi(resi) ||
    (automatic
      ? reviewIssues.value.length > 0
      : selectedDraft.courier !== 'spx')
  ) {
    targetError.value = 'Isi nomor resi yang valid dan pilih Shopee Express.'
    return
  }
  if (products.length > 20 || products.some((name) => [...name].length > 200)) {
    targetError.value =
      'Isi maksimal 20 nama produk, masing-masing hingga 200 karakter.'
    return
  }

  saving.value = true
  try {
    const packageItem = await props.addExpected({
      resi_number: resi,
      courier: 'spx',
      sender_name: sender || null,
      product_names: products,
      ...(automatic ? { source: 'screenshot' as const } : {}),
    })
    emit('saved', packageItem.id)
  } catch (cause) {
    targetError.value = errorMessage(cause)
  } finally {
    saving.value = false
  }
}

onBeforeUnmount(clearScreenshot)
</script>

<template>
  <AppDialog
    title="Tambah paket"
    presentation="sheet"
    :busy="saving"
    @close="emit('close')"
  >
    <TabSelector
      :id="tabId"
      v-model="activeTab"
      class="package-tabs"
      label="Cara menambah paket"
      :tabs="tabs"
    />

    <section
      v-show="activeTab === 'ai'"
      :id="tabs[1]?.panelId"
      :aria-labelledby="`${tabId}-ai`"
      role="tabpanel"
    >
      <div class="package-screenshot">
        <template v-if="!file">
          <p>
            Pilih tangkapan layar yang menampilkan nomor resi dan nama kurir
            Shopee Express.
          </p>
          <p class="field-help">PNG, JPEG, atau WebP hingga 5 MiB.</p>
        </template>
        <input
          ref="screenshot-picker"
          type="file"
          :accept="screenshotTypes.join(',')"
          hidden
          @change="selectScreenshot"
        />
        <button
          v-if="!file"
          ref="picker-button"
          class="button button--quiet package-screenshot__picker"
          type="button"
          @click="picker?.click()"
        >
          <AppIcon name="image" />
          <span>Pilih gambar</span>
        </button>
        <div v-if="preview" class="package-screenshot__image">
          <img
            class="package-screenshot__preview"
            :src="preview"
            alt="Pratinjau tangkapan layar"
          />
          <button
            class="package-screenshot__remove"
            type="button"
            aria-label="Hapus gambar"
            :disabled="saving"
            @click="removeScreenshot"
          >
            <AppIcon name="close" />
          </button>
        </div>
        <template v-if="file && !screenshotDraft">
          <p class="field-help">
            {{
              mock
                ? 'Mode demo menggunakan contoh detail paket.'
                : 'Gambar asli akan dikirim ke OpenAI untuk membaca detail paket.'
            }}
          </p>
          <button
            class="button button--primary package-draft__done"
            type="button"
            :disabled="busy || saving"
            aria-live="polite"
            @click="autofill"
          >
            <AppIcon v-if="busy" name="loading" />
            {{
              busy
                ? 'Sedang menganalisis…'
                : error
                  ? 'Coba lagi'
                  : 'Analisa dengan AI'
            }}
          </button>
        </template>
        <p v-if="error" class="field-error" role="alert">{{ error }}</p>
        <div v-if="screenshotDraft" class="package-screenshot__review">
          <h3 ref="review-title" tabindex="-1">Hasil analisis</h3>
          <dl>
            <dt>Nomor resi</dt>
            <dd>{{ screenshotDraft.resiNumber || 'Tidak terbaca' }}</dd>
            <dt>Kurir</dt>
            <dd>{{ screenshotDraft.courier || 'Tidak terbaca' }}</dd>
            <dt>Nama pengirim</dt>
            <dd>{{ screenshotDraft.sender || 'Tidak terbaca' }}</dd>
            <dt>Nama produk</dt>
            <dd class="package-screenshot__products">
              {{ screenshotDraft.products || 'Tidak terbaca' }}
            </dd>
          </dl>
          <p v-if="reviewIssues.length" class="field-error" role="status">
            {{ reviewIssues.join(' ') }} Coba gambar lain atau isi secara
            manual.
          </p>
          <p v-if="screenshotSaveError" class="field-error" role="alert">
            {{ screenshotSaveError }}
          </p>
          <button
            class="button button--primary package-draft__done"
            type="button"
            :disabled="saving || busy || reviewIssues.length > 0"
            @click="savePackage(true)"
          >
            {{ saving ? 'Menyimpan…' : 'Tambahkan paket' }}
          </button>
        </div>
      </div>
    </section>

    <section
      v-show="activeTab === 'manual'"
      :id="tabs[0]?.panelId"
      :aria-labelledby="`${tabId}-manual`"
      role="tabpanel"
    >
      <form class="package-draft" @submit.prevent="savePackage(false)">
        <label>
          Nomor resi
          <input
            v-model="draft.resiNumber"
            type="text"
            autocomplete="off"
            spellcheck="false"
            maxlength="64"
            placeholder="Masukkan nomor resi"
            :readonly="saving"
            required
          />
        </label>
        <div class="package-draft__field">
          <label :for="`${tabId}-courier`">Kurir</label>
          <select
            :id="`${tabId}-courier`"
            v-model="draft.courier"
            :disabled="saving"
            required
          >
            <option disabled value="">Pilih kurir</option>
            <option
              v-for="courier in indonesiaCouriers"
              :key="courier.code"
              :value="courier.code"
              :disabled="courier.code !== 'spx'"
            >
              {{ courier.name }}
            </option>
          </select>
        </div>
        <label>
          <span
            >Nama pengirim
            <span class="package-draft__optional">(opsional)</span></span
          >
          <input
            v-model="draft.sender"
            type="text"
            autocomplete="off"
            maxlength="200"
            placeholder="Masukkan nama pengirim"
            :readonly="saving"
          />
        </label>
        <label>
          <span
            >Nama produk
            <span class="package-draft__optional">(opsional)</span></span
          >
          <textarea
            v-model="draft.products"
            rows="3"
            placeholder="Masukkan nama produk, satu per baris"
            :readonly="saving"
          />
        </label>
        <p v-if="saveError" class="field-error" role="alert">{{ saveError }}</p>
        <button
          class="button button--primary package-draft__done"
          type="submit"
          :disabled="saving || busy"
        >
          {{ saving ? 'Menyimpan…' : 'Simpan paket' }}
        </button>
      </form>
    </section>
  </AppDialog>
</template>

<style scoped>
.package-tabs {
  --card-inset: 18px;
}

.package-tabs :deep(.tab-selector__list) {
  padding: 0;
  gap: 0;
  border: 1px solid #dadccf;
  border-radius: 12px;
}

.package-tabs :deep(.tab-selector__tab) {
  flex: 1;
  border: 0;
  border-radius: 11px;
}
.package-tabs :deep(.tab-selector__tab--selected) {
  background: #064b36;
  color: white;
}

.package-screenshot,
.package-draft {
  display: grid;
  gap: 12px;
  margin-top: 16px;
}

.package-screenshot {
  justify-items: start;
  line-height: 1.6;
}

.package-screenshot p,
.package-draft p,
.package-draft input,
.package-draft select {
  margin: 0;
}

.package-screenshot__picker {
  min-height: 56px;
  flex-direction: column;
  justify-self: stretch;
  gap: 6px;
}

.package-screenshot__picker .app-icon {
  width: 1.5rem;
  height: 1.5rem;
}

.package-screenshot__preview {
  display: block;
  width: auto;
  max-width: 100%;
  max-height: min(50dvh, 420px);
  object-fit: contain;
}

.package-screenshot__image {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  min-height: min(32dvh, 260px);
  background: #f1f3ed;
  border-radius: 12px;
}
.package-screenshot__remove {
  position: absolute;
  top: 8px;
  right: 8px;
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  border: 0;
  border-radius: 50%;
  background: white;
  color: #173b2b;
  cursor: pointer;
}
.package-screenshot__review {
  width: 100%;
}
.package-screenshot__review dl {
  display: grid;
  grid-template-columns: minmax(100px, 1fr) 2fr;
  gap: 8px;
}
.package-screenshot__review dt {
  font-weight: 600;
}
.package-screenshot__review dd {
  margin: 0;
  overflow-wrap: anywhere;
}
.package-screenshot__products {
  white-space: pre-line;
}

.package-draft label,
.package-draft__field {
  display: grid;
  gap: 6px;
}

.package-draft__field label {
  margin: 0;
}

.package-draft__optional {
  color: #53675a;
  font-weight: 400;
}

.package-draft input {
  font-weight: 400;
}

.package-draft select,
.package-draft textarea {
  width: 100%;
  padding: 12px 13px;
  border: 1px solid #d6ded0;
  border-radius: 5px;
  background: #fffefa;
  color: inherit;
  font: inherit;
  font-size: 1rem;
  font-weight: 400;
}

.package-draft textarea {
  resize: vertical;
}

.package-draft select:focus,
.package-draft textarea:focus {
  outline: 2px solid #8da88e;
  outline-offset: 1px;
}

.package-draft__done {
  width: 100%;
  margin-top: 8px;
}
</style>
