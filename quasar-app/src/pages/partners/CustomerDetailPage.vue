<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1500px] tw-mx-auto">
    <div v-if="!customer" class="tw-grid tw-gap-5">
      <q-skeleton height="80px" class="tw-rounded-card" />
      <q-skeleton height="300px" class="tw-rounded-card" />
    </div>
    <template v-else>
      <PageHeader :title="customer.name" :subtitle="subtitle">
        <template #actions>
          <q-btn flat no-caps class="si-btn" icon="arrow_back" label="Customers" :to="{ name: 'customers' }" />
          <q-btn v-if="canManage" outline no-caps color="primary" class="si-btn" icon="edit" label="Edit" @click="editOpen = true" />
          <q-btn v-if="canBill && customer.is_active" unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="point_of_sale"
                 label="New bill" :to="{ name: 'bill-new' }" />
        </template>
      </PageHeader>

      <div class="tw-grid tw-gap-5 xl:tw-grid-cols-[320px_1fr]">
        <section class="si-card tw-p-5 tw-content-start">
          <div class="tw-flex tw-items-center tw-gap-3 tw-mb-4">
            <UserAvatar :name="customer.name" :size="44" />
            <div>
              <div class="tw-font-semibold tw-text-slate-900">{{ customer.name }}</div>
              <StatusBadge :label="customer.is_active ? 'Active' : 'Inactive'" :tone="customer.is_active ? 'success' : 'neutral'" />
            </div>
          </div>
          <dl class="tw-m-0 tw-grid tw-gap-2 tw-text-sm">
            <div v-for="row in details" :key="row.label">
              <dt class="tw-text-xs si-muted">{{ row.label }}</dt>
              <dd class="tw-m-0 tw-text-slate-800">{{ row.value }}</dd>
            </div>
          </dl>
        </section>

        <section class="tw-min-w-0">
          <div class="si-section-title tw-mb-3">Purchase history</div>
          <InvoiceTable v-if="canInvoices" :customer-id="customer.id" />
          <div v-else class="si-card tw-p-6 si-muted">You don't have access to bills.</div>
        </section>
      </div>

      <PartyFormDialog v-model="editOpen" kind="customer" :party="customer" @saved="load" />
    </template>
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { api, notifyError } from '@/boot/axios'
import { formatINR } from '@/utils/format'
import PageHeader from '@/components/PageHeader.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import UserAvatar from '@/components/UserAvatar.vue'
import InvoiceTable from '@/pages/sales/InvoiceTable.vue'
import PartyFormDialog from './PartyFormDialog.vue'

export default {
  name: 'CustomerDetailPage',
  components: { InvoiceTable, PageHeader, PartyFormDialog, StatusBadge, UserAvatar },
  data () {
    return { customer: null, editOpen: false }
  },
  computed: {
    ...mapStores(useAuthStore),
    canManage () { return this.authStore.can('customers.manage') },
    canBill () { return this.authStore.can('invoices.create') },
    canInvoices () { return this.authStore.can('invoices.view') },
    subtitle () { return [this.customer.code, this.customer.city, this.customer.phone].filter(Boolean).join(' · ') },
    details () {
      const c = this.customer
      return [
        { label: 'Contact person', value: c.contact_person },
        { label: 'Phone', value: [c.phone, c.alt_phone].filter(Boolean).join(', ') },
        { label: 'Email', value: c.email },
        { label: 'GSTIN', value: c.gstin },
        { label: 'Address', value: [c.address_line1, c.address_line2, c.city, c.state, c.pincode].filter(Boolean).join(', ') },
        { label: 'Credit limit', value: c.credit_limit ? formatINR(c.credit_limit) : null },
        { label: 'Notes', value: c.notes }
      ].filter(r => r.value)
    }
  },
  watch: {
    '$route.params.id' () { if (this.$route.name === 'customer-detail') this.load() }
  },
  created () { this.load() },
  methods: {
    async load () {
      try {
        const { data } = await api.get(`/customers/${this.$route.params.id}`)
        this.customer = data.data
      } catch (err) {
        notifyError(err)
        if (err.status === 404) this.$router.replace({ name: 'customers' })
      }
    }
  }
}
</script>
