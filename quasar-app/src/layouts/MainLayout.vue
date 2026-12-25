<template>
  <q-layout view="lHh Lpr lFf">
    <q-header class="tw-flex tw-bg-white tw-text-black tw-h-16 tw-border-b tw-border-gray-200">
      <q-toolbar>
        <q-btn
          flat
          dense
          round
          icon="menu"
          aria-label="Menu"
          @click="toggleLeftDrawer"
        />

        <q-toolbar-title>StockInvoice</q-toolbar-title>

        <div
          class="tw-cursor-pointer tw-flex tw-items-center tw-text-base tw-bg-[#1C274C0A] tw-text-[#1C274C] tw-w-auto tw-px-6 tw-h-12 tw-rounded-xl"
        >
          {{ authstore.session?.first_name || '' }} {{ authstore.session?.last_name || '' }}
          <img src="../assets/icon.svg" class="tw-pl-2" alt="User" />
          <q-menu fit class="tw-shadow-none tw-border">
            <q-list style="min-width: 100px">
              <q-item clickable v-close-popup @click="logout">
                <q-item-section>Sign Out</q-item-section>
              </q-item>
            </q-list>
          </q-menu>
        </div>
      </q-toolbar>
    </q-header>

    <q-drawer
      v-model="leftDrawerOpen"
      show-if-above
      class="tw-bg-[#081226] tw-text-white tw-h-screen tw-w-full"
    >
      <div class="tw-flex tw-flex-col tw-h-full">
        <div class="tw-flex-grow">
          <div class="tw-flex tw-flex-col tw-items-center tw-mt-6 tw-px-4 tw-py-4">
            <q-icon name="inventory_2" size="44px" />
            <h1 class="tw-text-lg tw-font-semibold tw-mt-2">StockInvoice</h1>
            <div class="tw-border-b-2 tw-w-[15rem] tw-mt-4 tw-border-white/20"></div>
          </div>

          <nav class="tw-p-4 tw-space-y-2">
            <router-link
              v-for="item in navItems"
              :key="item.to"
              :to="item.to"
              class="tw-h-[34.4px] tw-flex tw-items-center tw-w-full tw-px-4 tw-py-2 tw-rounded-lg tw-no-underline"
              :class="isActive(item.to)
                ? 'tw-bg-blue-600 tw-text-white'
                : 'tw-text-gray-300 hover:tw-bg-white/10'"
            >
              <q-icon :name="item.icon" size="18px" />
              <span class="tw-text-base tw-ml-2">{{ item.label }}</span>
            </router-link>
          </nav>
        </div>
      </div>
    </q-drawer>

    <q-page-container>
      <router-view />
    </q-page-container>
  </q-layout>
</template>

<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useQuasar } from 'quasar'
import { axiosInstance } from '@/boot/axios'
import { authStore } from '@/stores/auth'

const $q = useQuasar()
const route = useRoute()
const router = useRouter()
const authstore = authStore()

const leftDrawerOpen = ref(false)

// Add an entry here for each new page registered in src/router/routes.js
const navItems = [
  { label: 'Dashboard', icon: 'dashboard', to: '/' }
]

function isActive (to) {
  return route.path === to
}

function toggleLeftDrawer () {
  leftDrawerOpen.value = !leftDrawerOpen.value
}

async function logout () {
  try {
    const { data } = await axiosInstance.get('/logout')
    if (data.ok) {
      authstore.destroyLoginSession()
      router.push('/login')
    }
  } catch (err) {
    $q.notify({ message: err.message, color: 'red', position: 'top' })
  }
}
</script>
