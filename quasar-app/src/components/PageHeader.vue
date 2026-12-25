<template>
  <div class="tw-flex tw-flex-wrap tw-items-end tw-justify-between tw-gap-4 tw-mb-6">
    <div class="tw-min-w-0">
      <div v-if="crumbs.length" class="tw-flex tw-items-center tw-gap-1 tw-text-xs tw-text-slate-500 tw-mb-1.5">
        <template v-for="(crumb, i) in crumbs" :key="i">
          <q-icon v-if="i > 0" name="chevron_right" size="14px" />
          <span :class="i === crumbs.length - 1 ? 'tw-text-slate-700 tw-font-medium' : ''">{{ crumb }}</span>
        </template>
      </div>
      <h1 class="tw-m-0 tw-text-2xl tw-leading-tight tw-font-bold tw-text-slate-900 tw-tracking-tight">
        {{ title || $route.meta.title }}
      </h1>
      <p v-if="subtitle" class="tw-m-0 tw-mt-1 tw-text-sm si-muted">{{ subtitle }}</p>
    </div>
    <div class="tw-flex tw-flex-wrap tw-items-center tw-gap-2">
      <slot name="actions" />
    </div>
  </div>
</template>

<script>
export default {
  name: 'PageHeader',
  props: {
    title: { type: String, default: '' },
    subtitle: { type: String, default: '' }
  },
  computed: {
    crumbs () {
      const meta = this.$route.meta
      // Breadcrumbs only for pages inside a section (not top-level pages like the dashboard)
      return meta.section ? [meta.section, this.title || meta.title] : []
    }
  }
}
</script>
