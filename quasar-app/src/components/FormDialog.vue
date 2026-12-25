<template>
  <q-dialog :model-value="modelValue" persistent @update:model-value="$emit('update:modelValue', $event)"
            @before-show="$emit('open')">
    <q-card class="si-dialog tw-max-w-[94vw]" :style="{ width }">
      <q-form @submit="$emit('submit')">
        <q-card-section class="tw-flex tw-items-center tw-gap-3 tw-pb-2">
          <div class="tw-h-10 tw-w-10 tw-rounded-xl tw-bg-brand-50 tw-text-brand-600 tw-flex tw-items-center tw-justify-center tw-shadow-bevel">
            <q-icon :name="icon" size="22px" />
          </div>
          <div class="tw-flex-1 tw-min-w-0">
            <div class="tw-text-lg tw-font-semibold tw-text-slate-900">{{ title }}</div>
            <div v-if="subtitle" class="tw-text-xs si-muted tw-truncate">{{ subtitle }}</div>
          </div>
          <q-btn flat round dense icon="close" class="tw-text-slate-500" @click="$emit('update:modelValue', false)" />
        </q-card-section>
        <q-card-section class="tw-max-h-[70vh] tw-overflow-y-auto">
          <slot />
        </q-card-section>
        <q-card-actions align="right" class="tw-px-4 tw-pb-4 tw-gap-2 tw-border-t tw-border-slate-100">
          <q-btn flat no-caps class="si-btn" label="Cancel" color="grey-8" @click="$emit('update:modelValue', false)" />
          <q-btn v-if="!readonly" type="submit" unelevated no-caps color="primary" class="si-btn si-btn-primary"
                 :label="submitLabel" :loading="saving" />
        </q-card-actions>
      </q-form>
    </q-card>
  </q-dialog>
</template>

<script>
/** Shared shell for create/edit dialogs: header with icon, scrollable body, Cancel / Save. */
export default {
  name: 'FormDialog',
  props: {
    modelValue: { type: Boolean, default: false },
    title: { type: String, required: true },
    subtitle: { type: String, default: '' },
    icon: { type: String, default: 'edit' },
    width: { type: String, default: '560px' },
    submitLabel: { type: String, default: 'Save' },
    saving: { type: Boolean, default: false },
    readonly: { type: Boolean, default: false }
  },
  emits: ['update:modelValue', 'submit', 'open']
}
</script>
