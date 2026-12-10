<template>
  <PageBar>Reports<template #actions><PeriodSelect /><Button @click="runs.reload()"><FeatherIcon name="refresh-cw" class="h-4 w-4" /></Button></template></PageBar>
  <div class="flex-1 overflow-auto p-5">
    <table class="tbl w-full">
      <thead><tr><th>Property</th><th>Status</th><th>Waiting for</th><th class="!text-right">Pages</th><th>Built</th><th></th></tr></thead>
      <tbody>
        <tr v-for="r in runs.data || []" :key="r.name">
          <td><router-link :to="'/properties/' + encodeURIComponent(r.property)" class="font-medium hover:underline">{{ r.property }}</router-link></td>
          <td><Pill :value="r.status" /></td><td class="text-sm text-gray-600">{{ (r.missing_reports || '').split('\n').join(', ') }}</td>
          <td class="text-right tabular-nums">{{ r.page_count || '' }}</td><td class="text-sm text-gray-600">{{ (r.built_on || '').slice(0, 16) }}</td>
          <td class="whitespace-nowrap text-right">
            <Button size="sm" @click="act(r, 'build')">Build</Button>
            <Button v-if="r.output_file" size="sm" class="ml-1" @click="prev = r">Preview</Button>
            <a v-if="r.output_file" :href="r.output_file" target="_blank" class="btn-lens ml-1 !h-6 !px-2 text-sm">Download</a>
            <Button v-if="r.status === 'Built'" size="sm" class="ml-1" @click="act(r, 'mark_sent')">Mark sent</Button>
          </td>
        </tr>
        <tr v-if="runs.data && !runs.data.length"><td colspan="6" class="py-10 text-center text-gray-500">No reports for {{ monthLabel(store.period) }} yet. They appear as files arrive.</td></tr>
      </tbody>
    </table>
  </div>
  <Dialog :model-value="!!prev" :options="{ size: '5xl' }" @update:model-value="(v) => !v && (prev = null)">
    <template #body>
      <div class="p-3"><PdfViewer v-if="prev" :src="prev.output_file + '?v=' + (prev.built_on || '')" :title="`${prev.property} · ${monthLabel(store.period)}`" height="80vh" /></div>
    </template>
  </Dialog>
</template>
<script setup>
import { ref, watch } from 'vue'
import { Button, Dialog, FeatherIcon, call, createResource } from 'frappe-ui'
import PdfViewer from '../components/PdfViewer.vue'
import PageBar from '../components/PageBar.vue'
import PeriodSelect from '../components/PeriodSelect.vue'
import Pill from '../components/Pill.vue'
import { store, monthLabel, toast, errText } from '../store'
const runs = createResource({ url: 'frappe.client.get_list', makeParams: () => ({ doctype: 'Lens Report Run', fields: ['name', 'property', 'status', 'missing_reports', 'page_count', 'built_on', 'output_file'], filters: { period: store.period, client: store.client }, order_by: 'property asc', limit_page_length: 0 }), auto: true })
watch(() => store.period, () => runs.reload())
const prev = ref(null)
async function act(r, action) { try { await call('lens_builder.api.run_action', { name: r.name, action }); toast(action === 'build' ? 'Built' : 'Marked sent'); runs.reload() } catch (e) { toast(errText(e)) } }
</script>
