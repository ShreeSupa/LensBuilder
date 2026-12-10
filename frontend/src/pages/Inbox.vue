<template>
  <PageBar>Inbox
    <template #actions>
      <Select v-model="status" :options="['Needs filing', 'Matched', 'Used', 'All']" class="w-36" />
      <Button @click="files.reload()"><FeatherIcon name="refresh-cw" class="h-4 w-4" /></Button>
    </template>
  </PageBar>
  <div class="flex-1 overflow-auto p-5">
    <p class="mb-3 text-gray-600">Every file received from {{ sys }}, with where it was filed. Files the app could not place wait here for you.</p>
    <table class="tbl w-full">
      <thead><tr><th>File</th><th>Property</th><th>Report</th><th>Month</th><th>Status</th><th>Received</th><th></th></tr></thead>
      <tbody>
        <tr v-for="f in files.data || []" :key="f.name">
          <td><a v-if="f.pdf_file" :href="f.pdf_file" target="_blank" class="hover:underline">{{ f.file_name }}</a><span v-else>{{ f.file_name }}</span><div v-if="f.match_note" class="text-xs text-gray-500">{{ f.match_note }}</div></td>
          <td>{{ f.property || '–' }}</td><td>{{ f.report_type || '–' }}</td><td class="whitespace-nowrap">{{ monthLabel(f.period) }}</td>
          <td><Pill :value="f.status" /></td><td class="whitespace-nowrap text-sm text-gray-600">{{ (f.received_on || '').slice(0, 16) }}</td>
          <td class="whitespace-nowrap text-right"><Button size="sm" @click="openAssign(f)">File it</Button></td>
        </tr>
        <tr v-if="files.data && !files.data.length"><td colspan="7" class="py-10 text-center text-gray-500">{{ status === 'Needs filing' ? 'Nothing waiting. Every received file is filed.' : 'No files.' }}</td></tr>
      </tbody>
    </table>
  </div>
  <Dialog v-model="show" :options="{ title: 'File ' + (cur?.file_name || '') }">
    <template #body-content>
      <div class="space-y-3">
        <FormControl v-model="form.property" type="select" label="Property" :options="propOpts" />
        <FormControl v-model="form.report_type" type="select" label="Report" :options="typeOpts" />
        <FormControl v-model="form.period" type="select" label="Month" :options="monthOptions(18)" />
      </div>
    </template>
    <template #actions><div class="flex justify-end gap-2"><Button @click="show = false">Cancel</Button><button class="btn-lens" @click="assign">File it</button></div></template>
  </Dialog>
</template>
<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { Button, Dialog, FeatherIcon, FormControl, Select, call, createResource } from 'frappe-ui'
import PageBar from '../components/PageBar.vue'
import Pill from '../components/Pill.vue'
import { store, monthLabel, monthOptions, toast, errText } from '../store'
const status = ref('Needs filing')
const sys = computed(() => store.boot?.clients.find((c) => c.name === store.client)?.accounting_system || 'the accounting system')
const filt = () => status.value === 'Needs filing' ? [['status', 'in', ['Unmatched', 'Error', 'New']]] : status.value === 'All' ? [] : [['status', '=', status.value]]
const files = createResource({ url: 'frappe.client.get_list', makeParams: () => ({ doctype: 'Lens Inbound File', fields: ['name', 'file_name', 'property', 'report_type', 'period', 'status', 'received_on', 'pdf_file', 'match_note'], filters: filt(), order_by: 'received_on desc', limit_page_length: 200 }), auto: true })
watch(status, () => files.reload())
const props_ = createResource({ url: 'frappe.client.get_list', makeParams: () => ({ doctype: 'Lens Property', fields: ['name', 'property_name'], filters: { client: store.client }, limit_page_length: 0, order_by: 'property_name asc' }), auto: true })
const types = createResource({ url: 'frappe.client.get_list', params: { doctype: 'Lens Report Type', fields: ['name'], limit_page_length: 0, order_by: 'name asc' }, auto: true })
const propOpts = computed(() => (props_.data || []).map((p) => ({ label: `${p.name} · ${p.property_name}`, value: p.name })))
const typeOpts = computed(() => (types.data || []).map((t) => t.name))
const show = ref(false), cur = ref(null), form = reactive({ property: '', report_type: '', period: '' })
function openAssign(f) { cur.value = f; Object.assign(form, { property: f.property || '', report_type: f.report_type || '', period: f.period || store.period }); show.value = true }
async function assign() {
  try { await call('lens_builder.api.assign_file', { name: cur.value.name, ...form }); show.value = false; toast('Filed'); files.reload() } catch (e) { toast(errText(e)) }
}
</script>
