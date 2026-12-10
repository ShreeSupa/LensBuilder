<template>
  <PageBar>Dashboard
    <template #actions>
      <Button :loading="d.loading" @click="d.reload()"><template #prefix><FeatherIcon name="refresh-cw" class="h-4 w-4" /></template>Refresh</Button>
      <PeriodSelect />
      <button v-if="store.boot?.is_manager" class="btn-lens" :disabled="pipe.loading" @click="pipe.submit()"><FeatherIcon name="download-cloud" class="h-4 w-4" />Check for new reports</button>
    </template>
  </PageBar>
  <div class="flex-1 overflow-auto p-5">
    <div v-if="d.error" class="text-red-600">{{ errText(d.error) }}</div>
    <template v-else-if="d.data">
      <div class="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <div v-for="k in kpis" :key="k.label" class="card px-4 py-3">
          <div class="text-sm text-gray-600">{{ k.label }}</div>
          <div class="mt-1 text-2xl font-semibold">{{ k.value }}</div>
          <div class="text-sm text-gray-500">{{ k.sub }}</div>
        </div>
      </div>
      <div class="mt-3 grid gap-3 xl:grid-cols-[3fr_2fr]">
        <div class="card p-4">
          <div class="text-base font-medium">Report status</div>
          <div class="text-sm text-gray-600">{{ monthLabel(store.period) }} · {{ n('Sent') }} of {{ d.data.properties }} sent</div>
          <div class="mt-3 flex h-2.5 overflow-hidden rounded-full bg-gray-100">
            <i v-for="s in segs" :key="s.k" :style="{ width: (n(s.k) / Math.max(1, d.data.properties)) * 100 + '%', background: s.c }" />
          </div>
          <div class="mt-2 flex flex-wrap gap-4 text-sm text-gray-600">
            <span v-for="s in [...segs, { k: 'Not started', c: '#d4d4d4' }]" :key="s.k"><i class="mr-1.5 inline-block h-2 w-2 rounded-full" :style="{ background: s.c }" />{{ s.k }} {{ n(s.k) }}</span>
          </div>
          <div class="mt-5 text-base font-medium">Next up</div>
          <div class="text-sm text-gray-600">Not yet sent, by schedule day</div>
          <table class="tbl mt-2 w-full">
            <thead><tr><th>Property</th><th>Run day</th><th>Summary</th><th>Report</th></tr></thead>
            <tbody>
              <tr v-for="p in d.data.due" :key="p.name" class="cursor-pointer hover:bg-gray-50" @click="$router.push('/properties/' + p.name)">
                <td><span class="font-medium">{{ p.property_name }}</span> <span class="text-gray-500">{{ p.property_code }}</span></td>
                <td class="text-gray-600">Day {{ p.run_day || '–' }}</td>
                <td><Pill :value="p.summary?.status" empty="No summary" /></td>
                <td><Pill :value="p.run?.status" /></td>
              </tr>
              <tr v-if="!d.data.due.length"><td colspan="4" class="py-6 text-center text-gray-500">Everything is sent for this month.</td></tr>
            </tbody>
          </table>
        </div>
        <div class="card p-4">
          <div class="text-base font-medium">Report mix</div>
          <div class="text-sm text-gray-600">How many properties include each report</div>
          <div v-for="[name, count] in d.data.mix" :key="name" class="mt-2 grid grid-cols-[10rem_1fr_2rem] items-center gap-3 text-sm">
            <span class="truncate">{{ name }}</span>
            <div class="h-2 rounded bg-gray-100"><div class="h-2 rounded bg-blue-500" :style="{ width: (count / Math.max(1, d.data.properties)) * 100 + '%' }" /></div>
            <b class="text-right font-medium">{{ count }}</b>
          </div>
          <template v-if="d.data.flags.length">
            <div class="mt-5 text-base font-medium">Open questions</div>
            <div v-for="f in d.data.flags" :key="f.name" class="mt-1.5 text-sm"><span class="mr-2 rounded bg-gray-100 px-1.5">{{ f.name }}</span><span class="text-gray-600">{{ f.notes }}</span></div>
          </template>
        </div>
      </div>
    </template>
  </div>
</template>
<script setup>
import { computed, watch } from 'vue'
import { Button, FeatherIcon, createResource } from 'frappe-ui'
import PageBar from '../components/PageBar.vue'
import PeriodSelect from '../components/PeriodSelect.vue'
import Pill from '../components/Pill.vue'
import { store, monthLabel, toast, errText } from '../store'
const d = createResource({ url: 'lens_builder.api.dashboard', makeParams: () => ({ client: store.client, period: store.period }), auto: true })
watch(() => store.period, () => d.reload())
const pipe = createResource({ url: 'lens_builder.api.run_pipeline_now', onSuccess: (r) => { toast(`${r.emails_processed} new emails, ${r.runs_updated} reports updated`); d.reload() }, onError: (e) => toast(errText(e)) })
const n = (k) => d.data?.status?.[k] || 0
const segs = [{ k: 'Sent', c: '#30a66d' }, { k: 'Built', c: '#3b7bd9' }, { k: 'Ready', c: '#e79913' }, { k: 'Collecting', c: '#f0c36d' }]
const kpis = computed(() => {
  const x = d.data, s = x.summaries || {}
  return [
    { label: 'Properties', value: x.properties, sub: `${x.reports_per_month} reports a month` },
    { label: 'Files this month', value: x.files_this_period, sub: `${x.unmatched} need filing` },
    { label: 'Summaries approved', value: s.Approved || 0, sub: `${s['In review'] || 0} in review · ${s.Draft || 0} draft` },
    { label: 'Collecting', value: n('Collecting') + n('Ready'), sub: 'waiting for files' },
    { label: 'Built', value: n('Built'), sub: 'ready to send' },
    { label: 'Sent', value: n('Sent'), sub: `${Math.round((n('Sent') / Math.max(1, x.properties)) * 100)}% of ${monthLabel(store.period)}` },
  ]
})
</script>
