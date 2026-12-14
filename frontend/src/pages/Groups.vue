<template>
  <PageBar>Landlord groups<template #actions><PeriodSelect /><Button @click="list.reload()"><FeatherIcon name="refresh-cw" class="h-4 w-4" /></Button><button class="btn-lens" @click="openEdit(null)"><FeatherIcon name="plus" class="h-4 w-4" />New group</button></template></PageBar>
  <div class="flex-1 space-y-4 overflow-auto p-5">
    <p class="text-gray-600">When one landlord owns several properties, their reports go out as one combined report: one cover listing every property, a contents page grouped by property, then each property's reports.</p>
    <div v-for="g in list.data || []" :key="g.name" class="rounded-xl border border-gray-200 bg-white">
      <div class="flex flex-wrap items-center justify-between gap-3 border-b border-gray-100 px-4 py-3">
        <div>
          <div class="flex items-center gap-2 text-base font-semibold">{{ g.group_name }} <Pill :value="g.report.status || 'Not built'" /><span v-if="g.report.page_count" class="text-sm font-normal text-gray-500">{{ g.report.page_count }} pages</span></div>
          <div class="text-sm text-gray-600">Submitted to {{ (g.submitted_to || '').split('\n').join(', ') }} · {{ g.properties.length }} properties<span v-if="g.send_to"> · to {{ g.send_to }}</span></div>
        </div>
        <div class="flex flex-wrap items-center gap-1.5">
          <Button size="sm" @click="openEdit(g)"><template #prefix><FeatherIcon name="edit-2" class="h-3.5 w-3.5" /></template>Edit</Button>
          <button class="btn-lens !h-7 !px-2.5 text-sm" :disabled="busy === g.name" @click="build(g)"><FeatherIcon name="layers" class="h-3.5 w-3.5" />{{ busy === g.name ? 'Building…' : g.report.output_file ? 'Rebuild PDF' : 'Build PDF' }}</button>
          <template v-if="g.report.output_file">
            <Button size="sm" @click="prev = g">Preview</Button>
            <a :href="g.report.output_file" target="_blank" class="btn-lens !h-7 !px-2.5 text-sm"><FeatherIcon name="download" class="h-3.5 w-3.5" />Download</a>
            <button class="btn-lens !h-7 !px-2.5 text-sm" @click="sending = g"><FeatherIcon name="send" class="h-3.5 w-3.5" />{{ g.report.status === 'Sent' ? 'Send again' : 'Send email' }}</button>
          </template>
        </div>
      </div>
      <table class="tbl w-full">
        <thead><tr><th>Code</th><th>Property</th><th>Name on cover</th><th>{{ monthLabel(store.period) }}</th><th>Waiting for</th></tr></thead>
        <tbody>
          <tr v-for="p in g.properties" :key="p.name">
            <td class="text-gray-600">{{ p.property_code }}</td>
            <td><router-link :to="'/properties/' + encodeURIComponent(p.name)" class="font-medium hover:underline">{{ p.property_name }}</router-link></td>
            <td class="text-sm text-gray-600">{{ p.for_label || '—' }}</td>
            <td><Pill :value="p.run_status" /></td>
            <td class="text-sm text-gray-600">{{ p.missing.join(', ') || '—' }}<span v-if="p.to_confirm.length" class="ml-2 rounded bg-amber-100 px-1.5 py-0.5 text-xs text-amber-800">Check: {{ p.to_confirm.join(', ') }}</span></td>
          </tr>
        </tbody>
      </table>
      <p v-if="g.report.sent_on" class="px-4 py-2 text-sm text-green-700">Emailed to {{ g.report.sent_to }} on {{ g.report.sent_on.slice(0, 16) }}.</p>
    </div>
    <div v-if="list.data && !list.data.length" class="py-10 text-center text-gray-500">No groups yet. Use New group to combine a landlord's properties into one report.</div>
  </div>

  <Dialog :model-value="!!prev" :options="{ size: '5xl' }" @update:model-value="(v) => !v && (prev = null)">
    <template #body><div class="p-3"><PdfViewer v-if="prev" :src="prev.report.output_file + '?v=' + (prev.report.built_on || '')" :title="`${prev.group_name} · ${monthLabel(store.period)}`" height="80vh" /></div></template>
  </Dialog>
  <SendEmailDialog v-if="sending" :model-value="true" :group="sending.name" :period="store.period" @update:model-value="(v) => !v && (sending = null)" @sent="list.reload()" />

  <Dialog v-model="editOpen" :options="{ title: form.name ? 'Edit group' : 'New group', size: '2xl' }">
    <template #body-content>
      <div class="space-y-3">
        <FormControl v-model="form.group_name" label="Group name" placeholder="e.g. Belmont Associates" />
        <FormControl v-model="form.submitted_to" type="textarea" :rows="2" label="Submitted to (cover)" placeholder="Landlord name" />
        <div class="grid grid-cols-2 gap-3"><FormControl v-model="form.send_to" label="Send to" /><FormControl v-model="form.cc" label="Cc" /></div>
        <div>
          <div class="mb-1 text-sm text-gray-600">Properties, in report order</div>
          <div v-for="(r, i) in form.properties" :key="i" class="mb-1.5 flex items-center gap-2">
            <select v-model="r.property" class="w-64 rounded-md border-gray-300 text-sm"><option value="">Choose…</option><option v-for="p in allProps" :key="p.name" :value="p.name">{{ p.property_code }} · {{ p.property_name }}</option></select>
            <input v-model="r.for_label" class="flex-1 rounded-md border-gray-300 text-sm" placeholder="Name on cover (optional)" />
            <Button size="sm" variant="ghost" :disabled="i === 0" @click="move(i, -1)"><FeatherIcon name="arrow-up" class="h-3.5 w-3.5" /></Button>
            <Button size="sm" variant="ghost" @click="form.properties.splice(i, 1)"><FeatherIcon name="x" class="h-3.5 w-3.5" /></Button>
          </div>
          <Button size="sm" @click="form.properties.push({ property: '', for_label: '' })"><template #prefix><FeatherIcon name="plus" class="h-3.5 w-3.5" /></template>Add property</Button>
        </div>
      </div>
    </template>
    <template #actions><div class="flex justify-end gap-2"><Button @click="editOpen = false">Cancel</Button><button class="btn-lens" @click="saveGroup">Save</button></div></template>
  </Dialog>
