/**
 * QR label layouts (business setting `label_layout`). Sizes are in millimetres.
 * The QR holds only the bundle's random token; text on the label is for people.
 */
export const LABEL_LAYOUTS = {
  thermal_50x25: {
    label: 'Thermal roll 50 × 25 mm',
    hint: 'One small label per bundle (TSC, Zebra, TVS and similar)',
    page: '50mm 25mm', width: 50, height: 25, perSheet: 1
  },
  thermal_75x50: {
    label: 'Thermal roll 75 × 50 mm',
    hint: 'Larger label with full product details',
    page: '75mm 50mm', width: 75, height: 50, perSheet: 1
  },
  a4_24: {
    label: 'A4 sticker sheet, 24 per page (3 × 8, 70 × 37 mm)',
    hint: 'Any office printer',
    page: 'A4', width: 70, height: 37.125, perSheet: 24
  }
}

export const LABEL_LAYOUT_OPTIONS = Object.entries(LABEL_LAYOUTS).map(([value, l]) => ({ value, label: l.label }))
