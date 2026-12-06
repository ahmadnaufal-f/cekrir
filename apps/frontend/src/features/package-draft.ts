import type { ScreenshotAnalysis } from '../types/api'

export interface PackageDraft {
  resiNumber: string
  courier: string
  sender: string
  products: string
}

export const indonesiaCouriers = [
  { code: 'spx', name: 'Shopee Express (SPX)' },
  { code: 'jne', name: 'JNE' },
  { code: 'jnt', name: 'J&T Express' },
  { code: 'sicepat', name: 'SiCepat Ekspres' },
  { code: 'pos', name: 'Pos Indonesia' },
  { code: 'anteraja', name: 'Anteraja' },
  { code: 'ninja', name: 'Ninja Xpress' },
  { code: 'lion', name: 'Lion Parcel' },
  { code: 'tiki', name: 'TIKI' },
  { code: 'ide', name: 'ID Express' },
  { code: 'wahana', name: 'Wahana' },
]

export function courierName(code: string | null) {
  if (!code) return 'Kurir tidak diketahui'
  return (
    indonesiaCouriers.find((courier) => courier.code === code)?.name ??
    code.toUpperCase()
  )
}

export function isShopeeExpress(name: string) {
  const normalized = name
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()
  return /^(spx|shopee e?xpress)( |$)/.test(normalized)
}

export function screenshotPackageDraft(
  result: ScreenshotAnalysis,
): PackageDraft {
  return {
    resiNumber: result.resi_number ?? '',
    courier: result.courier_service ?? '',
    sender: result.sender_name ?? '',
    products: result.product_names.join('\n'),
  }
}
export function isValidResi(value: string): boolean {
  return /^[A-Za-z0-9-]{3,64}$/.test(value.trim())
}
export function screenshotIssues(draft: PackageDraft): string[] {
  const issues: string[] = []
  if (!draft.resiNumber.trim()) issues.push('Nomor resi tidak terbaca.')
  else if (!isValidResi(draft.resiNumber))
    issues.push('Nomor resi yang terbaca tidak valid.')
  if (!draft.courier.trim()) issues.push('Kurir tidak terbaca.')
  else if (!isShopeeExpress(draft.courier))
    issues.push('Kurir yang terbaca belum didukung.')
  return issues
}
