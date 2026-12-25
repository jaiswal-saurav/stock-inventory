<template>
  <div class="tw-min-h-screen tw-flex tw-items-center tw-justify-center tw-p-8 tw-bg-[#f5f7fb]">
    <div class="si-card tw-p-10 tw-max-w-md tw-text-center">
      <div class="tw-text-6xl tw-font-bold tw-tracking-tight tw-bg-gradient-to-br tw-from-brand-500 tw-to-violet-600 tw-bg-clip-text tw-text-transparent">404</div>
      <h1 class="tw-m-0 tw-mt-3 tw-text-xl tw-font-bold tw-text-slate-900">Page not found</h1>
      <p class="tw-m-0 tw-mt-2 tw-text-sm si-muted">The page you're looking for doesn't exist or has moved.</p>
      <q-btn class="si-btn tw-mt-6" unelevated no-caps color="primary" label="Go home" to="/" />
    </div>
  </div>
</template>

<script>
export default {
  name: 'ErrorNotFound'
}
</script>
