<template>
  <div class="max-w-3xl">
    <h2 class="text-xl font-semibold">Report package</h2>
    <p class="mt-1 text-gray-600">The order the owner receives. It decides which files are expected each month.</p>
    <ol class="mt-3 divide-y divide-gray-100 border-y border-gray-100">
      <li v-for="(r, i) in pkg" :key="r.report_type" class="flex items-center gap-3 py-2">
        <span class="w-6 text-right tabular-nums text-gray-500">{{ i + 1 }}</span>
        <span class="flex-1 font-medium">{{ r.report_type }}</span>
        <label class="flex items-center gap-1.5 text-sm text-gray-600"><input v-model="r.required" type="checkbox" :true-value="1" :false-value="0" class="rounded" @change="save" />Required</label>
        <Button variant="ghost" :disabled="!i" aria-label="Move up" @click="move(i, -1)"><FeatherIcon name="arrow-up" class="h-4 w-4" /></Button>
        <Button variant="ghost" :disabled="i === pkg.length - 1" aria-label="Move down" @click="move(i, 1)"><FeatherIcon name="arrow-down" class="h-4 w-4" /></Button>
        <Button variant="ghost" :aria-label="'Remove ' + r.report_type" @click="pkg.splice(i, 1); save()"><FeatherIcon name="x" class="h-4 w-4" /></Button>
      </li>
    </ol>
    <div class="mt-3 flex gap-2">
      <select v-model="add" class="h-7 flex-1 rounded-lg border-0 bg-gray-100 text-base focus:ring-0" aria-label="Add report"><option value="">Add a report…</option><option v-for="t in available" :key="t">{{ t }}</option></select>
      <Button :disabled="!add" @click="pkg.push({ report_type: add, required: 1 }); add = ''; save()">Add</Button>
    </div>
  </div>
</template>
<script setup>
import { computed, ref, watch } from 'vue'
import { Button, FeatherIcon, call, createResource } from 'frappe-ui'
import { toast, errText } from '../store'
const props = defineProps({ data: Object })
const pkg = ref([]), add = ref('')
watch(() => props.data, (d) => (pkg.value = d.property.package.map((p) => ({ report_type: p.report_type, required: p.required }))), { immediate: true })
const types = createResource({ url: 'frappe.client.get_list', params: { doctype: 'Lens Report Type', fields: ['name'], limit_page_length: 0, order_by: 'name asc' }, auto: true })
const available = computed(() => (types.data || []).map((t) => t.name).filter((n) => !['Cover Page', 'Table of Contents'].includes(n) && !pkg.value.some((p) => p.report_type === n)))
function move(i, d) { const a = pkg.value; [a[i], a[i + d]] = [a[i + d], a[i]]; save() }
async function save() { try { await call('lens_builder.api.save_property', { name: props.data.property.name, values: { package: pkg.value } }); toast('Package saved') } catch (e) { toast(errText(e)) } }
</script>
