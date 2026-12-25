<template>
  <q-layout view="lHh LpR lFf">
    <!-- Top bar -->
    <q-header class="tw-bg-white/85 tw-backdrop-blur tw-text-slate-800 tw-border-b tw-border-slate-200/80">
      <q-toolbar class="tw-h-16 tw-px-4 tw-gap-2">
        <q-btn flat round dense icon="menu" class="tw-text-slate-600" aria-label="Toggle menu" @click="ui.toggleDrawer()" />

        <!-- Quick navigation: type a page name and press Enter -->
        <q-select
          ref="quickNav"
          v-model="quickNavPick"
          class="si-field tw-w-full tw-max-w-md tw-ml-2"
          outlined
          dense
          use-input
          hide-selected
          fill-input
          input-debounce="0"
          :options="quickNavOptions"
          placeholder="Jump to… (Ctrl K)"
          @filter="filterQuickNav"
          @update:model-value="goQuickNav"
        >
          <template #prepend><q-icon name="search" size="20px" class="tw-text-slate-400" /></template>
          <template #option="scope">
            <q-item v-bind="scope.itemProps">
              <q-item-section avatar><q-icon :name="scope.opt.icon" class="tw-text-slate-500" /></q-item-section>
              <q-item-section>
                <q-item-label>{{ scope.opt.label }}</q-item-label>
                <q-item-label caption>{{ scope.opt.group }}</q-item-label>
              </q-item-section>
            </q-item>
          </template>
          <template #no-option>
            <q-item><q-item-section class="tw-text-slate-500">No matching page</q-item-section></q-item>
          </template>
        </q-select>

        <q-space />

        <div v-if="auth.business" class="tw-hidden md:tw-flex tw-items-center tw-gap-2 tw-mr-2 tw-px-3 tw-h-9 tw-rounded-control tw-bg-slate-100 tw-text-sm tw-text-slate-700">
          <q-icon name="storefront" size="18px" class="tw-text-slate-500" />
          {{ auth.business.name }}
        </div>

        <!-- User menu -->
        <q-btn flat no-caps class="tw-rounded-control tw-px-1.5">
          <div class="tw-flex tw-items-center tw-gap-2.5">
            <UserAvatar :name="auth.displayName" :size="34" />
            <div class="tw-hidden sm:tw-block tw-text-left tw-leading-tight">
              <div class="tw-text-sm tw-font-semibold tw-text-slate-800">{{ auth.displayName }}</div>
              <div class="tw-text-xs tw-text-slate-500">{{ roleLabel }}</div>
            </div>
            <q-icon name="expand_more" size="18px" class="tw-text-slate-500" />
          </div>
          <q-menu anchor="bottom right" self="top right" :offset="[0, 8]" class="si-dialog">
            <div class="tw-w-64">
              <div class="tw-p-4 tw-flex tw-items-center tw-gap-3 tw-border-b tw-border-slate-100">
                <UserAvatar :name="auth.displayName" :size="40" />
                <div class="tw-min-w-0">
                  <div class="tw-font-semibold tw-text-slate-900 tw-truncate">{{ auth.displayName }}</div>
                  <div class="tw-text-xs tw-text-slate-500 tw-truncate">{{ auth.user && auth.user.email }}</div>
                </div>
              </div>
              <q-list padding>
                <q-item v-if="auth.can('business.settings.view')" v-close-popup clickable :to="{ name: 'business-settings' }">
                  <q-item-section avatar><q-icon name="storefront" /></q-item-section>
                  <q-item-section>Business settings</q-item-section>
                </q-item>
                <q-item v-close-popup clickable @click="logout">
                  <q-item-section avatar><q-icon name="logout" color="negative" /></q-item-section>
                  <q-item-section class="tw-text-red-600">Sign out</q-item-section>
                </q-item>
              </q-list>
            </div>
          </q-menu>
        </q-btn>
      </q-toolbar>
    </q-header>

    <!-- Sidebar -->
    <q-drawer
      v-model="ui.drawerOpen"
      show-if-above
      :mini="ui.drawerMini"
      :width="264"
      :mini-width="76"
      class="tw-bg-ink-900 tw-text-white"
    >
      <div class="tw-flex tw-flex-col tw-h-full">
        <!-- Brand -->
        <div class="tw-flex tw-items-center tw-gap-3 tw-h-16 tw-px-5 tw-shrink-0">
          <div class="tw-h-9 tw-w-9 tw-shrink-0 tw-rounded-xl tw-flex tw-items-center tw-justify-center tw-shadow-bevel"
               style="background: linear-gradient(145deg, #3b65f5, #1d35d7); box-shadow: 0 8px 18px -8px #3b65f5">
            <q-icon name="inventory_2" size="20px" color="white" />
          </div>
          <div v-if="!ui.drawerMini" class="tw-leading-tight">
            <div class="tw-font-bold tw-text-[15px] tw-tracking-tight">Stock Inventory</div>
            <div class="tw-text-[11px] tw-text-slate-400">Wholesale management</div>
          </div>
        </div>

        <q-scroll-area class="tw-flex-1">
          <div v-for="group in visibleGroups" :key="group.label" class="tw-mt-4">
            <div v-if="!ui.drawerMini" class="tw-px-6 tw-mb-1.5 tw-text-[11px] tw-font-semibold tw-uppercase tw-tracking-wider tw-text-slate-500">
              {{ group.label }}
            </div>
            <div v-else class="tw-mx-5 tw-my-2 tw-border-t tw-border-white/10" />
            <q-list>
              <q-item
                v-for="item in group.items"
                :key="item.label"
                :to="item.to"
                exact
                clickable
                class="si-nav-item"
              >
                <q-item-section avatar><q-icon :name="item.icon" size="20px" /></q-item-section>
                <q-item-section>{{ item.label }}</q-item-section>
                <q-tooltip v-if="ui.drawerMini" anchor="center right" self="center left">{{ item.label }}</q-tooltip>
              </q-item>
            </q-list>
          </div>
        </q-scroll-area>

        <div class="tw-p-3 tw-border-t tw-border-white/10 tw-shrink-0">
          <q-btn
            flat
            dense
            no-caps
            class="tw-w-full tw-text-slate-400 tw-rounded-control"
            :icon="ui.drawerMini ? 'keyboard_double_arrow_right' : 'keyboard_double_arrow_left'"
            :label="ui.drawerMini ? '' : 'Collapse'"
            @click="ui.toggleMini()"
          />
        </div>
      </div>
    </q-drawer>

    <q-page-container>
      <router-view v-slot="{ Component }">
        <transition name="si-fade" mode="out-in">
          <component :is="Component" />
        </transition>
      </router-view>
    </q-page-container>
  </q-layout>
