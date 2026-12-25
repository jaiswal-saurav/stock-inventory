<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1500px] tw-mx-auto">
    <PageHeader :subtitle="orders
      ? 'Confirmed bills as orders: what still has to be packed, sent and delivered.'
      : 'Tax invoices and estimates. Confirming a bill reserves its pieces; dispatch marks them sold.'">
      <template #actions>
        <q-btn v-if="canCreate" color="primary" unelevated no-caps icon="point_of_sale" label="New bill"
               class="si-btn si-btn-primary" :to="{ name: 'bill-new' }" />
      </template>
    </PageHeader>

    <InvoiceTable :orders="orders" />
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/components/PageHeader.vue'
import InvoiceTable from './InvoiceTable.vue'

export default {
  name: 'InvoicesPage',
  components: { InvoiceTable, PageHeader },
  props: { orders: { type: Boolean, default: false } },
  computed: {
    ...mapStores(useAuthStore),
    canCreate () { return this.authStore.can('invoices.create') }
  }
}
</script>
