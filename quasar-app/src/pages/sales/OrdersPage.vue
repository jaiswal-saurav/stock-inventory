<template>
  <InvoicesPage orders />
</template>

<script>
import InvoicesPage from './InvoicesPage.vue'

/** Separate route component so switching Bills ↔ Orders remounts the table with its own filters. */
export default {
  name: 'OrdersPage',
  components: { InvoicesPage }
}
</script>
