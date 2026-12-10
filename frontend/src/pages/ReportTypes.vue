<template>
  <PageBar><span class="text-gray-600">Report types</span><span class="text-gray-400">/</span><span class="flex items-center gap-1.5"><FeatherIcon name="grid" class="h-4 w-4" />Cards</span>
    <template #actions><button v-if="store.boot?.is_manager" class="btn-lens" @click="edit(null)"><FeatherIcon name="plus" class="h-4 w-4" />Create</button></template>
  </PageBar>
  <div class="flex flex-wrap items-center justify-between gap-2 px-5 py-3">
    <div class="flex gap-2"><TextInput v-model="q" placeholder="Report" class="w-44" /><TextInput v-model="src" placeholder="Source" class="w-44" />
      <label class="flex items-center gap-1.5 text-base text-gray-700"><input v-model="flagged" type="checkbox" class="rounded" />With notes only</label></div>
    <span class="text-sm text-gray-600">{{ shown.length }} of {{ (types.data || []).length }}</span>
  </div>
  <div class="grid flex-1 grid-cols-1 content-start gap-3 overflow-auto px-5 pb-5 md:grid-cols-2 xl:grid-cols-3">
    <div v-for="t in shown" :key="t.name" class="card flex min-h-[150px] cursor-pointer flex-col p-4 hover:shadow-md" @click="edit(t)">
      <div class="text-base font-medium">{{ t.name }}</div>
      <div class="text-sm text-gray-600">{{ [t.source, t.setting].filter(Boolean).join(' · ') || 'No source set' }}</div>
      <div v-if="t.notes" class="mt-2"><span class="pill bg-amber-100 text-amber-700">{{ t.notes }}</span></div>
      <div v-if="t.match_keywords" class="mt-1 text-sm text-gray-500">Matches files containing: {{ t.match_keywords }}</div>
      <div class="mt-auto flex items-center justify-between pt-3 text-sm text-gray-600"><span>{{ t.naming }}</span><span>Used by {{ used[t.name] || 0 }}</span></div>
    </div>
  </div>
  <Dialog v-model="show" :options="{ title: form.isNew ? 'New report type' : 'Edit report type' }">
    <template #body-content>
      <div class="space-y-3">
        <FormControl v-model="form.report_name" label="Report name" :disabled="!form.isNew" />
        <FormControl v-model="form.source" label="Accounting system source" placeholder="Menu path or report file" />
        <FormControl v-model="form.setting" label="Setting" placeholder="e.g. tree ysi_bf, summarize by tenant" />
        <FormControl v-model="form.naming" label="File naming" placeholder="e.g. propCode_Bank_Statement.pdf" />
        <FormControl v-model="form.match_keywords" label="Match file names containing" description="Comma separated words, e.g. deposit, dep reg. Blank = automatic." />
        <FormControl v-model="form.notes" type="textarea" label="Notes" />
      </div>
    </template>
    <template #actions><div class="flex justify-end gap-2"><Button @click="show = false">Cancel</Button><button class="btn-lens" @click="saveType">Save</button></div></template>
  </Dialog>
</template>
<script setup>
import { computed, reactive, ref } from 'vue'
import { Button, Dialog, FeatherIcon, FormControl, TextInput, call, createResource } from 'frappe-ui'
import PageBar from '../components/PageBar.vue'
import { store, toast, errText } from '../store'
const q = ref(''), src = ref(''), flagged = ref(false)
const types = createResource({ url: 'frappe.client.get_list', params: { doctype: 'Lens Report Type', fields: ['name', 'source', 'setting', 'naming', 'match_keywords', 'notes'], limit_page_length: 0, order_by: 'name asc' }, auto: true })
const props_ = createResource({ url: 'lens_builder.api.properties', makeParams: () => ({ client: store.client }), auto: true })
const used = computed(() => { const c = {}; for (const p of props_.data || []) for (const r of p.package) c[r] = (c[r] || 0) + 1; return c })
const shown = computed(() => (types.data || []).filter((t) => t.name.toLowerCase().includes(q.value.toLowerCase()) && (t.source || '').toLowerCase().includes(src.value.toLowerCase()) && (!flagged.value || t.notes)))
const show = ref(false), form = reactive({})
function edit(t) { Object.assign(form, { isNew: !t, report_name: t?.name || '', source: t?.source || '', setting: t?.setting || '', naming: t?.naming || '', match_keywords: t?.match_keywords || '', notes: t?.notes || '' }); show.value = true }
async function saveType() {
  const { isNew, ...vals } = form
  try {
    if (isNew) await call('frappe.client.insert', { doc: { doctype: 'Lens Report Type', ...vals } })
    else await call('frappe.client.set_value', { doctype: 'Lens Report Type', name: vals.report_name, fieldname: vals })
    show.value = false; toast('Saved'); types.reload()
  } catch (e) { toast(errText(e)) }
}
</script>
