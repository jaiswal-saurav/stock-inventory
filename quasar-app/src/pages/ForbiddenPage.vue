<template>
  <q-page class="tw-flex tw-items-center tw-justify-center tw-p-8">
    <div class="si-card tw-p-10 tw-max-w-md tw-text-center">
      <div class="tw-mx-auto tw-h-14 tw-w-14 tw-rounded-2xl tw-bg-amber-50 tw-text-amber-600 tw-flex tw-items-center tw-justify-center tw-shadow-bevel">
        <q-icon name="lock" size="28px" />
      </div>
      <h1 class="tw-m-0 tw-mt-5 tw-text-xl tw-font-bold tw-text-slate-900">You don't have access to this page</h1>
      <p class="tw-m-0 tw-mt-2 tw-text-sm si-muted">
        Your role doesn't include this permission. Ask the shop owner if you need it.
      </p>
      <q-btn class="si-btn tw-mt-6" unelevated no-caps color="primary" label="Go to dashboard" :to="{ name: 'dashboard' }" />
    </div>
  </q-page>
</template>

<script>
export default {
  name: 'ForbiddenPage'
}
</script>
