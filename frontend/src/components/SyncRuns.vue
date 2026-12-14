<template>
  <div class="mb-4 flex items-start justify-between"><div><h2 class="text-xl font-semibold">Sync runs</h2><p class="text-gray-600">Each time the mailbox was checked and something came in. Click a run to see its imports.</p></div><Button @click="load"><template #prefix><FeatherIcon name="refresh-cw" class="h-4 w-4" /></template>Refresh</Button></div>
  <table class="w-full text-base">
    <thead><tr class="border-b border-gray-200 text-left text-sm text-gray-600"><th class="py-2 pr-3 font-normal">Run</th><th class="pr-3 font-normal">Status</th><th class="pr-3 font-normal">Trigger</th><th class="pr-3 font-normal">Started</th><th class="pr-3 text-right font-normal">Duration</th><th class="pr-3 text-right font-normal">Imports</th><th class="pr-3 text-right font-normal">Found</th><th class="text-right font-normal">Filed</th></tr></thead>
    <tbody>
      <tr v-for="r in rows" :key="r.name" class="cursor-pointer border-b border-gray-100 hover:bg-gray-50" @click="$emit('open', r.name)">
        <td class="py-2 pr-3 font-mono text-sm">{{ r.name }}</td><td class="pr-3"><Pill :value="r.status" /></td><td class="pr-3">{{ r.trigger }}</td><td class="pr-3">{{ when(r.started) }}</td>
        <td class="pr-3 text-right">{{ dur(r) }}</td><td class="pr-3 text-right">{{ r.imports }}</td><td class="pr-3 text-right">{{ r.files_found }}</td><td class="text-right">{{ r.files_filed }}</td>
      </tr>
      <tr v-if="rows && !rows.length"><td colspan="8" class="py-8 text-center text-gray-500">No runs yet.</td></tr>
    </tbody>
  </table>
</template>
<script setup>
import { ref, onMounted } from 'vue'
import { Button, FeatherIcon, call } from 'frappe-ui'
import Pill from './Pill.vue'
import { toast, errText } from '../store'
defineEmits(['open'])
const rows = ref(null)
const when = (t) => (t ? new Date(t.replace(' ', 'T')).toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' }) : '')
const dur = (r) => (r.started && r.ended ? ((new Date(r.ended.replace(' ', 'T')) - new Date(r.started.replace(' ', 'T'))) / 1000).toFixed(1) + ' s' : '')
async function load() { try { rows.value = await call('lens_builder.api_sync.sync_runs') } catch (e) { toast(errText(e)) } }
onMounted(load)
</script>
