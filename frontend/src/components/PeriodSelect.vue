<template>
  <select v-model="store.period" class="h-7 rounded-lg border-0 bg-gray-100 py-0 pl-2.5 pr-7 text-base leading-7 hover:bg-gray-200 focus:ring-0" aria-label="Report month" @change="remember('period', store.period)">
    <option v-for="o in options" :key="o.value" :value="o.value">{{ o.label }}</option>
  </select>
</template>
<script setup>
import { computed } from 'vue'
import { store, remember, monthOptions } from '../store'
const options = computed(() => { const o = monthOptions(); if (!o.some((x) => x.value === store.period)) o.unshift({ value: store.period, label: store.period.slice(0, 7) }); return o })
</script>
