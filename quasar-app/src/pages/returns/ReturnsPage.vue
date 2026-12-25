<template>
  <q-page class="tw-p-6 lg:tw-p-8 tw-max-w-[1400px] tw-mx-auto">
    <PageHeader subtitle="Goods sent back by customers. Staff record the return from the bill, inventory inspects each item, the Owner or a Manager approves and a credit note is issued.">
      <template #actions>
        <q-btn v-if="canInspect" outline no-caps color="primary" icon="fact_check" label="Waiting for inspection" class="si-btn"
               :to="{ name: 'goods-returns', query: { pending_inspection: 'true' } }" />
        <q-btn v-if="canCreate" unelevated no-caps color="primary" icon="receipt_long" label="Return from a bill" class="si-btn si-btn-primary"
               :to="{ name: 'invoices' }">
          <q-tooltip>Open the bill and press “Return goods”</q-tooltip>
        </q-btn>
      </template>
    </PageHeader>
    <ReturnsTable sync-url />
  </q-page>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/components/PageHeader.vue'
import ReturnsTable from './ReturnsTable.vue'

export default {
  name: 'ReturnsPage',
  components: { PageHeader, ReturnsTable },
  computed: {
    ...mapStores(useAuthStore),
    canCreate () { return this.authStore.can('returns.create') },
    canInspect () { return this.authStore.can('returns.inspect') }
  }
}
</script>
