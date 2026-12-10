<template>
  <div class="max-w-4xl space-y-6">
    <section>
      <div class="flex items-center justify-between"><h2 class="text-lg font-semibold">{{ C.policies_label }}</h2><Button size="sm" @click="pol.push({ coverage: '', carrier: '', expires: '', note: '' })"><template #prefix><FeatherIcon name="plus" class="h-3.5 w-3.5" /></template>Policy</Button></div>
      <table class="tbl mt-2 w-full">
        <thead><tr><th>Coverage</th><th>Carrier</th><th>Expires</th><th>Note</th><th class="w-8"></th></tr></thead>
        <tbody>
          <tr v-for="(p, i) in pol" :key="i">
            <td><input v-model="p.coverage" class="field" aria-label="Coverage" @change="save" /></td>
            <td><input v-model="p.carrier" class="field" aria-label="Carrier" @change="save" /></td>
            <td class="whitespace-nowrap"><input v-model="p.expires" type="date" class="field w-36" aria-label="Expires" @change="save" /> <span v-if="flag(p)" class="pill" :class="flag(p).c">{{ flag(p).t }}</span></td>
            <td><input v-model="p.note" class="field" placeholder="Renewed, auto-renews…" aria-label="Note" @change="save" /></td>
            <td><Button variant="ghost" aria-label="Remove policy" @click="pol.splice(i, 1); save()"><FeatherIcon name="x" class="h-4 w-4" /></Button></td>
          </tr>
          <tr v-if="!pol.length"><td colspan="5" class="text-gray-500">No policies yet.</td></tr>
        </tbody>
      </table>
    </section>
    <section>
      <div class="flex items-center justify-between"><h2 class="text-lg font-semibold">{{ C.occupants_label }}</h2><Button size="sm" @click="occ.push({ unit: '', tenant: '', status: C.statuses[1] || C.statuses[0] || '' })"><template #prefix><FeatherIcon name="plus" class="h-3.5 w-3.5" /></template>{{ C.unit_label }}</Button></div>
      <table class="tbl mt-2 w-full">
        <thead><tr><th class="w-28">{{ C.unit_label }}</th><th>{{ C.tenant_label }}</th><th>Status</th><th class="w-8"></th></tr></thead>
        <tbody>
          <tr v-for="(o, i) in occ" :key="i">
            <td><input v-model="o.unit" class="field" :aria-label="C.unit_label" @change="save" /></td>
            <td><input v-model="o.tenant" class="field" :aria-label="C.tenant_label" @change="save" /></td>
            <td><select v-model="o.status" class="field" aria-label="Status" @change="save"><option v-for="s in [...new Set([...C.statuses, o.status])]" :key="s">{{ s }}</option></select></td>
            <td><Button variant="ghost" aria-label="Remove row" @click="occ.splice(i, 1); save()"><FeatherIcon name="x" class="h-4 w-4" /></Button></td>
          </tr>
          <tr v-if="!occ.length"><td colspan="4" class="text-gray-500">No rows yet.</td></tr>
        </tbody>
      </table>
      <p class="mt-1 text-sm text-gray-600">{{ occ.filter((o) => /non|expired|missing/i.test(o.status)).length }} of {{ occ.length }} out of compliance.</p>
    </section>
    <section>
      <h2 class="text-lg font-semibold">{{ data.client.accounting_system }} schedule</h2>
      <div class="mt-2 grid max-w-xl grid-cols-[9rem_1fr] items-center gap-2">
        <label class="text-sm text-gray-600">Run day</label><input v-model.number="sch.run_day" type="number" min="1" max="28" class="field bg-gray-50" @change="saveSched" />
        <label class="text-sm text-gray-600">Delivery</label><select v-model="sch.delivery" class="field bg-gray-50" @change="saveSched"><option>Separate files (zip)</option><option>One combined PDF</option></select>
        <label class="text-sm text-gray-600">Send as Excel</label><input v-model="sch.send_as_excel" class="field bg-gray-50" placeholder="e.g. Deposit Register" @change="saveSched" />
      </div>
    </section>
  </div>
</template>
<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { Button, FeatherIcon, call } from 'frappe-ui'
import { toast, errText } from '../store'
const props = defineProps({ data: Object })
const C = computed(() => props.data.client)
const pol = ref([]), occ = ref([]), sch = reactive({})
watch(() => props.data, (d) => {
  pol.value = d.property.policies.map(({ coverage, carrier, expires, note }) => ({ coverage, carrier, expires, note }))
  occ.value = d.property.occupants.map(({ unit, tenant, status }) => ({ unit, tenant, status }))
  Object.assign(sch, { run_day: d.property.run_day, delivery: d.property.delivery, send_as_excel: d.property.send_as_excel || '' })
}, { immediate: true })
function flag(p) {
  if (!p.expires) return null
  const [y, m] = props.data.period.split('-').map(Number), end = new Date(y, m, 0), [ey, em, ed] = p.expires.split('-').map(Number)
  const days = Math.round((new Date(ey, em - 1, ed) - end) / 864e5)
  if (days < 0) return { t: 'Expired', c: 'bg-red-100 text-red-700' }
  if (days <= C.value.expiry_warn_days) return { t: `${days} days`, c: 'bg-amber-100 text-amber-700' }
  return null
}
async function save() { try { await call('lens_builder.api.save_property', { name: props.data.property.name, values: { policies: pol.value, occupants: occ.value } }); toast('Saved') } catch (e) { toast(errText(e)) } }
async function saveSched() { try { await call('lens_builder.api.save_property', { name: props.data.property.name, values: { ...sch } }); toast('Saved') } catch (e) { toast(errText(e)) } }
</script>