</template>

<script>
import { mapStores } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { NAV_GROUPS } from '@/config/navigation'
import { notifyError } from '@/boot/axios'
import UserAvatar from '@/components/UserAvatar.vue'

export default {
  name: 'MainLayout',
  components: { UserAvatar },

  data () {
    return {
      quickNavPick: null,
      quickNavFilter: ''
    }
  },

  computed: {
    ...mapStores(useAuthStore, useUiStore),
    // mapStores names them authStore / uiStore; short aliases for the template
    auth () { return this.authStore },
    ui () { return this.uiStore },

    visibleGroups () {
      return NAV_GROUPS
        .map(group => ({ ...group, items: group.items.filter(item => this.auth.can(item.permission)) }))
        .filter(group => group.items.length)
    },
    allPages () {
      return this.visibleGroups.flatMap(group => group.items.map(item => ({ ...item, group: group.label })))
    },
    quickNavOptions () {
      const needle = this.quickNavFilter.toLowerCase()
      return this.allPages.filter(p => !needle || p.label.toLowerCase().includes(needle))
    },
    roleLabel () {
      const roles = this.auth.user?.roles || []
      return roles.map(r => r.name).join(', ')
    }
  },

  watch: {
    // On phones the menu covers the page: close it once a page is chosen.
    '$route.fullPath' () {
      if (this.$q.screen.lt.md) this.ui.drawerOpen = false
    }
  },

  mounted () {
    window.addEventListener('keydown', this.onHotkey)
  },

  beforeUnmount () {
    window.removeEventListener('keydown', this.onHotkey)
  },

  methods: {
    onHotkey (e) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        this.$refs.quickNav.focus()
        this.$refs.quickNav.showPopup()
      }
    },
    filterQuickNav (val, update) {
      update(
        () => { this.quickNavFilter = val },
        // Highlight the first match so Enter opens it.
        ref => {
          if (val && ref.options.length) {
            ref.setOptionIndex(-1)
            ref.moveOptionSelection(1, true)
          }
        }
      )
    },
    goQuickNav (page) {
      if (page) this.$router.push(page.to)
      this.$nextTick(() => {
        this.quickNavPick = null
        this.$refs.quickNav.blur()
      })
    },
    async logout () {
      try {
        await this.auth.logout()
      } catch (err) {
        notifyError(err)
      }
      this.$router.replace({ name: 'login' })
    }
  }
}
</script>

<style>
.si-fade-enter-active,
.si-fade-leave-active {
  transition: opacity 0.15s ease, transform 0.15s ease;
}
.si-fade-enter-from {
  opacity: 0;
  transform: translateY(4px);
}
.si-fade-leave-to {
  opacity: 0;
}
</style>
