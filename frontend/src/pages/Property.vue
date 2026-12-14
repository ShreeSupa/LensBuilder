<template>
  <PageBar>
    <router-link to="/properties" class="text-gray-600 hover:text-gray-900">Properties</router-link><span class="text-gray-400">/</span>
    <span class="truncate">{{ P?.property_name || name }}</span>
    <template #actions>
      <PeriodSelect />
      <button v-if="P" class="btn-lens" @click="tab = 'report'"><FeatherIcon name="file-text" class="h-4 w-4" />{{ monthLabel(store.period).split(' ')[0] }} report</button>
    </template>
  </PageBar>
  <div v-if="det.error" class="p-5 text-red-600">{{ errText(det.error) }}</div>
  <div v-else-if="!det.data" class="p-10 text-center text-gray-500">Loading…</div>
  <div v-else class="flex min-h-0 flex-1">
    <div class="flex min-w-0 flex-1 flex-col overflow-hidden">
      <ol class="flex gap-1 overflow-x-auto border-b border-gray-200 px-5 py-2.5 text-sm">
        <li v-for="(s, i) in steps" :key="s.label" class="flex shrink-0 items-center gap-2 pr-2" :class="s.done ? 'text-gray-900' : i === cur ? 'font-medium text-gray-900' : 'text-gray-500'">
          <span v-if="i" class="mr-1 h-px w-4 bg-gray-300" />
          <span class="grid h-5 w-5 place-items-center rounded-full text-xs" :class="s.done ? 'bg-green-100 text-green-700' : i === cur ? 'bg-gray-900 text-white' : 'bg-gray-100'">{{ s.done ? '✓' : i + 1 }}</span>{{ s.label }}
        </li>
      </ol>
      <div class="flex gap-1 border-b border-gray-200 px-4">
        <button v-for="t in tabs" :key="t.v" class="flex h-10 items-center gap-1.5 border-b-2 px-2.5 text-base" :class="tab === t.v ? 'border-gray-900 text-gray-900' : 'border-transparent text-gray-600 hover:text-gray-900'" @click="tab = t.v">
          <FeatherIcon :name="t.icon" class="h-4 w-4" />{{ t.label }}
        </button>
      </div>
      <div class="flex-1 overflow-auto p-5">
        <SummaryEditor v-if="tab === 'summary'" :data="det.data" @changed="det.reload()" />
        <template v-else-if="tab === 'report'">
          <p v-if="det.data.group" class="mb-3 rounded-lg bg-indigo-50 px-3 py-2 text-sm text-indigo-800">This property goes out in the combined report for <router-link to="/groups" class="font-medium underline">{{ det.data.group }}</router-link>. Fix its files here, then build and send from Landlord groups.</p>
          <ReportTab :data="det.data" @changed="det.reload()" />
        </template>
        <PackageTab v-else-if="tab === 'package'" :data="det.data" @changed="det.reload()" />
        <InsuranceTab v-else-if="tab === 'insurance'" :data="det.data" @changed="det.reload()" />
      </div>
    </div>
    <aside class="hidden w-80 shrink-0 overflow-auto border-l border-gray-200 lg:block">
      <div class="flex h-12 items-center border-b border-gray-200 px-5 font-medium">{{ P.property_code }}</div>
      <div class="flex items-center gap-3 border-b border-gray-200 p-5">
        <div class="grid h-12 w-12 shrink-0 place-items-center rounded-full bg-gray-100 text-lg text-gray-600">{{ initials }}</div>
        <div><div class="text-lg font-semibold leading-tight">{{ P.property_name }}</div>
          <div class="mt-1.5 flex flex-wrap gap-1"><Pill :value="det.data.run?.status" /><Pill :value="det.data.summary?.status" empty="No summary" /></div></div>
      </div>
      <section v-for="g in panel" :key="g.title" class="border-b border-gray-200 px-5 py-4">
        <div class="mb-2 flex items-center gap-1 text-base font-semibold"><FeatherIcon name="chevron-down" class="h-4 w-4" />{{ g.title }}</div>
        <div class="grid grid-cols-[7rem_1fr] items-center gap-x-2 gap-y-1">
          <template v-for="f in g.fields" :key="f.k">
            <label class="text-sm text-gray-600" :for="'f-' + f.k">{{ f.label }}</label>
            <textarea v-if="f.area" :id="'f-' + f.k" v-model="form[f.k]" rows="2" class="field resize-none" :placeholder="f.ph" @change="saveField(f.k)" />
            <input v-else :id="'f-' + f.k" v-model="form[f.k]" class="field" :placeholder="f.ph" @change="saveField(f.k)" />
          </template>
        </div>
      </section>
    </aside>
  </div>
</template>
<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { FeatherIcon, call, createResource } from 'frappe-ui'
import PageBar from '../components/PageBar.vue'
import PeriodSelect from '../components/PeriodSelect.vue'
import Pill from '../components/Pill.vue'
import SummaryEditor from '../components/SummaryEditor.vue'
import ReportTab from '../components/ReportTab.vue'
import PackageTab from '../components/PackageTab.vue'
import InsuranceTab from '../components/InsuranceTab.vue'
import { store, monthLabel, toast, errText } from '../store'
const props = defineProps({ name: String })
const tab = ref('summary')
const tabs = [{ v: 'summary', icon: 'edit-3', label: 'Summary' }, { v: 'report', icon: 'file-text', label: 'Report' }, { v: 'package', icon: 'list', label: 'Package' }, { v: 'insurance', icon: 'shield', label: 'Insurance & schedule' }]
const det = createResource({ url: 'lens_builder.api.property_detail', makeParams: () => ({ name: props.name, period: store.period }), auto: true })
watch(() => store.period, () => det.reload())
const P = computed(() => det.data?.property)
const initials = computed(() => (P.value?.property_name || '').split(/\s+/).slice(0, 2).map((w) => w[0]).join('').toUpperCase())
const form = reactive({})
watch(P, (p) => { if (p) for (const f of panel.flatMap((g) => g.fields)) form[f.k] = p[f.k] || '' }, { immediate: true })
const panel = [
  { title: 'Details', fields: [{ k: 'property_name', label: 'Name' }, { k: 'property_code', label: 'Yardi code' }, { k: 'secondary_codes', label: 'Other codes', area: 1, ph: 'Old or other codes, one per line' }, { k: 'legal_name', label: 'Legal name', ph: 'Summary title' }, { k: 'cover_entity', label: 'Cover “to”', area: 1, ph: 'Owner or association' }, { k: 'address', label: 'Address', area: 1, ph: 'Add address…' }] },
  { title: 'Recipients', fields: [{ k: 'send_to', label: 'Send to', ph: 'Add email…' }, { k: 'cc', label: 'Cc', ph: 'Add email…' }] },
]
async function saveField(k) {
  try { await call('lens_builder.api.save_property', { name: props.name, values: { [k]: form[k] } }); toast('Saved') } catch (e) { toast(errText(e)) }
}
const steps = computed(() => {
  const d = det.data || {}, s = d.summary?.status, r = d.run?.status
  return [
    { label: 'Summary written', done: !!s }, { label: 'Summary approved', done: s === 'Approved' },
    { label: 'Files received', done: (d.files || []).length > 0 }, { label: 'Report built', done: ['Built', 'Sent'].includes(r) }, { label: 'Sent', done: r === 'Sent' },
  ]
})
const cur = computed(() => steps.value.findIndex((s) => !s.done))
</script>
