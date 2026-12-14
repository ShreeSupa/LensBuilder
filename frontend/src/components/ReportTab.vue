<template>
  <div class="max-w-5xl space-y-4">
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h2 class="text-xl font-semibold">{{ monthLabel(data.period) }} report</h2>
        <div class="mt-1 flex items-center gap-2"><Pill :value="R?.status" /><span v-if="R?.page_count" class="text-sm text-gray-600">{{ R.page_count }} pages</span></div>
      </div>
      <div class="flex flex-wrap gap-2">
        <FileUploader :upload-args="{ private: true }" file-types=".zip,.pdf,.xlsx,.xls,.csv,.docx" @success="onUploaded">
          <template #default="{ openFileSelector, uploading, progress }">
            <Button :loading="uploading" @click="openFileSelector()"><template #prefix><FeatherIcon name="upload" class="h-4 w-4" /></template>{{ uploading ? `Uploading ${progress}%` : 'Add files' }}</Button>
          </template>
        </FileUploader>
        <FileUploader file-types=".pdf,.docx,.doc,.odt" :upload-args="{ private: true }" @success="(f) => replace('Additional Pages', f)">
          <template #default="{ openFileSelector, uploading }"><Button :loading="uploading" @click="openFileSelector()"><template #prefix><FeatherIcon name="file-plus" class="h-4 w-4" /></template>Additional pages</Button></template>
        </FileUploader>
        <button class="btn-lens" :disabled="busy" @click="build"><FeatherIcon name="layers" class="h-4 w-4" />{{ R?.output_file ? 'Rebuild PDF' : 'Build PDF' }}</button>
        <a v-if="R?.output_file" :href="R.output_file" target="_blank" class="btn-lens"><FeatherIcon name="download" class="h-4 w-4" />Download</a>
        <button v-if="R?.output_file && ['Built', 'Sent'].includes(R.status)" class="btn-lens" :disabled="busy" @click="sendOpen = true"><FeatherIcon name="send" class="h-4 w-4" />{{ R.status === 'Sent' ? 'Send again' : 'Send email' }}</button>
        <Button v-if="R?.status === 'Built'" @click="act('mark_sent', 'Marked sent')">Mark sent</Button>
      </div>
    </div>
    <p v-if="R?.sent_on" class="rounded-lg bg-green-50 px-3 py-2 text-sm text-green-800">Emailed to {{ R.sent_to }} on {{ R.sent_on.slice(0, 16) }}.</p>
    <SendEmailDialog v-if="sendOpen" v-model="sendOpen" :run="R.name" @sent="emit('changed')" />
    <p v-if="R?.missing_reports" class="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">Waiting for: {{ R.missing_reports.split('\n').join(', ') }}. You can still build and preview it now; each missing report gets a placeholder page until it arrives.</p>
    <p v-if="!R" class="text-gray-600">Files from {{ data.client.accounting_system }} for this month are filed here automatically. You can also add a zip or individual files.</p>
    <p v-if="(data.unconfirmed || []).length" class="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">Several files arrived for {{ data.unconfirmed.join(', ') }}. They are all included in order. Check the list under each one and press Confirm, or take out the ones that don't belong.</p>
    <table class="tbl w-full">
      <thead><tr><th class="w-8">#</th><th>Section</th><th>Source</th><th class="!text-right">Pages</th><th class="w-24"></th></tr></thead>
      <tbody>
        <tr v-for="(row, i) in rows" :key="row.report_type">
          <td class="text-gray-500">{{ i + 1 }}</td>
          <td class="font-medium">{{ row.report_type }}</td>
          <td>
            <Pill :value="row.state" :class="row.cls" /> <span class="ml-1 text-sm text-gray-600">{{ row.note }}</span>
            <span v-if="row.files.length > 1 && row.needsConfirm" class="ml-2 rounded bg-amber-100 px-1.5 py-0.5 text-xs font-medium text-amber-800">{{ row.files.length }} files – check</span>
            <span v-else-if="row.files.length > 1" class="ml-2 rounded bg-green-100 px-1.5 py-0.5 text-xs font-medium text-green-800">{{ row.files.length }} files – confirmed</span>
            <ol v-if="row.files.length > 1" class="mt-1.5 space-y-0.5 text-sm text-gray-600">
              <li v-for="(f, k) in row.files" :key="f.name" class="flex items-center gap-2">
                <span class="w-4 text-right text-gray-400">{{ k + 1 }}.</span>
                <a v-if="f.pdf_file" :href="f.pdf_file" target="_blank" class="hover:underline">{{ f.file_name }}</a><span v-else>{{ f.file_name }}</span>
                <span class="text-gray-400">{{ f.pages ? f.pages + ' pp' : '' }}</span>
                <button class="text-gray-400 hover:text-red-600" :title="`Take ${f.file_name} out of ${row.report_type}`" @click="removeOne(f)"><FeatherIcon name="x" class="h-3.5 w-3.5" /></button>
              </li>
            </ol>
          </td>
          <td class="text-right tabular-nums">{{ row.pages || '' }}</td>
          <td class="text-right">
            <div class="flex items-center justify-end gap-1">
              <template v-if="!row.skipped">
                <FileUploader :file-types="ACCEPT" :upload-args="{ private: true }" @success="(f) => replace(row.report_type, f)">
                  <template #default="{ openFileSelector, uploading }"><Button size="sm" variant="ghost" :loading="uploading" :title="`Load your own file for ${row.report_type} (PDF, Word, Excel or CSV)`" @click="openFileSelector()"><template #prefix><FeatherIcon :name="row.hasFile ? 'refresh-cw' : 'plus'" class="h-3.5 w-3.5" /></template>{{ row.hasFile ? 'Replace' : row.generated ? 'Use own file' : 'Add file' }}</Button></template>
                </FileUploader>
                <FileUploader v-if="row.hasFile" :file-types="ACCEPT" :upload-args="{ private: true }" @success="(f) => replace(row.report_type, f, 'add')">
                  <template #default="{ openFileSelector, uploading }"><Button size="sm" variant="ghost" :loading="uploading" :title="`Add another file to ${row.report_type}, keeping the ones already there`" @click="openFileSelector()"><template #prefix><FeatherIcon name="plus" class="h-3.5 w-3.5" /></template>Add another</Button></template>
                </FileUploader>
                <Button v-if="row.needsConfirm" size="sm" variant="ghost" class="!text-amber-700" :title="`All ${row.files.length} files belong in ${row.report_type}`" @click="confirm(row)"><template #prefix><FeatherIcon name="check" class="h-3.5 w-3.5" /></template>Confirm</Button>
                <Button v-if="row.removable" size="sm" variant="ghost" :title="`Remove ${row.files.length > 1 ? 'all files' : 'this file'} from ${row.report_type}`" @click="section(row.report_type, 'remove', `${row.report_type}: file removed`)"><FeatherIcon name="x" class="h-3.5 w-3.5" /></Button>
              </template>
              <Button size="sm" variant="ghost" @click="section(row.report_type, row.skipped ? 'include' : 'skip', row.skipped ? `${row.report_type} included` : `${row.report_type} skipped this month`)">{{ row.skipped ? 'Include' : 'Skip' }}</Button>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
    <div v-if="unmatched.length" class="rounded-xl bg-orange-50 p-4">
      <h3 class="mb-2 text-base font-semibold text-orange-800">Files not matched to the package</h3>
      <div v-for="f in unmatched" :key="f.name" class="flex items-center justify-between gap-3 border-t border-orange-100 py-2 first:border-0">
        <a v-if="f.pdf_file" :href="f.pdf_file" target="_blank" class="text-sm hover:underline">{{ f.file_name }}</a><span v-else class="text-sm">{{ f.file_name }}</span>
        <select class="w-64 rounded-md border-0 bg-white text-sm shadow-sm ring-1 ring-orange-200" @change="(e) => place(f, e.target.value)">
          <option value="">Place in…</option>
          <option v-for="t in sectionNames" :key="t" :value="t">{{ t }}</option>
        </select>
      </div>
    </div>
    <div>
      <h3 class="mb-2 text-base font-semibold">Files received for {{ monthLabel(data.period) }}</h3>
      <table class="tbl w-full">
        <thead><tr><th>File</th><th>Report</th><th>Status</th><th>From</th><th>Received</th></tr></thead>
        <tbody>
          <tr v-for="f in data.files" :key="f.name">
            <td><a v-if="f.pdf_file" :href="f.pdf_file" target="_blank" class="hover:underline">{{ f.file_name }}</a><span v-else>{{ f.file_name }}</span> <span class="text-xs uppercase text-gray-500">{{ f.file_type }}</span></td>
            <td>{{ f.report_type }}</td><td><Pill :value="f.status" /></td><td class="text-sm text-gray-600">{{ f.sender }}</td><td class="text-sm text-gray-600">{{ (f.received_on || '').slice(0, 16) }}</td>
          </tr>
          <tr v-if="!data.files.length"><td colspan="5" class="py-6 text-center text-gray-500">Nothing received for this month yet.</td></tr>
        </tbody>
      </table>
    </div>
    <PdfViewer v-if="R?.output_file" :src="R.output_file + '?v=' + (R.built_on || '')" :title="`Preview · ${R.page_count} pages`" />
    <pre v-if="R?.build_log" class="whitespace-pre-wrap rounded-lg bg-gray-50 p-3 text-sm text-gray-600">{{ R.build_log }}</pre>
  </div>
