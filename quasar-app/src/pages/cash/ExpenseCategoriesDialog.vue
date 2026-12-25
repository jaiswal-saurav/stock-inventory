<template>
  <q-dialog :model-value="modelValue" @update:model-value="$emit('update:modelValue', $event)" @before-show="load">
    <q-card class="si-dialog tw-max-w-[94vw]" style="width: 560px">
      <q-card-section class="tw-flex tw-items-center tw-gap-3 tw-pb-2">
        <div class="tw-h-10 tw-w-10 tw-rounded-xl tw-bg-brand-50 tw-text-brand-600 tw-flex tw-items-center tw-justify-center tw-shadow-bevel">
          <q-icon name="category" size="22px" />
        </div>
        <div class="tw-flex-1">
          <div class="tw-text-lg tw-font-semibold tw-text-slate-900">Expense and income categories</div>
          <div class="tw-text-xs si-muted">Rename or switch off a category. Categories in use are never deleted.</div>
        </div>
        <q-btn flat round dense icon="close" class="tw-text-slate-500" @click="$emit('update:modelValue', false)" />
      </q-card-section>

      <q-card-section class="tw-pt-2">
        <q-btn-toggle v-model="kind" dense no-caps unelevated rounded toggle-color="primary" color="grey-2" text-color="grey-8" class="tw-mb-3"
                      :options="[{ label: 'Expenses', value: 'expense' }, { label: 'Income', value: 'income' }]" />
        <form class="tw-flex tw-gap-2 tw-mb-3" @submit.prevent="add">
          <q-input v-model="newName" class="si-field tw-flex-1" outlined dense :label="`New ${kind} category`" hide-bottom-space
                   :error="!!error" :error-message="error" />
          <q-btn type="submit" unelevated no-caps color="primary" class="si-btn si-btn-primary" icon="add" label="Add" :loading="saving" :disable="!newName.trim()" />
        </form>
        <div v-if="loading" class="tw-py-4"><q-linear-progress indeterminate color="primary" /></div>
        <div v-else class="tw-rounded-xl tw-ring-1 tw-ring-slate-200 tw-divide-y tw-divide-slate-100 tw-max-h-[340px] tw-overflow-y-auto">
          <div v-for="c in shown" :key="c.id" class="tw-flex tw-items-center tw-gap-3 tw-px-3 tw-py-2">
            <q-input v-if="editing === c.id" v-model="editName" class="si-field tw-flex-1" outlined dense autofocus hide-bottom-space
                     @keyup.enter="rename(c)" @keyup.esc="editing = null" />
            <span v-else class="tw-flex-1" :class="c.is_active ? 'tw-text-slate-800' : 'tw-text-slate-400 tw-line-through'">{{ c.name }}</span>
            <template v-if="editing === c.id">
              <q-btn flat dense round icon="check" color="primary" @click="rename(c)" />
              <q-btn flat dense round icon="close" class="tw-text-slate-500" @click="editing = null" />
            </template>
            <template v-else>
              <q-btn flat dense round icon="edit" class="tw-text-slate-500" @click="startEdit(c)"><q-tooltip>Rename</q-tooltip></q-btn>
              <q-toggle :model-value="c.is_active" dense @update:model-value="v => setActive(c, v)"><q-tooltip>{{ c.is_active ? 'In use' : 'Switched off' }}</q-tooltip></q-toggle>
            </template>
          </div>
        </div>
      </q-card-section>
    </q-card>
  </q-dialog>
</template>

<script>
import { api, notifyError, withIdempotency } from '@/boot/axios'

export default {
  name: 'ExpenseCategoriesDialog',
  props: { modelValue: { type: Boolean, default: false } },
  emits: ['update:modelValue', 'changed'],
  data () {
    return { categories: [], loading: false, kind: 'expense', newName: '', error: '', saving: false, editing: null, editName: '' }
  },
  computed: {
    shown () { return this.categories.filter(c => c.kind === this.kind) }
  },
  methods: {
    async load () {
      this.loading = true
      this.error = ''
      try {
        this.categories = (await api.get('/expense-categories')).data.data
      } catch (err) { notifyError(err) } finally { this.loading = false }
    },
    async add () {
      this.error = ''
      this.saving = true
      try {
        await api.post('/expense-categories', { kind: this.kind, name: this.newName.trim() }, withIdempotency())
        this.newName = ''
        await this.load()
        this.$emit('changed')
      } catch (err) {
        this.error = err.details?.name || err.message
      } finally { this.saving = false }
    },
    startEdit (c) {
      this.editing = c.id
      this.editName = c.name
    },
    async rename (c) {
      if (!this.editName.trim() || this.editName.trim() === c.name) { this.editing = null; return }
      try {
        await api.patch(`/expense-categories/${c.id}`, { name: this.editName.trim() }, withIdempotency())
        this.editing = null
        await this.load()
        this.$emit('changed')
      } catch (err) { notifyError(err) }
    },
    async setActive (c, value) {
      try {
        await api.patch(`/expense-categories/${c.id}`, { is_active: value }, withIdempotency())
        c.is_active = value
        this.$emit('changed')
      } catch (err) { notifyError(err) }
    }
  }
}
</script>
