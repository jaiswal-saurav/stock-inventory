<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <PageHeader subtitle="Every supplier bill with what is paid and what is still owed. Payments settle the oldest bills first unless you choose.">
      <template #actions>
        <q-btn v-if="authStore.can('supplier_payments.create')" unelevated no-caps color="primary" class="si-btn si-btn-primary"
               icon="payments" label="Record payment" @click="payOpen = true" />
      </template>
    </PageHeader>
    <SupplierBillsTable ref="bills" export-name="Supplier bills" />
    <SupplierPaymentDialog v-model="payOpen" @saved="$refs.bills.refresh()" />
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/components/PageHeader.vue'
import SupplierBillsTable from './SupplierBillsTable.vue'
import SupplierPaymentDialog from './SupplierPaymentDialog.vue'

export default {
  name: 'SupplierBillsPage',
  components: { PageHeader, SupplierBillsTable, SupplierPaymentDialog },
  data () { return { payOpen: false } },
  computed: { ...mapStores(useAuthStore) }
}
</script>
