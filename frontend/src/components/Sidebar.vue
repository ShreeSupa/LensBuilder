<template>
  <aside class="flex h-full shrink-0 flex-col border-r border-gray-200 bg-gray-50 p-2 transition-all" :class="store.mini ? 'w-14' : 'w-60'">
    <Dropdown :options="menu" placement="left">
      <template #default="{ open }">
        <button class="flex w-full items-center gap-2.5 rounded-lg p-1.5 text-left hover:bg-white hover:shadow-sm" :class="open && 'bg-white shadow-sm'">
          <img :src="logo" class="h-8 w-8 shrink-0 rounded-lg" alt="" />
          <span v-if="!store.mini" class="min-w-0 flex-1">
            <span class="block truncate text-base font-semibold">Lens Builder</span>
            <span class="block truncate text-sm text-gray-600">{{ clientName }}</span>
          </span>
          <FeatherIcon v-if="!store.mini" name="chevron-down" class="h-4 w-4 text-gray-600" />
        </button>
      </template>
    </Dropdown>
    <nav class="mt-3 flex flex-col gap-0.5">
      <router-link v-for="l in links" :key="l.to" :to="l.to" :title="l.label" class="flex h-8 items-center gap-2.5 rounded-lg px-2 text-base text-gray-700 hover:bg-gray-200" active-class="!bg-white !text-gray-900 shadow-sm" :class="store.mini && 'justify-center px-0'">
        <FeatherIcon :name="l.icon" class="h-4 w-4 shrink-0" /><span v-if="!store.mini" class="truncate">{{ l.label }}</span>
      </router-link>
    </nav>
    <nav class="mt-auto flex flex-col gap-0.5">
      <router-link v-for="l in bottom" :key="l.to" :to="l.to" :title="l.label" class="flex h-8 items-center gap-2.5 rounded-lg px-2 text-base text-gray-700 hover:bg-gray-200" active-class="!bg-white !text-gray-900 shadow-sm" :class="store.mini && 'justify-center px-0'">
        <FeatherIcon :name="l.icon" class="h-4 w-4 shrink-0" /><span v-if="!store.mini">{{ l.label }}</span>
      </router-link>
      <button class="flex h-8 items-center gap-2.5 rounded-lg px-2 text-base text-gray-700 hover:bg-gray-200" :class="store.mini && 'justify-center px-0'" :title="store.mini ? 'Expand' : 'Collapse'" @click="toggle">
        <FeatherIcon :name="store.mini ? 'chevrons-right' : 'chevrons-left'" class="h-4 w-4" /><span v-if="!store.mini">Collapse</span>
      </button>
    </nav>
  </aside>
</template>
<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { Dropdown, FeatherIcon } from 'frappe-ui'
import { store, remember } from '../store'
const router = useRouter()
const logo = '/assets/lens_builder/lens-logo.svg'
const links = [
  { to: '/dashboard', icon: 'grid', label: 'Dashboard' },
  { to: '/properties', icon: 'home', label: 'Properties' },
  { to: '/inbox', icon: 'inbox', label: 'Inbox' },
  { to: '/runs', icon: 'file-text', label: 'Reports' },
  { to: '/groups', icon: 'users', label: 'Landlord groups' },
  { to: '/report-types', icon: 'book-open', label: 'Report types' },
]
const bottom = [{ to: '/settings', icon: 'settings', label: 'Settings' }, { to: '/help', icon: 'help-circle', label: 'Help' }]
const clientName = computed(() => store.boot?.clients.find((c) => c.name === store.client)?.client_name || 'No client')
const menu = computed(() => [
  { group: 'Clients', items: (store.boot?.clients || []).map((c) => ({ label: c.client_name + (c.name === store.client ? '  ✓' : ''), icon: 'briefcase', onClick: () => { store.client = c.name; remember('client', c.name); router.push('/dashboard') } })) },
  { group: 'Lens Builder', items: [
    { label: 'Settings', icon: 'settings', onClick: () => router.push('/settings') },
    { label: 'Open Desk', icon: 'monitor', onClick: () => (window.location.href = '/app/lens-property') },
    { label: 'Log out', icon: 'log-out', onClick: () => fetch('/api/method/logout', { method: 'POST', headers: { 'X-Frappe-CSRF-Token': window.csrf_token } }).then(() => (window.location.href = '/login')) },
  ] },
])
function toggle() { store.mini = !store.mini; remember('mini', store.mini ? '1' : '') }
</script>
