<template>
  <q-dialog :model-value="modelValue" @update:model-value="$emit('update:modelValue', $event)" @before-show="load">
    <q-card class="si-dialog tw-max-w-[94vw]" style="width: 560px">
      <q-card-section class="tw-flex tw-items-center tw-gap-3 tw-pb-2">
        <div class="tw-h-10 tw-w-10 tw-rounded-xl tw-bg-emerald-50 tw-text-emerald-600 tw-flex tw-items-center tw-justify-center tw-shadow-bevel">
          <q-icon name="payments" size="22px" />
        </div>
        <div class="tw-flex-1 tw-min-w-0">
          <div class="tw-text-lg tw-font-semibold tw-text-slate-900">{{ payment ? payment.number : 'Payment' }}</div>
          <div v-if="payment" class="tw-text-xs si-muted tw-truncate">
            {{ payment.supplier.name }} · {{ formatDate(payment.payment_date) }} · {{ payment.payment_method.name }}
            <span v-if="payment.reference_no"> · ref {{ payment.reference_no }}</span>
          </div>
        </div>
        <q-btn flat round dense icon="close" class="tw-text-slate-500" @click="$emit('update:modelValue', false)" />
      </q-card-section>

      <q-card-section v-if="!payment"><q-skeleton height="120px" /></q-card-section>
      <q-card-section v-else class="tw-pt-2">
        <div class="tw-flex tw-items-baseline tw-gap-3">
          <div class="tw-text-3xl tw-font-bold tw-tabular-nums" :class="payment.status === 'reversed' ? 'tw-line-through tw-text-slate-400' : 'tw-text-slate-900'">
            {{ formatINR(payment.amount) }}
          </div>
          <StatusBadge :label="payment.status === 'posted' ? 'Paid' : 'Reversed'" :tone="payment.status === 'posted' ? 'success' : 'danger'" />
        </div>
        <div v-if="payment.reversal_reason" class="tw-text-sm tw-text-red-700 tw-mt-1">Reversed: {{ payment.reversal_reason }}</div>

        <div class="si-eyebrow tw-mt-5 tw-mb-2">Settled bills</div>
        <div class="tw-rounded-xl tw-ring-1 tw-ring-slate-200 tw-divide-y tw-divide-slate-100">
          <div v-for="a in payment.allocations" :key="a.id" class="tw-flex tw-items-center tw-gap-3 tw-px-3 tw-py-2.5">
            <q-icon :name="a.voided ? 'link_off' : 'link'" :class="a.voided ? 'tw-text-slate-300' : 'tw-text-emerald-500'" size="18px" />
            <div class="tw-flex-1">
              <router-link v-if="a.entry_type === 'purchase'" :to="{ name: 'purchase-detail', params: { id: a.reference_id } }"
                           class="tw-font-mono tw-font-medium tw-text-brand-600 tw-no-underline" @click="$emit('update:modelValue', false)">{{ a.reference_no }}</router-link>
              <span v-else class="tw-font-medium">{{ a.reference_no }}</span>
              <span class="tw-text-xs si-muted"> · {{ formatDate(a.entry_date) }} · {{ a.is_auto ? 'oldest first' : 'chosen' }}</span>
            </div>
            <span class="tw-tabular-nums tw-font-semibold" :class="a.voided ? 'tw-line-through tw-text-slate-400' : ''">{{ formatINR(a.amount) }}</span>
          </div>
          <div v-if="!payment.allocations.length" class="tw-px-3 tw-py-3 tw-text-sm si-muted">Not linked to any bill yet.</div>
        </div>
        <div v-if="Number(payment.unallocated)" class="tw-mt-3 tw-rounded-xl tw-bg-brand-50/60 tw-ring-1 tw-ring-brand-200 tw-px-3 tw-py-2 tw-text-sm">
          <b>{{ formatINR(payment.unallocated) }}</b> is an advance. It will settle this supplier's next bill automatically.
        </div>
      </q-card-section>
    </q-card>
  </q-dialog>
</template>

<script>
import { api, notifyError } from '@/boot/axios'
import StatusBadge from '@/components/StatusBadge.vue'
import { formatDate, formatINR } from '@/utils/format'

export default {
  name: 'PaymentDetailDialog',
  components: { StatusBadge },
  props: {
    modelValue: { type: Boolean, default: false },
    paymentId: { type: Number, default: null }
  },
  emits: ['update:modelValue'],
  data () { return { payment: null } },
  methods: {
    formatDate,
    formatINR,
    async load () {
      this.payment = null
      if (!this.paymentId) return
      try {
        this.payment = (await api.get(`/supplier-payments/${this.paymentId}`)).data.data
      } catch (err) {
        notifyError(err)
      }
    }
  }
}
</script>
