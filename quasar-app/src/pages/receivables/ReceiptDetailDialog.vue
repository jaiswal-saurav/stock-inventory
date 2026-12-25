<template>
  <q-dialog :model-value="modelValue" @update:model-value="$emit('update:modelValue', $event)" @before-show="load">
    <q-card class="si-dialog tw-max-w-[94vw]" style="width: 580px">
      <q-card-section class="tw-flex tw-items-center tw-gap-3 tw-pb-2">
        <div class="tw-h-10 tw-w-10 tw-rounded-xl tw-bg-emerald-50 tw-text-emerald-600 tw-flex tw-items-center tw-justify-center tw-shadow-bevel">
          <q-icon name="payments" size="22px" />
        </div>
        <div class="tw-flex-1 tw-min-w-0">
          <div class="tw-text-lg tw-font-semibold tw-text-slate-900">{{ p ? `Receipt ${p.number}` : 'Receipt' }}</div>
          <div v-if="p" class="tw-text-xs si-muted tw-truncate">
            {{ p.customer.name }} · {{ formatDate(p.payment_date) }} · {{ p.payment_method.name }}
            <span v-if="p.reference_no"> · ref {{ p.reference_no }}</span>
          </div>
        </div>
        <q-btn flat round dense icon="close" class="tw-text-slate-500" @click="close" />
      </q-card-section>

      <q-card-section v-if="!p"><q-skeleton height="120px" /></q-card-section>
      <q-card-section v-else class="tw-pt-2">
        <div class="tw-flex tw-items-baseline tw-gap-3">
          <div class="tw-text-3xl tw-font-bold tw-tabular-nums" :class="reversed ? 'tw-line-through tw-text-slate-400' : 'tw-text-slate-900'">
            {{ formatINR(p.amount) }}
          </div>
          <StatusBadge :label="reversed ? 'Reversed' : 'Received'" :tone="reversed ? 'danger' : 'success'" />
        </div>
        <div v-if="p.reversal_reason" class="tw-text-sm tw-text-red-700 tw-mt-1">
          Reversed {{ formatDate(p.reversal_date) }} by {{ p.reversed_by }}: {{ p.reversal_reason }}
        </div>
        <div v-if="p.notes" class="tw-text-sm si-muted tw-mt-1">{{ p.notes }}</div>

        <div class="si-eyebrow tw-mt-5 tw-mb-2">Settled bills</div>
        <div class="tw-rounded-xl tw-ring-1 tw-ring-slate-200 tw-divide-y tw-divide-slate-100">
          <div v-for="a in p.allocations" :key="a.id" class="tw-flex tw-items-center tw-gap-3 tw-px-3 tw-py-2.5">
            <q-icon :name="a.voided ? 'link_off' : 'link'" :class="a.voided ? 'tw-text-slate-300' : 'tw-text-emerald-500'" size="18px" />
            <div class="tw-flex-1">
              <router-link v-if="a.reference_type === 'invoice'" :to="{ name: 'invoice-detail', params: { id: a.reference_id } }"
                           class="tw-font-mono tw-font-medium tw-text-brand-600 tw-no-underline" @click="close">{{ a.reference_no }}</router-link>
              <span v-else class="tw-font-medium">{{ a.reference_no }}</span>
              <span class="tw-text-xs si-muted"> · {{ formatDate(a.entry_date) }} · {{ a.is_auto ? 'oldest first' : 'chosen' }}</span>
            </div>
            <span class="tw-tabular-nums tw-font-semibold" :class="a.voided ? 'tw-line-through tw-text-slate-400' : ''">{{ formatINR(a.amount) }}</span>
          </div>
          <div v-if="!p.allocations.length" class="tw-px-3 tw-py-3 tw-text-sm si-muted">Not linked to any bill yet.</div>
        </div>
        <div v-if="Number(p.unallocated)" class="tw-mt-3 tw-rounded-xl tw-bg-brand-50/60 tw-ring-1 tw-ring-brand-200 tw-px-3 tw-py-2 tw-text-sm">
          <b>{{ formatINR(p.unallocated) }}</b> is an advance. It settles this customer's next bill automatically.
        </div>
        <div class="tw-text-xs si-muted tw-mt-3">Recorded by {{ p.created_by || '—' }}</div>
      </q-card-section>

      <q-card-actions v-if="p" align="right" class="tw-px-4 tw-pb-4">
        <q-btn v-if="canReverse && !reversed" flat no-caps color="negative" icon="undo" label="Reverse" class="si-btn" @click="reverse" />
        <q-btn outline no-caps color="primary" icon="print" label="Print / share" class="si-btn"
               :to="{ name: 'print-receipt', params: { id: p.id } }" />
      </q-card-actions>
    </q-card>
  </q-dialog>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError } from '@/boot/axios'
import { reverseReceipt } from './receivables'
import StatusBadge from '@/components/StatusBadge.vue'
import { formatDate, formatINR } from '@/utils/format'

export default {
  name: 'ReceiptDetailDialog',
  components: { StatusBadge },
  props: {
    modelValue: { type: Boolean, default: false },
    paymentId: { type: Number, default: null }
  },
  emits: ['update:modelValue', 'changed'],
  data () { return { p: null } },
  computed: {
    ...mapStores(useAuthStore),
    reversed () { return this.p.status === 'reversed' },
    canReverse () { return this.authStore.can('payments.reverse') }
  },
  methods: {
    formatDate,
    formatINR,
    close () { this.$emit('update:modelValue', false) },
    async load () {
      this.p = null
      if (!this.paymentId) return
      try {
        this.p = (await api.get(`/payments/${this.paymentId}`)).data.data
      } catch (err) { notifyError(err) }
    },
    reverse () {
      reverseReceipt(this, this.p, () => { this.load(); this.$emit('changed') })
    }
  }
}

</script>
