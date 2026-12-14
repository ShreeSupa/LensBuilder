<template>
  <PageBar><span class="text-gray-600">Settings</span><span class="text-gray-400">/</span><span>{{ doc?.client_name || 'New client' }}</span>
    <template #actions><Button @click="showNew = true"><template #prefix><FeatherIcon name="plus" class="h-4 w-4" /></template>New client</Button><button v-if="doc && !SYNC.includes(tab)" class="btn-lens" :disabled="saving" @click="save">Save</button></template>
  </PageBar>
  <div class="flex min-h-0 flex-1">
    <nav class="w-52 shrink-0 border-r border-gray-200 p-2">
      <template v-for="t in tabs" :key="t.v"><div v-if="t.v === 'sync'" class="mx-2.5 mb-1 mt-4 text-sm text-gray-500">Intake</div><button class="flex h-8 w-full items-center gap-2 rounded-lg px-2.5 text-left text-base" :class="tab === t.v ? 'bg-gray-200 text-gray-900' : 'text-gray-700 hover:bg-gray-100'" @click="tab = t.v"><FeatherIcon :name="t.icon" class="h-4 w-4" />{{ t.label }}</button></template>
    </nav>
    <div v-if="SYNC.includes(tab)" class="flex-1 overflow-auto p-6"><SyncSettings v-if="tab === 'sync'" /><SyncRuns v-else-if="tab === 'runs'" @open="(r) => { runFilter = r; tab = 'imports' }" /><ImportLog v-else :run="runFilter" @clear-run="runFilter = ''" /></div>
    <div v-else-if="!doc" class="p-8 text-gray-600">{{ store.client ? 'Loading…' : 'Create a client to begin.' }}</div>
    <div v-else class="flex-1 overflow-auto p-6">
      <div class="max-w-3xl">
        <template v-if="tab === 'client'">
          <h2 class="text-xl font-semibold">Client</h2><p class="mb-4 text-gray-600">A property management company with its own properties, branding and report rules.</p>
          <div class="grid grid-cols-2 gap-4">
            <FormControl v-model="doc.short_code" label="Short code" />
            <FormControl v-model="doc.accounting_system" label="Accounting system" description="e.g. Yardi, AppFolio, MRI" />
            <FormControl v-model="doc.report_name" label="Report name" />
            <FormControl v-model="doc.file_name_format" label="Output file name" description="{code}, {name}, {report}, {period}" />
            <FormControl v-model="doc.sender_emails" type="textarea" label="Reports come from" description="Email addresses, one per line. Only these are picked up." class="col-span-2" />
            <FormControl v-model="doc.enabled" type="checkbox" label="Enabled" />
          </div>
        </template>
        <template v-if="tab === 'brand'">
          <h2 class="text-xl font-semibold">Branding &amp; cover</h2><p class="mb-4 text-gray-600">Printed on the cover page and the top of every summary page.</p>
          <div class="text-sm text-gray-600">Letterhead</div>
          <div class="mt-1 overflow-hidden rounded-lg border border-gray-200 bg-white"><img v-if="doc.letterhead" :src="doc.letterhead" class="block w-full" alt="Letterhead" /><div v-else class="bg-gray-50 p-5 text-center text-gray-500">No letterhead — the client name is printed instead.</div></div>
          <div class="mb-4 mt-2 flex gap-2">
            <FileUploader file-types="image/png,image/jpeg" @success="(f) => (doc.letterhead = f.file_url)"><template #default="{ openFileSelector, uploading }"><Button :loading="uploading" @click="openFileSelector()">{{ doc.letterhead ? 'Replace image' : 'Upload image' }}</Button></template></FileUploader>
            <Button v-if="doc.letterhead" @click="doc.letterhead = ''">Remove</Button>
          </div>
          <div class="grid grid-cols-2 gap-4">
            <FormControl v-model="doc.cover_title" label="Cover title" /><FormControl v-model="doc.submit_label" label="“Submitted to” label" />
            <label class="text-sm text-gray-600">Accent colour<div class="mt-1 flex items-center gap-2"><input v-model="doc.accent_color" type="color" class="h-8 w-12 rounded border-0" /><span>{{ doc.accent_color }}</span></div></label>
            <FormControl v-model="doc.summary_title" label="Summary title" />
            <FormControl v-model="doc.cover_footer" type="textarea" label="Cover footer (one line per row)" class="col-span-2" />
          </div>
        </template>
        <template v-if="tab === 'props'">
          <h2 class="text-xl font-semibold">Properties</h2><p class="mb-4 text-gray-600">Import a sheet with a code column, a name column and a report column. One row per report, or the code once with its reports listed below (merged cells work).</p>
          <FormControl v-model="mode" type="select" label="How to import" :options="[{ label: 'Add new and update matching codes', value: 'merge' }, { label: 'Replace: deactivate properties not in the sheet', value: 'replace' }]" class="max-w-sm" />
          <FileUploader file-types=".xlsx,.csv" :upload-args="{ private: true }" @success="importSheet" class="mt-3"><template #default="{ openFileSelector, uploading }"><button class="btn-lens" :disabled="uploading" @click="openFileSelector()"><FeatherIcon name="upload" class="h-4 w-4" />Import spreadsheet</button></template></FileUploader>
          <p v-if="imported" class="mt-3 text-green-700">{{ imported }}</p>
        </template>
        <template v-if="tab === 'summary'">
          <h2 class="text-xl font-semibold">Summary layout</h2><p class="mb-4 text-gray-600">Sections of the written summary in print order. Grouped sections print together under the group heading.</p>
          <div v-for="(s, i) in sections" :key="i" class="mb-2 flex items-center gap-2">
            <input v-model="s.label" class="h-8 flex-1 rounded-lg border-0 bg-gray-100 px-2.5 text-base" aria-label="Section name" />
            <label class="flex items-center gap-1.5 text-base"><input v-model="s.grouped" type="checkbox" :true-value="1" :false-value="0" class="rounded" />Grouped</label>
            <Button variant="ghost" :disabled="!i" aria-label="Move up" @click="[sections[i - 1], sections[i]] = [sections[i], sections[i - 1]]"><FeatherIcon name="arrow-up" class="h-4 w-4" /></Button>
            <Button variant="ghost" aria-label="Remove section" @click="sections.splice(i, 1)"><FeatherIcon name="x" class="h-4 w-4" /></Button>
          </div>
          <Button class="mb-5" @click="sections.push({ key: 's' + Date.now().toString(36), label: 'New section', grouped: 1 })"><template #prefix><FeatherIcon name="plus" class="h-4 w-4" /></template>Add section</Button>
          <div class="grid grid-cols-2 gap-4">
            <FormControl v-model="doc.group_heading" label="Group heading" /><FormControl v-model="doc.expiry_warn_days" type="number" label="Warn before policy expiry (days)" />
            <FormControl v-model="doc.policies_label" label="Policies heading" /><FormControl v-model="doc.occupants_label" label="Occupants heading" />
            <FormControl v-model="doc.unit_label" label="Unit column" /><FormControl v-model="doc.tenant_label" label="Occupant column" />
            <FormControl v-model="doc.compliance_statuses" type="textarea" label="Compliance statuses (one per line)" class="col-span-2" />
          </div>
        </template>
        <template v-if="tab === 'build'">
          <h2 class="text-xl font-semibold">Report building</h2><p class="mb-4 text-gray-600">What is added to every report, and when it builds.</p>
          <div class="space-y-3">
            <FormControl v-model="doc.generate_cover" type="checkbox" label="Generate the cover page" />
            <FormControl v-model="doc.generate_toc" type="checkbox" label="Generate the table of contents" />
            <FormControl v-model="doc.number_pages" type="checkbox" label="Number pages after the cover" />
            <FormControl v-model="doc.page_footer" label="Page footer" description="{code}, {name}, {report}, {period}, {n}, {total}" />
            <FormControl v-model="doc.auto_build" type="checkbox" label="Build automatically when every required report is in" />
          </div>
        </template>
      </div>
    </div>
  </div>
  <Dialog v-model="showNew" :options="{ title: 'New client' }">
    <template #body-content><div class="space-y-3"><FormControl v-model="nc.name" label="Company name" /><FormControl v-model="nc.senders" type="textarea" label="Reports come from" placeholder="cdr@yardi.com" /></div></template>
    <template #actions><div class="flex justify-end gap-2"><Button @click="showNew = false">Cancel</Button><button class="btn-lens" @click="createClient">Create client</button></div></template>
  </Dialog>
