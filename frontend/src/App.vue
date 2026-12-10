<template>
  <div class="flex h-screen w-screen overflow-hidden bg-white text-gray-900">
    <Sidebar />
    <main class="flex min-w-0 flex-1 flex-col overflow-hidden">
      <div v-if="!store.boot" class="flex flex-1 items-center justify-center text-gray-500"><LoadingIndicator class="h-5 w-5" /></div>
      <div v-else-if="!store.boot.clients.length && $route.path !== '/settings'" class="p-10"><NoClient /></div>
      <router-view v-else :key="store.client" />
    </main>
    <transition name="fade"><div v-if="store.toast" class="fixed bottom-5 left-1/2 z-50 -translate-x-1/2 rounded-lg bg-gray-900 px-4 py-2 text-sm text-white shadow-lg">{{ store.toast }}</div></transition>
  </div>
</template>
<script setup>
import { onMounted } from 'vue'
import { LoadingIndicator } from 'frappe-ui'
import Sidebar from './components/Sidebar.vue'
import NoClient from './components/NoClient.vue'
import { store, loadBoot } from './store'
onMounted(loadBoot)
</script>
<style>.fade-enter-active,.fade-leave-active{transition:opacity .2s}.fade-enter-from,.fade-leave-to{opacity:0}</style>
