<template>
  <div class="si-card tw-overflow-hidden">
    <div class="tw-p-6 tw-flex tw-flex-wrap tw-items-start tw-gap-4">
      <div class="tw-flex-1 tw-min-w-0">
        <div class="tw-flex tw-items-center tw-gap-3 tw-flex-wrap">
          <q-icon name="qr_code_2" size="28px" class="tw-text-brand-600" />
          <div class="tw-text-3xl tw-font-bold tw-text-slate-900">Design {{ design.design_code }}</div>
          <StatusBadge label="Design QR" tone="brand" />
        </div>
        <div class="tw-text-sm si-muted tw-mt-1">
          {{ design.supplier.name }} · {{ design.colours.length }} colour{{ design.colours.length === 1 ? '' : 's' }} ·
          {{ design.available_pieces }} pieces in open bundles
        </div>
      </div>
      <slot name="actions" />
    </div>
    <div v-if="!design.colours.length" class="tw-px-6 tw-pb-6 tw-text-sm si-muted">No open bundles of this design right now.</div>
    <div v-for="c in design.colours" :key="c.product.id" class="tw-border-t tw-border-slate-100 tw-px-6 tw-py-4">
      <div class="tw-flex tw-items-baseline tw-gap-3 tw-mb-2">
        <div class="tw-font-semibold tw-text-slate-900">{{ c.product.color || c.product.name }}</div>
        <div class="tw-text-xs si-muted">{{ c.product.name }} · {{ c.product.sku }}</div>
        <div class="tw-ml-auto tw-font-semibold tw-tabular-nums">{{ c.available_pieces }} pcs</div>
      </div>
      <div class="tw-flex tw-flex-wrap tw-gap-2">
        <router-link v-for="(b, i) in c.bundles" :key="b.id" :to="{ name: 'bundle-detail', params: { id: b.id } }"
                     class="tw-no-underline tw-rounded-lg tw-ring-1 tw-px-3 tw-py-1.5 tw-text-xs"
                     :class="i === 0 ? 'tw-ring-brand-300 tw-bg-brand-50/60' : 'tw-ring-slate-200'">
          <span class="tw-font-mono tw-font-semibold tw-text-slate-800">{{ b.code }}</span>
          <span class="si-muted"> · {{ b.pieces_available }}/{{ b.pieces_total }} pcs · {{ formatINR(b.selling_rate_per_piece) }}/pc</span>
          <span v-if="i === 0" class="tw-text-brand-700"> · sold first</span>
        </router-link>
      </div>
    </div>
  </div>
</template>

<script>
import StatusBadge from '@/components/StatusBadge.vue'
import { formatINR } from '@/utils/format'

/** A design (supplier + design code) with its colours and open bundles, oldest first (the order billing takes them). */
export default {
  name: 'DesignCard',
  components: { StatusBadge },
  props: { design: { type: Object, required: true } },
  methods: { formatINR }
}
</script>
