<template>
  <span
    class="tw-inline-flex tw-items-center tw-gap-1.5 tw-rounded-full tw-px-2.5 tw-py-0.5 tw-text-xs tw-font-medium tw-ring-1 tw-ring-inset"
    :class="toneStyle.classes"
  >
    <span class="tw-h-1.5 tw-w-1.5 tw-rounded-full" :class="toneStyle.dot" />
    {{ label }}
  </span>
</template>

<script>
/** Coloured status pill. Later phases map order/delivery/payment states onto these tones. */
const TONES = {
  success: { classes: 'tw-bg-emerald-50 tw-text-emerald-700 tw-ring-emerald-600/20', dot: 'tw-bg-emerald-500' },
  neutral: { classes: 'tw-bg-slate-100 tw-text-slate-600 tw-ring-slate-500/20', dot: 'tw-bg-slate-400' },
  warning: { classes: 'tw-bg-amber-50 tw-text-amber-700 tw-ring-amber-600/20', dot: 'tw-bg-amber-500' },
  danger: { classes: 'tw-bg-red-50 tw-text-red-700 tw-ring-red-600/20', dot: 'tw-bg-red-500' },
  info: { classes: 'tw-bg-blue-50 tw-text-blue-700 tw-ring-blue-600/20', dot: 'tw-bg-blue-500' },
  brand: { classes: 'tw-bg-brand-50 tw-text-brand-700 tw-ring-brand-600/20', dot: 'tw-bg-brand-500' }
}

export default {
  name: 'StatusBadge',
  props: {
    label: { type: String, required: true },
    tone: { type: String, default: 'neutral', validator: v => v in TONES }
  },
  computed: {
    toneStyle () {
      return TONES[this.tone]
    }
  }
}
</script>
