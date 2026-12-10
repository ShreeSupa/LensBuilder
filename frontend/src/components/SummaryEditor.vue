<template>
  <div class="max-w-4xl">
    <div v-if="!S" class="rounded-xl border border-dashed border-gray-300 bg-gray-50 p-6">
      <h2 class="text-xl font-semibold">Start the {{ monthLabel(data.period) }} {{ C.summary_title?.toLowerCase() || 'summary' }}</h2>
      <p class="mt-1 text-gray-600">{{ data.previous_period ? `Carries over from ${monthLabel(data.previous_period)}: ` : '' }}{{ openCount }} open item{{ openCount === 1 ? '' : 's' }}, {{ data.property.policies.length }} insurance policies and {{ data.property.occupants.length }} occupant rows. You only add what happened this month.</p>
      <button class="btn-lens mt-4" :disabled="busy" @click="start"><FeatherIcon name="plus" class="h-4 w-4" />Start summary</button>
    </div>
    <template v-else>
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div><h2 class="text-xl font-semibold">{{ C.summary_title }} · {{ monthLabel(data.period) }}</h2><div class="mt-1"><Pill :value="S.status" /></div></div>
        <div class="flex gap-2">
          <template v-if="S.status === 'Draft'"><button class="btn-lens" @click="setStatus('In review')">Submit for review</button></template>
          <template v-else-if="S.status === 'In review'"><Button @click="setStatus('Draft')">Send back</Button><button class="btn-lens" @click="setStatus('Approved')">Approve</button></template>
          <Button v-else @click="setStatus('Draft')">Reopen</Button>
          <Button :loading="previewing" @click="preview"><template #prefix><FeatherIcon name="eye" class="h-4 w-4" /></template>Preview PDF</Button>
          <Dropdown :options="wordMenu"><Button><template #prefix><FeatherIcon name="file-text" class="h-4 w-4" /></template>Word<template #suffix><FeatherIcon name="chevron-down" class="h-4 w-4" /></template></Button></Dropdown>
          <FileUploader ref="up" class="hidden" file-types=".docx,.doc,.odt,.pdf" :upload-args="{ private: true }" @success="useEdited"><template #default="{ openFileSelector }"><button ref="upBtn" class="hidden" @click="openFileSelector()" /></template></FileUploader>
        </div>
      </div>
      <div v-if="S.edited_file" class="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg bg-indigo-50 px-3 py-2 text-sm text-indigo-800">
        <span>The report uses your edited file <b>{{ S.edited_source }}</b>, uploaded {{ (S.edited_on || '').slice(0, 16) }}. Changes made here are not in it.</span>
        <span class="flex gap-2"><Button size="sm" @click="pdfUrl = S.edited_file + '?v=' + Date.now()">Preview edited file</Button><Button size="sm" @click="clearEdited">Use the summary written here</Button></span>
      </div>
      <p v-if="ro" class="mt-3 rounded-lg bg-blue-50 px-3 py-2 text-sm text-blue-700">{{ S.status === 'In review' ? 'Locked while in review. Send back to edit.' : 'Approved — this is what goes into the report. Reopen to edit.' }}</p>

      <div class="mt-4 inline-flex rounded-lg bg-gray-100 p-0.5 text-sm" role="tablist">
        <button v-for="m in modes" :key="m.key" role="tab" :aria-selected="mode === m.key" class="flex items-center gap-1.5 rounded-md px-3 py-1.5" :class="mode === m.key ? 'bg-white font-medium shadow-sm' : 'text-gray-600 hover:text-gray-900'" @click="mode = m.key"><FeatherIcon :name="m.icon" class="h-3.5 w-3.5" />{{ m.label }}</button>
      </div>
      <SummaryDocument v-if="mode === 'doc'" ref="docRef" :key="S.name" class="mt-3" :summary="S" :readonly="ro" @changed="emit('changed')" />
      <template v-else>
      <p v-if="S.document_on" class="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">The report uses the edited document, so changes here are not in it. Open the Document tab and choose “Start again from the form” to use them.</p>
      <section class="mt-4 border-t border-gray-200 py-4">
        <h3 class="mb-2 text-base font-semibold">Property description</h3>
        <div class="grid max-w-2xl grid-cols-[7rem_1fr] items-center gap-2">
          <label class="text-sm text-gray-600">Report title</label><input v-model="desc.report_title" class="field bg-gray-50" :disabled="ro" @change="saveDesc" />
          <label class="text-sm text-gray-600">Address</label><input v-model="desc.address" class="field bg-gray-50" :disabled="ro" @change="saveDesc" />
          <label class="text-sm text-gray-600">Occupancy</label><input v-model="desc.occupancy" class="field bg-gray-50" placeholder="e.g. 100.00%" :disabled="ro" @change="saveDesc" />
        </div>
      </section>

      <template v-for="(sec, si) in orderedSections" :key="sec.key">
        <p v-if="sec.grouped && (si === 0 || !orderedSections[si - 1].grouped)" class="mt-2 text-sm font-medium text-gray-500">{{ C.group_heading }}</p>
        <section class="border-t border-gray-200 py-4">
          <div class="flex items-center justify-between"><h3 class="text-base font-semibold">{{ sec.label }}</h3>
            <Button v-if="!ro" size="sm" @click="newItem(sec.key)"><template #prefix><FeatherIcon name="plus" class="h-3.5 w-3.5" /></template>New item</Button></div>
          <p v-if="!inReport(sec.key).length" class="mt-1 text-sm text-gray-500">None this month — prints as “NA”.</p>
          <div v-for="it in inReport(sec.key)" :key="it.name" class="mt-3 rounded-xl border border-gray-200 p-3">
            <div class="flex items-center gap-2">
              <input v-model="it.title" class="field flex-1 font-semibold" :disabled="ro" aria-label="Item title" @change="save(it, ['title'])" />
              <Pill v-if="it.state === 'Closed'" value="Approved" class="!bg-green-100" />
              <template v-if="!ro">
                <Button v-if="it.state === 'Open'" size="sm" @click="setState(it, 'Closed')">Close item</Button>
                <Button v-else size="sm" @click="setState(it, 'Open')">Reopen</Button>
                <Button size="sm" variant="ghost" :aria-label="'Delete ' + it.title" @click="remove(it)"><FeatherIcon name="trash-2" class="h-4 w-4" /></Button>
              </template>
            </div>
            <textarea v-if="it.description || !ro" v-model="it.description" rows="1" class="field mt-1 resize-none text-gray-600" placeholder="Optional description" :disabled="ro" v-autosize @change="save(it, ['description'])" />
            <ul class="ml-1 mt-1 border-l border-gray-200 pl-4">
              <li v-for="(u, j) in it.updates" :key="j" class="relative grid grid-cols-[8.5rem_1fr_2rem] items-start gap-1.5 py-0.5">
                <span class="absolute -left-[19px] top-3 h-1.5 w-1.5 rounded-sm bg-gray-400" />
                <input v-model="u.update_date" class="field tabular-nums text-gray-600" placeholder="date" :disabled="ro" @change="save(it, ['updates'])" />
                <textarea v-model="u.text" rows="1" class="field resize-none" :disabled="ro" v-autosize @change="save(it, ['updates'])" />
                <button v-if="!ro" class="mt-1 grid h-7 w-7 place-items-center rounded text-gray-500 hover:bg-gray-100" aria-label="Delete update" @click="it.updates.splice(j, 1); save(it, ['updates'])"><FeatherIcon name="x" class="h-4 w-4" /></button>
              </li>
            </ul>
            <div v-if="!ro" class="ml-5 mt-2 grid grid-cols-[8.5rem_1fr_auto] items-start gap-1.5">
              <input v-model="drafts[it.name].d" class="h-8 rounded-lg border-0 bg-gray-100 px-2 text-base" aria-label="New update date" />
              <textarea v-model="drafts[it.name].t" rows="1" class="rounded-lg border-0 bg-gray-100 px-2 py-1.5 text-base focus:ring-0" placeholder="What happened? e.g. Management sent the revised estimate…" v-autosize />
              <Button @click="addUpdate(it)">Add update</Button>
            </div>
          </div>
          <details v-if="closedEarlier(sec.key).length" class="mt-2 text-sm text-gray-500"><summary class="cursor-pointer">{{ closedEarlier(sec.key).length }} closed earlier</summary>
            <div v-for="it in closedEarlier(sec.key)" :key="it.name" class="flex items-center gap-2 py-1">{{ it.title }} · closed {{ monthLabel(it.closed_period) }}<Button v-if="!ro" size="sm" @click="setState(it, 'Open')">Reopen</Button></div>
          </details>
        </section>
      </template>
      <section class="border-t border-gray-200 py-4 text-sm text-gray-600">{{ C.policies_label }} ({{ data.property.policies.length }}) and {{ C.occupants_label }} ({{ data.property.occupants.length }}) print from the <b>Insurance &amp; schedule</b> tab.</section>
      </template>
      <PdfViewer v-if="pdfUrl" :src="pdfUrl" title="Summary preview" class="mt-2" />
    </template>
  </div>
