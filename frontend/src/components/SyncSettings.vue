<template>
  <div v-if="s" class="max-w-3xl">
    <div class="mb-4 flex items-start justify-between gap-4">
      <div><h2 class="text-xl font-semibold">Sync settings</h2><p class="text-gray-600">How and when reports are picked up from the mailbox.</p></div>
      <div class="flex shrink-0 gap-2"><Button :loading="running" @click="runNow"><template #prefix><FeatherIcon name="refresh-cw" class="h-4 w-4" /></template>Run now</Button><button class="btn-lens" :disabled="saving" @click="save">Save</button></div>
    </div>
    <div class="mb-6 grid grid-cols-2 gap-4 rounded-lg border border-gray-200 p-4">
      <div><div class="text-sm text-gray-600">Last run</div><div class="mt-1">{{ when(s.last_run) || '—' }}</div></div>
      <div><div class="text-sm text-gray-600">Last run status</div><div class="mt-1"><Pill v-if="s.last_status" :value="s.last_status" /><span v-else>—</span></div></div>
    </div>
    <div class="grid grid-cols-2 gap-4">
      <FormControl v-model="s.enabled" type="checkbox" label="Scheduled sync enabled" class="col-span-2" />
      <FormControl v-model="s.sync_via" type="select" label="Where reports arrive" :options="['Email', 'Upload only']" />
      <FormControl v-model="s.email_account" type="select" label="Incoming email account" :options="[{ label: 'Every incoming account', value: '' }, ...s.email_accounts]" />
      <FormControl v-model="s.accept_from" type="textarea" label="Accept reports only from" description="One address per line, e.g. cdr@yardi.com. Empty: each client's senders." class="col-span-2" />
    </div>
    <h3 class="mb-2 mt-6 text-lg font-semibold">Schedule</h3>
    <div class="grid grid-cols-2 gap-4">
      <FormControl v-model="s.run_times" label="Run times (24h, comma separated)" placeholder="06:00, 14:00" description="Empty: every 5 minutes. Each run loads every report that arrived since the last one." />
      <FormControl v-model="s.time_zone" type="select" label="Time zone" :options="zones" />
      <FormControl v-model="s.keep_days" type="number" label="Keep logs for (days)" description="Import log and sync runs only. Report files are kept." />
    </div>
    <h3 class="mb-2 mt-6 text-lg font-semibold">Alerts</h3>
    <FormControl v-model="s.alert_emails" type="textarea" label="Send failed-run alerts to" description="One email address per line." />
    <p class="mt-4 text-sm text-gray-500">Files that arrive by email are also loaded as soon as they come in; those show as “On arrival” runs.</p>
  </div>
  <div v-else class="text-gray-600">Loading…</div>
</template>
<script setup>
import { ref, onMounted } from 'vue'
import { Button, FeatherIcon, FormControl, call } from 'frappe-ui'
import Pill from './Pill.vue'
import { toast, errText } from '../store'
const s = ref(null), saving = ref(false), running = ref(false)
const zones = ['America/New_York', 'America/Chicago', 'America/Denver', 'America/Los_Angeles', 'America/Adak', 'Asia/Kolkata', 'UTC']
const when = (t) => (t ? new Date(t.replace(' ', 'T')).toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' }) : '')
async function load() { s.value = await call('lens_builder.api_sync.sync_settings') }
onMounted(() => load().catch((e) => toast(errText(e))))
async function save() {
  saving.value = true
  try { s.value = await call('lens_builder.api_sync.save_sync_settings', { values: s.value }); toast('Sync settings saved') } catch (e) { toast(errText(e)) } finally { saving.value = false }
}
async function runNow() {
  running.value = true
  try { const r = await call('lens_builder.api.run_pipeline_now'); toast(`Checked: ${r.emails_processed} new emails`); await load() } catch (e) { toast(errText(e)) } finally { running.value = false }
}
</script>
