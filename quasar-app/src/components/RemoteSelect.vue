<template>
  <q-select
    :model-value="selected"
    class="si-field"
    outlined
    dense
    use-input
    fill-input
    hide-selected
    :input-debounce="300"
    :options="options"
    :option-label="labelOf"
    option-value="id"
    :label="label"
    :clearable="clearable"
    :loading="loading"
    :disable="disable"
    :readonly="readonly"
    :error="error"
    :error-message="errorMessage"
    :hint="hint"
    :autofocus="autofocus"
    @filter="onFilter"
    @update:model-value="onSelect"
  >
    <template #option="scope">
      <q-item v-bind="scope.itemProps">
        <q-item-section>
          <q-item-label>{{ labelOf(scope.opt) }}</q-item-label>
          <q-item-label v-if="captionOf(scope.opt)" caption>{{ captionOf(scope.opt) }}</q-item-label>
        </q-item-section>
      </q-item>
    </template>
    <template #no-option>
      <q-item><q-item-section class="tw-text-slate-500">{{ loading ? 'Searching…' : 'No matches' }}</q-item-section></q-item>
    </template>
    <template v-if="$slots.after" #after><slot name="after" /></template>
  </q-select>
</template>

<script>
/**
 * Select whose options are searched on the server (`GET endpoint?q=...`).
 * v-model is the record id. Emits `selected` with the whole record.
 * When given an id it hasn't loaded, it fetches `GET endpoint/<id>` to show the label.
 */
import { api, notifyError } from '@/boot/axios'

export default {
  name: 'RemoteSelect',
  props: {
    modelValue: { type: [Number, String], default: null },
    endpoint: { type: String, required: true },
    label: { type: String, default: '' },
    optionLabel: { type: [String, Function], default: 'name' },
    optionCaption: { type: Function, default: null },
    params: { type: Object, default: () => ({}) },
    clearable: { type: Boolean, default: false },
    disable: { type: Boolean, default: false },
    readonly: { type: Boolean, default: false },
    autofocus: { type: Boolean, default: false },
    error: { type: Boolean, default: false },
    errorMessage: { type: String, default: '' },
    hint: { type: String, default: undefined },
    initial: { type: Object, default: null } // record already known by the parent (skips a fetch)
  },
  emits: ['update:modelValue', 'selected'],

  data () {
    return { options: [], selected: null, loading: false }
  },

  watch: {
    modelValue: { immediate: true, handler: 'syncSelected' }
  },

  methods: {
    labelOf (row) {
      if (!row) return ''
      return typeof this.optionLabel === 'function' ? this.optionLabel(row) : row[this.optionLabel]
    },
    captionOf (row) {
      return this.optionCaption ? this.optionCaption(row) : ''
    },

    async syncSelected (id) {
      if (id === null || id === undefined || id === '') { this.selected = null; return }
      if (this.selected && String(this.selected.id) === String(id)) return
      const known = (this.initial && String(this.initial.id) === String(id) && this.initial) ||
        this.options.find(o => String(o.id) === String(id))
      if (known) { this.selected = known; return }
      try {
        const { data } = await api.get(`${this.endpoint}/${id}`)
        this.selected = data.data
      } catch (err) {
        if (err.status !== 404) notifyError(err)
        this.selected = null
      }
    },

    async onFilter (q, update, abort) {
      this.loading = true
      try {
        const { data } = await api.get(this.endpoint, { params: { q: q || undefined, page_size: 20, ...this.params } })
        update(() => { this.options = data.items })
      } catch (err) {
        notifyError(err)
        abort()
      } finally {
        this.loading = false
      }
    },

    onSelect (row) {
      this.selected = row
      this.$emit('update:modelValue', row ? row.id : null)
      this.$emit('selected', row)
    }
  }
}
</script>