</template>
<script setup>
import { ref, watch } from 'vue'
import { Button, Dialog, FeatherIcon, FormControl, call, createResource } from 'frappe-ui'
import PageBar from '../components/PageBar.vue'
import PeriodSelect from '../components/PeriodSelect.vue'
import Pill from '../components/Pill.vue'
import PdfViewer from '../components/PdfViewer.vue'
import SendEmailDialog from '../components/SendEmailDialog.vue'
import { store, monthLabel, toast, errText } from '../store'

const list = createResource({ url: 'lens_builder.api.groups', makeParams: () => ({ client: store.client, period: store.period }), auto: true })
watch(() => [store.period, store.client], () => list.reload())
const busy = ref(''), prev = ref(null), sending = ref(null), editOpen = ref(false), allProps = ref([])
const form = ref({ properties: [] })

async function build(g) {
  busy.value = g.name
  try { await call('lens_builder.api.build_group', { group: g.name, period: store.period }); toast(`${g.group_name}: combined report built`); await list.reload() } catch (e) { toast(errText(e)) } finally { busy.value = '' }
}
async function openEdit(g) {
  if (!allProps.value.length) allProps.value = await call('lens_builder.api.properties', { client: store.client })
  form.value = g
    ? { name: g.name, group_name: g.group_name, submitted_to: g.submitted_to, send_to: g.send_to, cc: g.cc, properties: g.properties.map((p) => ({ property: p.name, for_label: p.for_label || '' })) }
    : { group_name: '', submitted_to: '', send_to: '', cc: '', properties: [{ property: '', for_label: '' }, { property: '', for_label: '' }] }
  editOpen.value = true
}
function move(i, d) { const a = form.value.properties; [a[i + d], a[i]] = [a[i], a[i + d]] }
async function saveGroup() {
  const { name, ...values } = form.value
  try { await call('lens_builder.api.save_group', { name, values: { ...values, client: store.client } }); editOpen.value = false; toast('Group saved'); list.reload() } catch (e) { toast(errText(e)) }
}
</script>
