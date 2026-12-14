<template><span class="pill" :class="cls">{{ label }}</span></template>
<script setup>
import { computed } from 'vue'
const props = defineProps({ value: String, empty: { type: String, default: 'Not started' } })
const map = { Sent: 'bg-green-100 text-green-700', Approved: 'bg-green-100 text-green-700', Built: 'bg-blue-100 text-blue-700', 'In review': 'bg-blue-100 text-blue-700', Ready: 'bg-amber-100 text-amber-700', Draft: 'bg-amber-100 text-amber-700', Collecting: 'bg-amber-100 text-amber-700', Matched: 'bg-blue-100 text-blue-700', Used: 'bg-green-100 text-green-700', Unmatched: 'bg-red-100 text-red-700', Error: 'bg-red-100 text-red-700', Missing: 'bg-red-100 text-red-700', Loaded: 'bg-green-100 text-green-700', Success: 'bg-green-100 text-green-700', 'Loaded with problems': 'bg-amber-100 text-amber-700', Partial: 'bg-amber-100 text-amber-700', Failed: 'bg-red-100 text-red-700', Running: 'bg-blue-100 text-blue-700' }
const label = computed(() => props.value || props.empty)
const cls = computed(() => map[props.value] || 'bg-gray-100 text-gray-600')
</script>
