<template>
  <PageBar>
    <span class="text-gray-600">Properties</span><span class="text-gray-400">/</span>
    <Dropdown :options="[{ label: 'List view', icon: 'list', onClick: () => (view = 'list') }, { label: 'Cards view', icon: 'grid', onClick: () => (view = 'cards') }]">
      <button class="flex items-center gap-1.5 rounded px-1 hover:bg-gray-100"><FeatherIcon :name="view === 'list' ? 'list' : 'grid'" class="h-4 w-4" />{{ view === 'list' ? 'List' : 'Cards' }} view<FeatherIcon name="chevron-down" class="h-4 w-4" /></button>
    </Dropdown>
    <template #actions>
      <PeriodSelect />
      <button v-if="store.boot?.is_manager" class="btn-lens" @click="showNew = true"><FeatherIcon name="plus" class="h-4 w-4" />Create</button>
    </template>
  </PageBar>
  <div class="flex flex-wrap items-center justify-between gap-2 px-5 py-3">
    <div class="flex flex-wrap gap-2">
      <TextInput v-model="q.code" placeholder="Code" class="w-36" />
      <TextInput v-model="q.name" placeholder="Property" class="w-44" />
      <template v-if="showFilters">
        <Select v-model="q.run" :options="['Any report status', 'Not started', 'Collecting', 'Ready', 'Built', 'Sent']" class="w-44" />
        <Select v-model="q.sum" :options="['Any summary', 'No summary', 'Draft', 'In review', 'Approved']" class="w-40" />
      </template>
    </div>
    <div class="flex items-center gap-2">
      <Button @click="list.reload()"><FeatherIcon name="refresh-cw" class="h-4 w-4" /></Button>
      <Button @click="showFilters = !showFilters"><template #prefix><FeatherIcon name="filter" class="h-4 w-4" /></template>Filter{{ activeFilters ? ' · ' + activeFilters : '' }}</Button>
      <Select v-model="q.sort" :options="[{ label: 'Sort: Property', value: 'property_name' }, { label: 'Sort: Code', value: 'property_code' }, { label: 'Sort: Run day', value: 'run_day' }, { label: 'Sort: Reports', value: 'reports' }]" class="w-40" />
    </div>
  </div>
  <div class="flex-1 overflow-auto px-5">
    <div v-if="list.loading && !list.data" class="py-10 text-center text-gray-500">Loading…</div>
    <table v-else-if="view === 'list'" class="tbl w-full">
      <thead><tr><th>Code</th><th>Property</th><th class="!text-right">Reports</th><th>Package</th><th>Run day</th><th>Summary</th><th>{{ monthLabel(store.period) }}</th></tr></thead>
      <tbody>
        <tr v-for="p in page" :key="p.name" class="cursor-pointer hover:bg-gray-50" @click="open(p)">
          <td class="text-gray-600">{{ p.property_code }}</td>
          <td class="font-medium">{{ p.property_name }}</td>
          <td class="text-right tabular-nums">{{ p.package.length }}</td>
          <td><span v-for="r in p.package.slice(0, 3)" :key="r" class="mr-1 inline-block whitespace-nowrap rounded bg-gray-100 px-1.5 text-sm text-gray-700">{{ r }}</span><span v-if="p.package.length > 3" class="text-sm text-gray-500">+{{ p.package.length - 3 }}</span></td>
          <td class="text-gray-600">Day {{ p.run_day || '–' }}</td>
          <td><Pill :value="p.summary?.status" empty="No summary" /></td>
          <td><Pill :value="p.run?.status" /></td>
        </tr>
        <tr v-if="!page.length"><td colspan="7" class="py-10 text-center text-gray-500">No properties match these filters.</td></tr>
      </tbody>
    </table>
    <div v-else class="grid grid-cols-1 gap-3 pb-5 md:grid-cols-2 xl:grid-cols-3">
      <div v-for="p in page" :key="p.name" class="card flex min-h-[150px] cursor-pointer flex-col p-4 hover:shadow-md" @click="open(p)">
        <div class="text-base font-medium">{{ p.property_name }}</div>
        <div class="text-sm text-gray-600">{{ p.property_code }} · {{ p.package.length }} reports · Day {{ p.run_day || '–' }}</div>
        <div class="mt-2"><span v-for="r in p.package.slice(0, 4)" :key="r" class="mb-1 mr-1 inline-block rounded bg-gray-100 px-1.5 text-sm text-gray-700">{{ r }}</span></div>
        <div class="mt-auto flex justify-end gap-1.5 pt-2"><Pill :value="p.summary?.status" empty="No summary" /><Pill :value="p.run?.status" /></div>
      </div>
    </div>
  </div>
  <footer class="flex items-center justify-between border-t border-gray-200 px-5 py-2">
    <div class="flex rounded-lg bg-gray-100 p-0.5"><button v-for="s in [20, 50, 100]" :key="s" class="h-6 rounded-md px-2.5 text-sm" :class="size === s ? 'bg-white shadow-sm' : 'text-gray-600'" @click="size = s; pg = 1">{{ s }}</button></div>
    <div class="flex items-center gap-2 text-sm text-gray-600">{{ rows.length ? `${(pg - 1) * size + 1}–${Math.min(pg * size, rows.length)} of ${rows.length}` : '0 of 0' }}
      <Button :disabled="pg <= 1" @click="pg--"><FeatherIcon name="chevron-left" class="h-4 w-4" /></Button><Button :disabled="pg * size >= rows.length" @click="pg++"><FeatherIcon name="chevron-right" class="h-4 w-4" /></Button></div>
  </footer>
  <Dialog v-model="showNew" :options="{ title: 'New property', size: 'lg' }">
    <template #body-content>
      <div class="space-y-3">
        <FormControl v-model="np.code" label="Property code" placeholder="e.g. WP" description="Must match the code in the file names the accounting system sends." />
        <FormControl v-model="np.name" label="Property name" />
        <FormControl v-model="np.reports" type="textarea" :rows="6" label="Reports in the package (one per line, in order)" />
        <ErrorMessage :message="npErr" />
      </div>
    </template>
    <template #actions><div class="flex justify-end gap-2"><Button @click="showNew = false">Cancel</Button><button class="btn-lens" @click="createProp">Create</button></div></template>
  </Dialog>
