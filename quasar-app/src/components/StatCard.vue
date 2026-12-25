<template>
  <component
    :is="to ? 'router-link' : 'div'"
    :to="to"
    class="si-card si-tilt tw-block tw-p-5 tw-no-underline tw-text-inherit tw-relative tw-overflow-hidden"
  >
    <!-- soft colour wash in the corner for depth -->
    <div class="tw-absolute -tw-right-10 -tw-top-10 tw-h-32 tw-w-32 tw-rounded-full tw-opacity-[0.08]" :style="{ background: color }" />
    <div class="tw-flex tw-items-start tw-justify-between tw-gap-3">
      <div class="tw-min-w-0">
        <div class="si-eyebrow">{{ label }}</div>
        <div class="tw-mt-2 tw-text-[28px] tw-leading-none tw-font-bold tw-text-slate-900 tw-tracking-tight">
          <q-skeleton v-if="loading" type="text" width="64px" height="32px" />
          <template v-else>{{ value }}</template>
        </div>
        <div v-if="hint" class="tw-mt-2 tw-text-xs si-muted">{{ hint }}</div>
      </div>
      <!-- 3D icon tile: gradient + bevel + coloured drop shadow -->
      <div
        class="tw-h-12 tw-w-12 tw-shrink-0 tw-rounded-2xl tw-flex tw-items-center tw-justify-center tw-shadow-bevel"
        :style="{ background: `linear-gradient(145deg, ${color}, ${shade})`, boxShadow: `0 10px 20px -8px ${color}` }"
      >
        <q-icon :name="icon" size="24px" color="white" />
      </div>
    </div>
  </component>
</template>

<script>
export default {
  name: 'StatCard',
  props: {
    label: { type: String, required: true },
    value: { type: [String, Number], default: '—' },
    hint: { type: String, default: '' },
    icon: { type: String, default: 'insights' },
    color: { type: String, default: '#3b65f5' },
    shade: { type: String, default: '#1d35d7' },
    loading: { type: Boolean, default: false },
    to: { type: [String, Object], default: null }
  }
}
</script>
