<template>
  <Dialog v-model="open" :options="{ title: 'Email the report', size: 'xl' }">
    <template #body-content>
      <div v-if="!d" class="py-6 text-center text-gray-500">Loading…</div>
      <div v-else class="space-y-3">
        <FormControl v-model="d.to" label="To" placeholder="name@example.com, …" />
        <FormControl v-model="d.cc" label="Cc" placeholder="Optional" />
        <FormControl v-model="d.subject" label="Subject" />
        <FormControl v-model="d.message" type="textarea" label="Message" :rows="7" />
        <div class="flex items-center gap-2 rounded-lg bg-gray-50 px-3 py-2 text-sm text-gray-700"><FeatherIcon name="paperclip" class="h-4 w-4" />{{ d.attachment }}<span v-if="d.pages" class="text-gray-500">· {{ d.pages }} pages</span></div>
        <p class="text-xs text-gray-500">Sent from the site's outgoing email account. The month is marked Sent afterwards.</p>
      </div>
    </template>
    <template #actions>
      <div class="flex justify-end gap-2"><Button @click="open = false">Cancel</Button>
        <button class="btn-lens" :disabled="!d || sending || !d.to.trim()" @click="send"><FeatherIcon name="send" class="h-4 w-4" />{{ sending ? 'Sending…' : 'Send' }}</button></div>
    </template>
  </Dialog>
</template>
<script setup>
import { onMounted, ref } from 'vue'
import { Button, Dialog, FeatherIcon, FormControl, call } from 'frappe-ui'
import { toast, errText } from '../store'
const props = defineProps({ run: String, group: String, period: String })
const open = defineModel({ type: Boolean })
const emit = defineEmits(['sent'])
const d = ref(null), sending = ref(false)
onMounted(async () => { try { d.value = props.group ? await call('lens_builder.api.group_email_draft', { group: props.group, period: props.period }) : await call('lens_builder.api.email_draft', { name: props.run }) } catch (e) { toast(errText(e)); open.value = false } })
async function send() {
  sending.value = true
  try {
    const { to, cc, subject, message } = d.value
    if (props.group) await call('lens_builder.api.email_group_report', { group: props.group, period: props.period, to, cc, subject, message })
    else await call('lens_builder.api.email_report', { name: props.run, to, cc, subject, message })
    toast('Report emailed'); emit('sent'); open.value = false
  } catch (e) { toast(errText(e)) } finally { sending.value = false }
}
</script>