</template>
<script setup>
import { ref, reactive, watch } from 'vue'
import { Button, Dialog, FeatherIcon, FileUploader, FormControl, call } from 'frappe-ui'
import PageBar from '../components/PageBar.vue'
import SyncSettings from '../components/SyncSettings.vue'
import SyncRuns from '../components/SyncRuns.vue'
import ImportLog from '../components/ImportLog.vue'
import { store, loadBoot, remember, toast, errText } from '../store'
const tabs = [{ v: 'client', icon: 'briefcase', label: 'Client' }, { v: 'brand', icon: 'image', label: 'Branding & cover' }, { v: 'props', icon: 'home', label: 'Properties' }, { v: 'summary', icon: 'edit-3', label: 'Summary layout' }, { v: 'build', icon: 'layers', label: 'Report building' }, { v: 'sync', icon: 'refresh-cw', label: 'Sync settings' }, { v: 'runs', icon: 'activity', label: 'Sync runs' }, { v: 'imports', icon: 'inbox', label: 'Import log' }]
const SYNC = ['sync', 'runs', 'imports'], runFilter = ref('')
const tab = ref('client'), doc = ref(null), sections = ref([]), saving = ref(false), mode = ref('merge'), imported = ref('')
const DEFAULTS = [{ key: 'member', label: 'Member specific items', grouped: 0 }, { key: 'violation', label: 'Violations', grouped: 1 }, { key: 'legal', label: 'Legal', grouped: 1 }, { key: 'project', label: 'Projects', grouped: 1 }]
async function load() {
  if (!store.client) return
  doc.value = await call('frappe.client.get', { doctype: 'Lens Client', name: store.client })
  sections.value = (doc.value.summary_sections || []).length ? doc.value.summary_sections.map(({ key, label, grouped }) => ({ key, label, grouped })) : DEFAULTS.map((s) => ({ ...s }))
}
watch(() => store.client, load, { immediate: true })
async function save() {
  saving.value = true
  try { doc.value.summary_sections = sections.value; doc.value = await call('frappe.client.save', { doc: doc.value }); toast('Settings saved'); loadBoot() } catch (e) { toast(errText(e)) } finally { saving.value = false }
}
async function importSheet(f) {
  try { const r = await call('lens_builder.api.import_properties', { client: store.client, file_name: f.name, mode: mode.value }); imported.value = `Imported ${r.properties} properties with ${r.reports} reports.` } catch (e) { toast(errText(e)) }
}
const showNew = ref(false), nc = reactive({ name: '', senders: 'cdr@yardi.com' })
async function createClient() {
  try {
    const d = await call('frappe.client.insert', { doc: { doctype: 'Lens Client', client_name: nc.name, sender_emails: nc.senders } })
    showNew.value = false; await loadBoot(); store.client = d.name; remember('client', d.name); toast('Client created')
  } catch (e) { toast(errText(e)) }
}
</script>