</template>
<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { Button, Dropdown, FeatherIcon, FileUploader, call } from 'frappe-ui'
import Pill from './Pill.vue'
import PdfViewer from './PdfViewer.vue'
import SummaryDocument from './SummaryDocument.vue'
import { monthLabel, toast, errText } from '../store'
const props = defineProps({ data: Object })
const emit = defineEmits(['changed'])
const vAutosize = { mounted: (el) => fitEl(el), updated: (el) => fitEl(el) }
function fitEl(el) { el.style.height = 'auto'; el.style.height = el.scrollHeight + 2 + 'px'; el.oninput = () => fitEl(el) }
const C = computed(() => props.data.client)
const S = computed(() => props.data.summary)
const ro = computed(() => S.value && S.value.status !== 'Draft')
const modes = [{ key: 'form', label: 'Form', icon: 'list' }, { key: 'doc', label: 'Document', icon: 'file-text' }]
const mode = ref(props.data.summary?.document_on ? 'doc' : 'form'), docRef = ref(null)
const items = ref([]), drafts = reactive({}), desc = reactive({}), busy = ref(false), previewing = ref(false), pdfUrl = ref('')
const today = () => { const d = new Date(); return `${d.getMonth() + 1}.${d.getDate()}.${String(d.getFullYear()).slice(2)}` }
watch(() => props.data, (d) => {
  items.value = JSON.parse(JSON.stringify(d.items))
  for (const it of items.value) drafts[it.name] ||= { d: today(), t: '' }
  Object.assign(desc, { report_title: d.summary?.report_title || '', address: d.summary?.address || '', occupancy: d.summary?.occupancy || '' })
}, { immediate: true })
const orderedSections = computed(() => [...C.value.sections.filter((s) => !s.grouped), ...C.value.sections.filter((s) => s.grouped)])
const openCount = computed(() => items.value.filter((i) => i.state === 'Open').length)
const inReport = (k) => items.value.filter((i) => i.section === k && (i.state === 'Open' || i.closed_period === props.data.period))
const closedEarlier = (k) => items.value.filter((i) => i.section === k && i.state === 'Closed' && i.closed_period !== props.data.period)
async function run(fn, msg) { busy.value = true; try { await fn(); if (msg) toast(msg) } catch (e) { toast(errText(e)) } finally { busy.value = false } }
const start = () => run(async () => { await call('lens_builder.api.start_summary', { property: props.data.property.name, period: props.data.period }); emit('changed') }, 'Summary started')
const setStatus = (status) => run(async () => { await call('lens_builder.api.set_summary', { name: S.value.name, values: { status } }); emit('changed') }, 'Summary ' + status.toLowerCase())
const saveDesc = () => run(() => call('lens_builder.api.set_summary', { name: S.value.name, values: { ...desc } }), 'Saved')
function save(it, keys) {
  const values = {}; for (const k of keys) values[k] = it[k]
  return run(() => call('lens_builder.api.save_item', { name: it.name, values, period: props.data.period }), 'Saved')
}
const setState = (it, state) => run(async () => { await call('lens_builder.api.save_item', { name: it.name, values: { state }, period: props.data.period }); emit('changed') })
const newItem = (section) => run(async () => { await call('lens_builder.api.save_item', { values: { property: props.data.property.name, section, title: 'New item' }, period: props.data.period }); emit('changed') })
async function remove(it) { if (!confirm(`Delete “${it.title}” and its updates?`)) return; await run(async () => { await call('lens_builder.api.delete_item', { name: it.name, period: props.data.period }); emit('changed') }, 'Deleted') }
async function addUpdate(it) {
  const dr = drafts[it.name]; if (!dr.t.trim()) return
  it.updates.push({ update_date: dr.d.trim(), text: dr.t.trim() }); dr.t = ''
  await save(it, ['updates'])
}
const upBtn = ref(null)
const wordMenu = [
  { label: 'Download as Word', icon: 'download', onClick: downloadWord },
  { label: 'Upload edited Word or PDF', icon: 'upload', onClick: () => upBtn.value?.click() },
]
async function downloadWord() {
  try { const url = await call('lens_builder.api.summary_word', { name: S.value.name }); const a = document.createElement('a'); a.href = url; a.download = ''; document.body.appendChild(a); a.click(); a.remove(); toast('Word file downloaded') } catch (e) { toast(errText(e)) }
}
const useEdited = (file) => run(async () => { await call('lens_builder.api.upload_edited_summary', { name: S.value.name, file_name: file.name }); emit('changed') }, 'Edited summary will be used in the report')
const clearEdited = () => run(async () => { await call('lens_builder.api.clear_edited_summary', { name: S.value.name }); emit('changed') }, 'Back to the summary written here')
async function preview() { previewing.value = true; try { await docRef.value?.flush(); pdfUrl.value = (await call('lens_builder.api.summary_preview', { name: S.value.name })) + '?t=' + Date.now() } catch (e) { toast(errText(e)) } finally { previewing.value = false } }
</script>
