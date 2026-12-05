import { describe, expect, it } from 'vitest'
import {
  isShopeeExpress,
  screenshotIssues,
  screenshotPackageDraft,
} from './package-draft'
describe('screenshot package draft', () => {
  it.each([
    'SPX',
    'SPX Express',
    'Shopee Express',
    'Shopee Xpress',
    'Shopee Express (SPX)',
  ])('recognizes %s', (name) => expect(isShopeeExpress(name)).toBe(true))
  it('retains extracted values and accepts valid shipments', () => {
    const draft = screenshotPackageDraft({
      resi_number: '000xY-128',
      courier_service: 'SPX Express',
      sender_name: 'Shop',
      product_names: ['A', 'B'],
    })
    expect(draft).toEqual({
      resiNumber: '000xY-128',
      courier: 'SPX Express',
      sender: 'Shop',
      products: 'A\nB',
    })
    expect(screenshotIssues(draft)).toEqual([])
  })
  it('reports missing fields without assuming a courier', () => {
    const draft = screenshotPackageDraft({
      resi_number: null,
      courier_service: null,
      sender_name: null,
      product_names: [],
    })
    expect(screenshotIssues(draft)).toEqual([
      'Nomor resi tidak terbaca.',
      'Kurir tidak terbaca.',
    ])
  })
  it('retains unsupported courier and reports invalid values', () => {
    const draft = screenshotPackageDraft({
      resi_number: '??',
      courier_service: 'JNE',
      sender_name: null,
      product_names: [],
    })
    expect(draft.courier).toBe('JNE')
    expect(screenshotIssues(draft)).toEqual([
      'Nomor resi yang terbaca tidak valid.',
      'Kurir yang terbaca belum didukung.',
    ])
  })
})