</template>
<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { Button, Dialog, Dropdown, ErrorMessage, FeatherIcon, FormControl, Select, TextInput, call, createResource } from 'frappe-ui'
import PageBar from '../components/PageBar.vue'
import PeriodSelect from '../components/PeriodSelect.vue'
import Pill from '../components/Pill.vue'
import { store, monthLabel, remember, errText } from '../store'
const router = useRouter()
const view = ref(localStorage.getItem('lens.view') || 'list')
watch(view, (v) => remember('view', v))
const q = reactive({ code: '', name: '', run: 'Any report status', sum: 'Any summary', sort: 'property_name' })
const showFilters = ref(false), size = ref(20), pg = ref(1)
const list = createResource({ url: 'lens_builder.api.properties', makeParams: () => ({ client: store.client, period: store.period }), auto: true })
watch(() => store.period, () => list.reload())
watch(q, () => (pg.value = 1))
const activeFilters = computed(() => (q.run !== 'Any report status') + (q.sum !== 'Any summary'))
const rows = computed(() => (list.data || []).filter((p) =>
  p.property_code.toLowerCase().includes(q.code.toLowerCase()) && p.property_name.toLowerCase().includes(q.name.toLowerCase()) &&
  (q.run === 'Any report status' || (p.run?.status || 'Not started') === q.run) && (q.sum === 'Any summary' || (p.summary?.status || 'No summary') === q.sum)
).sort((a, b) => q.sort === 'reports' ? b.package.length - a.package.length : q.sort === 'run_day' ? (a.run_day || 99) - (b.run_day || 99) : String(a[q.sort]).localeCompare(String(b[q.sort]), undefined, { numeric: true })))
const page = computed(() => rows.value.slice((pg.value - 1) * size.value, pg.value * size.value))
const open = (p) => router.push('/properties/' + encodeURIComponent(p.name))
const showNew = ref(false), npErr = ref('')
const np = reactive({ code: '', name: '', reports: 'Management Summary\nCash Flow\nBudget Comparison\nBalance Sheet\nBank Register\nDeposit Register\nAged Receivable' })
async function createProp() {
  npErr.value = ''
  try {
    const name = await call('lens_builder.api.create_property', { client: store.client, property_code: np.code, property_name: np.name, reports: np.reports.split('\n').map((x) => x.trim()).filter(Boolean) })
    showNew.value = false; router.push('/properties/' + encodeURIComponent(name))
  } catch (e) { npErr.value = errText(e) }
}
</script>
