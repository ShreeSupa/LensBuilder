<template>
  <PageBar>Dashboard
    <template #actions>
      <Button :loading="d.loading" @click="d.reload()"><template #prefix><FeatherIcon name="refresh-cw" class="h-4 w-4" /></template>Refresh</Button>
      <PeriodSelect />
      <button v-if="store.boot?.is_manager" class="btn-lens" :disabled="pipe.loading" @click="pipe.submit()"><FeatherIcon name="download-cloud" class="h-4 w-4" />Check for new reports</button>
    </template>
  </PageBar>
  <div class="flex-1 overflow-auto bg-gray-50 p-5">
    <div v-if="d.error" class="text-red-600">{{ errText(d.error) }}</div>
    <template v-else-if="x">
      <!-- KPI row -->
      <div class="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <div v-for="k in kpis" :key="k.label" class="card bg-white px-4 py-3">
          <div class="text-sm text-gray-600">{{ k.label }}</div>
          <div class="mt-1 flex items-baseline gap-2"><span class="text-2xl font-semibold tabular-nums">{{ k.value }}</span>
            <span v-if="k.delta != null" class="text-sm tabular-nums" :class="k.delta > 0 ? 'text-green-700' : k.delta < 0 ? 'text-red-600' : 'text-gray-500'">{{ k.delta > 0 ? '▲' : k.delta < 0 ? '▼' : '' }} {{ Math.abs(k.delta) }}</span></div>
          <div class="text-sm text-gray-500">{{ k.sub }}</div>
          <svg v-if="k.spark" viewBox="0 0 100 24" class="mt-2 h-6 w-full" preserveAspectRatio="none" aria-hidden="true"><polyline :points="spark(k.spark)" fill="none" stroke="#3b7bd9" stroke-width="1.5" vector-effect="non-scaling-stroke" /></svg>
        </div>
      </div>

      <!-- Trend + status -->
      <div class="mt-3 grid gap-3 xl:grid-cols-[3fr_2fr]">
        <div class="card bg-white p-4">
          <div class="flex items-start justify-between"><div><div class="text-base font-medium">Six-month trend</div><div class="text-sm text-gray-600">Files received and reports sent, by report month</div></div>
            <div class="flex gap-4 text-sm text-gray-600"><span><i class="mr-1.5 inline-block h-2 w-2 rounded-sm bg-blue-200" />Files</span><span><i class="mr-1.5 inline-block h-2 w-2 rounded-full" style="background:#30a66d" />Sent</span></div></div>
          <svg viewBox="0 0 600 200" class="mt-3 w-full" role="img" :aria-label="'Files and sent reports for the last six months'">
            <line v-for="g in 5" :key="g" x1="40" :x2="590" :y1="20 + (g - 1) * 37.5" :y2="20 + (g - 1) * 37.5" stroke="#eee" />
            <text v-for="g in 5" :key="'t' + g" x="34" :y="24 + (g - 1) * 37.5" text-anchor="end" font-size="10" fill="#888">{{ Math.round(maxF * (1 - (g - 1) / 4)) }}</text>
            <g v-for="(t, i) in x.trend" :key="t.period">
              <rect :x="55 + i * 90" :y="170 - (t.files / maxF) * 150" width="50" :height="(t.files / maxF) * 150" rx="3" :fill="t.period === x.period ? '#3b7bd9' : '#bfd4f3'"><title>{{ monthLabel(t.period) }}: {{ t.files }} files</title></rect>
              <text :x="80 + i * 90" y="188" text-anchor="middle" font-size="11" fill="#666">{{ short(t.period) }}</text>
            </g>
            <polyline :points="x.trend.map((t, i) => `${80 + i * 90},${170 - (t.sent / maxS) * 150}`).join(' ')" fill="none" stroke="#30a66d" stroke-width="2" />
            <g v-for="(t, i) in x.trend" :key="'s' + t.period"><circle :cx="80 + i * 90" :cy="170 - (t.sent / maxS) * 150" r="3.5" fill="#30a66d"><title>{{ monthLabel(t.period) }}: {{ t.sent }} sent</title></circle></g>
          </svg>
        </div>
        <div class="card bg-white p-4">
          <div class="text-base font-medium">Report status</div>
          <div class="text-sm text-gray-600">{{ monthLabel(store.period) }} · {{ n('Sent') }} of {{ x.properties }} sent</div>
          <div class="mt-3 flex items-center gap-6">
            <svg viewBox="0 0 120 120" class="h-36 w-36 shrink-0" role="img" :aria-label="`${n('Sent')} of ${x.properties} sent`">
              <circle cx="60" cy="60" r="46" fill="none" stroke="#eee" stroke-width="16" />
              <circle v-for="a in arcs" :key="a.k" cx="60" cy="60" r="46" fill="none" :stroke="a.c" stroke-width="16" :stroke-dasharray="`${a.len} ${C}`" :stroke-dashoffset="-a.off" transform="rotate(-90 60 60)"><title>{{ a.k }}: {{ n(a.k) }}</title></circle>
              <text x="60" y="58" text-anchor="middle" font-size="22" font-weight="600">{{ pct }}%</text><text x="60" y="76" text-anchor="middle" font-size="10" fill="#888">sent</text>
            </svg>
            <div class="space-y-1.5 text-sm"><div v-for="s in [...segs, { k: 'Not started', c: '#d4d4d4' }]" :key="s.k" class="flex items-center gap-2"><i class="inline-block h-2.5 w-2.5 rounded-full" :style="{ background: s.c }" /><span class="w-24 text-gray-700">{{ s.k }}</span><b class="tabular-nums">{{ n(s.k) }}</b></div></div>
          </div>
        </div>
      </div>

      <!-- Completeness + missing -->
      <div class="mt-3 grid gap-3 xl:grid-cols-2">
        <div class="card bg-white p-4">
          <div class="text-base font-medium">Files in, by property</div>
          <div class="text-sm text-gray-600">Required reports received for {{ monthLabel(store.period) }}, least complete first</div>
          <div class="mt-3 max-h-80 overflow-auto pr-1">
            <div v-for="c in x.complete" :key="c.name" class="grid cursor-pointer grid-cols-[11rem_1fr_3.5rem] items-center gap-3 rounded py-1 text-sm hover:bg-gray-50" @click="$router.push('/properties/' + c.name)">
              <span class="truncate" :title="c.property_name">{{ c.property_name }}</span>
              <div class="h-2 rounded bg-gray-100"><div class="h-2 rounded" :style="{ width: (c.have / c.need) * 100 + '%', background: c.have === c.need ? '#30a66d' : c.have ? '#e79913' : '#e5484d' }" /></div>
              <span class="text-right tabular-nums text-gray-700">{{ c.have }}/{{ c.need }}</span>
            </div>
            <div v-if="!x.complete.length" class="py-6 text-center text-gray-500">No properties with reports set.</div>
          </div>
        </div>
        <div class="card bg-white p-4">
          <div class="text-base font-medium">Missing reports</div>
          <div class="text-sm text-gray-600">{{ x.missing.length }} still to come for reports not yet sent</div>
          <div v-if="x.missing_by_report.length" class="mt-3 space-y-1.5">
            <div v-for="[name, count] in x.missing_by_report" :key="name" class="grid grid-cols-[11rem_1fr_2.5rem] items-center gap-3 text-sm"><span class="truncate">{{ name }}</span>
              <div class="h-2 rounded bg-gray-100"><div class="h-2 rounded bg-red-400" :style="{ width: (count / maxMiss) * 100 + '%' }" /></div><b class="text-right tabular-nums font-medium">{{ count }}</b></div>
          </div>
          <table class="tbl mt-4 w-full">
            <thead><tr><th>Property</th><th>Missing report</th></tr></thead>
            <tbody>
              <tr v-for="(m, i) in x.missing.slice(0, 10)" :key="i" class="cursor-pointer hover:bg-gray-50" @click="$router.push('/properties/' + m.property)"><td>{{ m.property_name }}</td><td class="text-gray-700">{{ m.report }}</td></tr>
              <tr v-if="!x.missing.length"><td colspan="2" class="py-6 text-center text-gray-500">Nothing missing.</td></tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Next up + mix -->
      <div class="mt-3 grid gap-3 xl:grid-cols-[3fr_2fr]">
        <div class="card bg-white p-4">
          <div class="text-base font-medium">Next up</div>
          <div class="text-sm text-gray-600">Not yet sent, by schedule day</div>
          <table class="tbl mt-2 w-full">
            <thead><tr><th>Property</th><th>Run day</th><th>Summary</th><th>Report</th></tr></thead>
            <tbody>
              <tr v-for="p in x.due" :key="p.name" class="cursor-pointer hover:bg-gray-50" @click="$router.push('/properties/' + p.name)">
                <td><span class="font-medium">{{ p.property_name }}</span> <span class="text-gray-500">{{ p.property_code }}</span></td>
                <td class="text-gray-600">Day {{ p.run_day || '–' }}</td>
                <td><Pill :value="p.summary?.status" empty="No summary" /></td>
                <td><Pill :value="p.run?.status" /></td>
              </tr>
              <tr v-if="!x.due.length"><td colspan="4" class="py-6 text-center text-gray-500">Everything is sent for this month.</td></tr>
            </tbody>
          </table>
        </div>
        <div class="card bg-white p-4">
          <div class="text-base font-medium">Report mix</div>
          <div class="text-sm text-gray-600">How many properties include each report</div>
          <div v-for="[name, count] in x.mix" :key="name" class="mt-2 grid grid-cols-[10rem_1fr_2rem] items-center gap-3 text-sm">
            <span class="truncate">{{ name }}</span>
            <div class="h-2 rounded bg-gray-100"><div class="h-2 rounded bg-blue-500" :style="{ width: (count / Math.max(1, x.properties)) * 100 + '%' }" /></div>
            <b class="text-right font-medium">{{ count }}</b>
          </div>
          <template v-if="x.flags.length">
            <div class="mt-5 text-base font-medium">Open questions</div>
            <div v-for="f in x.flags" :key="f.name" class="mt-1.5 text-sm"><span class="mr-2 rounded bg-gray-100 px-1.5">{{ f.name }}</span><span class="text-gray-600">{{ f.notes }}</span></div>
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
const x = computed(() => d.data)
const n = (k) => x.value?.status?.[k] || 0
const segs = [{ k: 'Sent', c: '#30a66d' }, { k: 'Built', c: '#3b7bd9' }, { k: 'Ready', c: '#e79913' }, { k: 'Collecting', c: '#f0c36d' }]
const C = 2 * Math.PI * 46
const arcs = computed(() => { let off = 0; const tot = Math.max(1, x.value.properties); return segs.map((s) => { const len = (n(s.k) / tot) * C; const a = { ...s, len, off }; off += len; return a }) })
const pct = computed(() => Math.round((n('Sent') / Math.max(1, x.value.properties)) * 100))
const maxF = computed(() => Math.max(4, ...x.value.trend.map((t) => t.files)))
const maxS = computed(() => Math.max(1, x.value.properties, ...x.value.trend.map((t) => t.sent)))
const maxMiss = computed(() => Math.max(1, ...x.value.missing_by_report.map((m) => m[1])))
const short = (p) => new Date(p.slice(0, 7) + '-15').toLocaleString('en-US', { month: 'short' })
const spark = (vals) => { const m = Math.max(1, ...vals); return vals.map((v, i) => `${(i / Math.max(1, vals.length - 1)) * 100},${22 - (v / m) * 20}`).join(' ') }
const kpis = computed(() => {
  const v = x.value, s = v.summaries || {}, t = v.trend, prev = t[t.length - 2] || {}, cur = t[t.length - 1] || {}
  const full = v.complete.filter((c) => c.have === c.need).length
  return [
    { label: 'Properties', value: v.properties, sub: `${v.reports_per_month} reports a month` },
    { label: 'Files this month', value: v.files_this_period, delta: cur.files - (prev.files || 0), sub: `${v.unmatched} need filing`, spark: t.map((r) => r.files) },
    { label: 'All files in', value: full, sub: `of ${v.complete.length} properties` },
    { label: 'Summaries approved', value: s.Approved || 0, sub: `${s['In review'] || 0} in review · ${s.Draft || 0} draft` },
    { label: 'Built', value: n('Built'), sub: 'ready to send' },
    { label: 'Sent', value: n('Sent'), delta: cur.sent - (prev.sent || 0), sub: `${pct.value}% of ${monthLabel(store.period)}`, spark: t.map((r) => r.sent) },
  ]
})
</script>