</template>
<script setup>
import { computed, ref } from 'vue'
import { Button, FeatherIcon, FileUploader, call } from 'frappe-ui'
import Pill from './Pill.vue'
import PdfViewer from './PdfViewer.vue'
import SendEmailDialog from './SendEmailDialog.vue'
import { monthLabel, toast, errText } from '../store'
const props = defineProps({ data: Object })
const emit = defineEmits(['changed'])
const busy = ref(false), sendOpen = ref(false)
const R = computed(() => props.data.run)
const ACCEPT = '.pdf,.docx,.doc,.odt,.xlsx,.xls,.csv'
const skippedSet = computed(() => new Set((R.value?.skipped_sections || '').split('\n').map((x) => x.trim()).filter(Boolean)))
const sectionNames = computed(() => ['Cover Page', 'Table of Contents', ...props.data.property.package.map((p) => p.report_type), 'Additional Pages'])
const unmatched = computed(() => (props.data.files || []).filter((f) => f.status === 'Unmatched'))
const fileName = (id) => (props.data.files || []).find((f) => f.name === id)?.file_name
const rows = computed(() => {
  const byType = {}
  for (const i of props.data.run_items || []) (byType[i.report_type] ||= []).push(i)
  const items = Object.fromEntries(Object.entries(byType).map(([t, list]) => [t, { ...list[0], pages: list.reduce((n, x) => n + (x.pages || 0), 0) || list[0].pages }]))
  const pkg = sectionNames.value.filter((t) => t !== 'Additional Pages' || items[t] || skippedSet.value.has(t))
  return pkg.map((t) => {
    if (skippedSet.value.has(t)) return { report_type: t, state: 'Skipped', note: 'Left out of this month', skipped: true, files: [] }
    const it = items[t], r = rowFor(t, it)
    const hasFile = !!it?.inbound_file
    const files = (byType[t] || []).filter((x) => x.inbound_file).map((x) => ({ name: x.inbound_file, pages: x.pages, ...((props.data.files || []).find((f) => f.name === x.inbound_file) || { file_name: x.inbound_file }) }))
    const needsConfirm = (props.data.unconfirmed || []).includes(t)
    return { ...r, files, needsConfirm, hasFile, generated: !hasFile && ['Cover Page', 'Table of Contents'].includes(t), removable: hasFile, note: files.length > 1 ? r.note : hasFile && fileName(it.inbound_file) ? `${r.note} · ${fileName(it.inbound_file)}` : r.note }
  })
})
async function section(reportType, action, msg) {
  try { await call('lens_builder.api.section_action', { property: props.data.property.name, period: props.data.period, report_type: reportType, action }); toast(msg + '. Rebuild to update the PDF.'); emit('changed') } catch (e) { toast(errText(e)) }
}
async function place(f, reportType) {
  if (!reportType) return
  try { await call('lens_builder.api.assign_file', { name: f.name, property: props.data.property.name, report_type: reportType, period: props.data.period }); toast(`${f.file_name} placed in ${reportType}. Rebuild to update the PDF.`); emit('changed') } catch (e) { toast(errText(e)) }
}
function rowFor(t, it) {
  {
    if ((t === 'Cover Page' || t === 'Table of Contents') && !it?.inbound_file) return { report_type: t, state: 'Built', note: 'Generated by Lens Builder', pages: it?.pages }
    if (!it) return { report_type: t, state: 'Missing', note: '' }
    if (/^(Written|Edited)/.test(it.source_kind || '')) return { report_type: t, state: it.source_kind.includes('Approved') ? 'Approved' : 'Draft', note: it.source_kind.startsWith('Edited in app') ? 'Document edited in Lens Builder' : it.source_kind.startsWith('Edited') ? 'Your edited Word/PDF file' : 'Written in Lens Builder' }
    return { report_type: t, state: 'Matched', note: it.source_kind === 'PDF' ? 'PDF' : `${it.source_kind} converted to PDF`, pages: it.pages }
  }
}
async function replace(reportType, file, mode = 'replace') {
  try {
    await call('lens_builder.api.replace_section', { property: props.data.property.name, period: props.data.period, report_type: reportType, file_name: file.name, mode })
    toast(`${reportType}: ${mode === 'add' ? 'file added' : 'replaced'}. Rebuild to update the PDF.`); emit('changed')
  } catch (e) { toast(errText(e)) }
}
async function removeOne(f) {
  try { await call('lens_builder.api.remove_file', { name: f.name }); toast(`${f.file_name} taken out. Rebuild to update the PDF.`); emit('changed') } catch (e) { toast(errText(e)) }
}
async function confirm(row) {
  try { await call('lens_builder.api.confirm_section', { property: props.data.property.name, period: props.data.period, report_type: row.report_type }); toast(`${row.report_type}: ${row.files.length} files confirmed`); emit('changed') } catch (e) { toast(errText(e)) }
}
async function act(action, msg) {
  busy.value = true
  try { await call('lens_builder.api.run_action', { name: R.value.name, action }); toast(msg); emit('changed') } catch (e) { toast(errText(e)) } finally { busy.value = false }
}
async function build() {
  busy.value = true
  try {
    const name = R.value?.name || (await call('lens_builder.api.ensure_run', { property: props.data.property.name, period: props.data.period }))
    const r = await call('lens_builder.api.run_action', { name, action: 'build' })
    toast(`Built ${r.page_count} pages`); emit('changed')
  } catch (e) { toast(errText(e)) } finally { busy.value = false }
}
async function onUploaded(file) {
  try { const r = await call('lens_builder.api.upload_reports', { file_name: file.name }); toast(`${r.created} files added`); emit('changed') } catch (e) { toast(errText(e)) }
}
</script>
