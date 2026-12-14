<template>
  <template v-if="sel">
    <div class="mb-4 flex items-center gap-3"><Button @click="sel = null">‹ Import log</Button><h2 class="text-xl font-semibold">{{ sel.file_name }}</h2><Pill :value="sel.status" /></div>
    <div class="grid grid-cols-2 gap-4">
      <div class="rounded-lg border border-gray-200 p-4"><h3 class="mb-3 font-semibold">File</h3>
        <dl class="grid grid-cols-[9rem_1fr] gap-y-2 text-base"><dt class="text-gray-600">File name</dt><dd>{{ sel.file_name }}</dd><dt class="text-gray-600">SHA-256</dt><dd class="break-all font-mono text-sm">{{ sel.sha256 }}</dd><dt class="text-gray-600">Size</dt><dd>{{ (sel.size / 1024).toFixed(1) }} KB</dd><dt class="text-gray-600">Source</dt><dd>{{ sel.source }}</dd></dl></div>
      <div class="rounded-lg border border-gray-200 p-4"><h3 class="mb-3 font-semibold">Received</h3>
        <dl class="grid grid-cols-[9rem_1fr] gap-y-2 text-base"><dt class="text-gray-600">Received at</dt><dd>{{ when(sel.received_on) }}</dd><dt class="text-gray-600">Loaded at</dt><dd>{{ when(sel.loaded_on) }}</dd><dt class="text-gray-600">Sender</dt><dd class="break-all">{{ sel.sender || '—' }}</dd><dt class="text-gray-600">Email message ID</dt><dd class="break-all text-sm">{{ sel.message_id || '—' }}</dd><dt class="text-gray-600">Sync run</dt><dd class="font-mono text-sm">{{ sel.sync_run || '—' }}</dd>
          <dt class="text-gray-600">Property</dt><dd><router-link v-if="sel.property" :to="'/properties/' + sel.property" class="underline">{{ sel.property_name || sel.property }}</router-link><span v-else>—</span></dd><dt class="text-gray-600">Period</dt><dd>{{ monthLabel(sel.period) || '—' }}</dd></dl></div>
    </div>
    <div class="mt-4 rounded-lg border border-gray-200 p-4"><h3 class="mb-3 font-semibold">Result</h3>
      <div class="mb-4 grid grid-cols-3 gap-4"><div><div class="text-sm text-gray-600">Reports found</div><div class="text-2xl font-semibold">{{ sel.files_found }}</div></div><div><div class="text-sm text-gray-600">Filed</div><div class="text-2xl font-semibold">{{ sel.files_filed }}</div></div><div><div class="text-sm text-gray-600">Problems</div><div class="text-2xl font-semibold">{{ probs.length }}</div></div></div>
      <table class="w-full text-base"><thead><tr class="border-b border-gray-200 text-left text-sm text-gray-600"><th class="py-2 pr-3 font-normal">Report file</th><th class="pr-3 font-normal">Report type</th><th class="pr-3 font-normal">Property</th><th class="pr-3 font-normal">Month</th><th class="pr-3 text-right font-normal">Pages</th><th class="font-normal">Status</th></tr></thead>
        <tbody><tr v-for="f in sel.files" :key="f.name" class="border-b border-gray-100"><td class="py-2 pr-3">{{ f.file_name }}</td><td class="pr-3">{{ f.report_type || '—' }}</td><td class="pr-3">{{ f.property || '—' }}</td><td class="pr-3">{{ monthLabel(f.period) }}</td><td class="pr-3 text-right">{{ f.pages || '' }}</td><td><Pill :value="f.status" /> <span v-if="f.match_note" class="text-sm text-gray-500">{{ f.match_note }}</span></td></tr></tbody></table>
      <h4 class="mb-1 mt-4 font-semibold">Problems</h4><ul v-if="probs.length" class="list-disc pl-5"><li v-for="p in probs" :key="p">{{ p }}</li></ul><p v-else class="text-gray-500">None.</p>
    </div>
  </template>
  <template v-else>
    <div class="mb-4"><h2 class="text-xl font-semibold">Import log</h2><p class="text-gray-600">Every zip or file received, with what was filed from it.</p></div>
    <div class="mb-3 flex items-center gap-2">
      <FormControl v-model="q" placeholder="File, property or SHA-256" class="w-72" @update:model-value="later" />
      <FormControl v-model="status" type="select" :options="[{ label: 'Any status', value: '' }, 'Loaded', 'Loaded with problems', 'Failed']" @update:model-value="load" />
      <button v-if="run" class="rounded-full bg-gray-100 px-2.5 py-1 text-sm" @click="$emit('clear-run')">Run {{ run }} ×</button>
      <span class="ml-auto text-sm text-gray-500">{{ rows?.length ?? '' }} shown</span>
    </div>
    <table class="w-full text-base">
      <thead><tr class="border-b border-gray-200 text-left text-sm text-gray-600"><th class="py-2 pr-3 font-normal">File name</th><th class="pr-3 font-normal">Status</th><th class="pr-3 font-normal">Property</th><th class="pr-3 font-normal">Source</th><th class="pr-3 text-right font-normal">Found</th><th class="pr-3 text-right font-normal">Filed</th><th class="pr-3 font-normal">Received at</th><th class="font-normal">Sync run</th></tr></thead>
      <tbody>
        <tr v-for="r in rows" :key="r.name" class="cursor-pointer border-b border-gray-100 hover:bg-gray-50" @click="open(r.name)">
          <td class="py-2 pr-3"><div class="font-medium">{{ r.file_name }}</div><div class="font-mono text-xs text-gray-500">{{ (r.sha256 || '').slice(0, 16) }}…</div></td><td class="pr-3"><Pill :value="r.status" /></td><td class="pr-3">{{ r.property || '—' }}</td><td class="pr-3">{{ r.source }}</td>
          <td class="pr-3 text-right">{{ r.files_found }}</td><td class="pr-3 text-right">{{ r.files_filed }}</td><td class="pr-3">{{ when(r.received_on) }}</td><td class="font-mono text-sm">{{ r.sync_run || '—' }}</td>
        </tr>
        <tr v-if="rows && !rows.length"><td colspan="8" class="py-8 text-center text-gray-500">No imports yet. New emails and uploads are logged here.</td></tr>
      </tbody>
    </table>
  </template>
</template>
<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { Button, FormControl, call } from 'frappe-ui'
import Pill from './Pill.vue'
import { toast, errText, monthLabel } from '../store'
const props = defineProps({ run: String })
defineEmits(['clear-run'])
const rows = ref(null), sel = ref(null), q = ref(''), status = ref('')
const probs = computed(() => (sel.value?.problems || '').split('\n').filter(Boolean))
const when = (t) => (t ? new Date(t.replace(' ', 'T')).toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' }) : '')
async function load() { try { rows.value = await call('lens_builder.api_sync.import_logs', { q: q.value, status: status.value, sync_run: props.run || '' }) } catch (e) { toast(errText(e)) } }
let t; const later = () => { clearTimeout(t); t = setTimeout(load, 300) }
async function open(name) { try { sel.value = await call('lens_builder.api_sync.import_log', { name }) } catch (e) { toast(errText(e)) } }
watch(() => props.run, load)
onMounted(load)
</script>
