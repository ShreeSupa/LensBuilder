<template>
  <div>
    <div class="flex flex-wrap items-center justify-between gap-2 rounded-lg px-3 py-2 text-sm" :class="saved ? 'bg-indigo-50 text-indigo-800' : 'bg-gray-50 text-gray-700'">
      <span v-if="saved">The report uses this document. Changes on the Form tab are not in it. Last saved {{ savedLabel }}.</span>
      <span v-else>This document starts from the form. When you edit it, the report uses the document instead of the form.</span>
      <span class="flex items-center gap-2">
        <span class="text-xs text-gray-500">{{ state }}</span>
        <Button v-if="saved && !readonly" size="sm" @click="reset">Start again from the form</Button>
      </span>
    </div>
    <p class="mt-2 text-xs text-gray-500">Tip: a horizontal line starts a new page in the PDF. The letterhead is added to every page.</p>
    <div v-if="loading" class="py-10 text-center text-gray-500">Loading…</div>
    <div v-else class="mt-3 rounded-xl bg-gray-100 p-4">
      <div class="doc-page mx-auto max-w-[8.5in] rounded-md bg-white shadow-sm ring-1 ring-gray-200">
        <TextEditor
          :key="editorKey"
          :content="html"
          :editable="!readonly"
          :fixed-menu="readonly ? false : menu"
          :bubble-menu="false"
          :upload-args="{ private: true, doctype: 'Lens Summary', docname: summary.name }"
          editor-class="doc-body prose-sm max-w-none min-h-[9in] px-[0.9in] py-[0.7in] focus:outline-none"
          @change="onChange"
        />
      </div>
    </div>
  </div>
</template>
<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { Button, TextEditor, call } from 'frappe-ui'
import { toast, errText } from '../store'

const props = defineProps({ summary: Object, readonly: Boolean })
const emit = defineEmits(['changed'])
const html = ref(''), loading = ref(true), state = ref(''), editorKey = ref(0)
const saved = computed(() => !!props.summary.document_on)
const savedLabel = computed(() => (props.summary.document_on || '').slice(0, 16))
const menu = [
  ['Paragraph', 'Heading 2', 'Heading 3'], 'Separator',
  'Bold', 'Italic', 'Underline', 'FontColor', 'Separator',
  'Bullet List', 'Numbered List', 'Separator',
  'Align Left', 'Align Center', 'Align Right', 'Separator',
  'Image', 'Link', ['InsertTable', 'AddColumnAfter', 'AddRowAfter', 'DeleteColumn', 'DeleteRow', 'MergeCells', 'DeleteTable'], 'Horizontal Rule', 'Separator',
  'Undo', 'Redo',
]

async function load() {
  loading.value = true
  try { html.value = await call('lens_builder.api.summary_document', { name: props.summary.name }) } catch (e) { toast(errText(e)) } finally { loading.value = false; editorKey.value++ }
}
onMounted(load)

let timer = null, pending = null
function onChange(v) {
  if (props.readonly) return
  pending = v; state.value = 'Unsaved changes'
  clearTimeout(timer); timer = setTimeout(save, 1200)
}
async function save() {
  if (pending === null) return
  const v = pending; pending = null; state.value = 'Saving…'
  try {
    await call('lens_builder.api.save_summary_document', { name: props.summary.name, html: v })
    state.value = 'Saved'
    if (!saved.value) emit('changed')
  } catch (e) { state.value = 'Not saved'; toast(errText(e)) }
}
onBeforeUnmount(() => { clearTimeout(timer); save() })

async function reset() {
  if (!confirm('Discard the document and rebuild it from the form? Your edits in the document will be lost.')) return
  try { await call('lens_builder.api.clear_summary_document', { name: props.summary.name }); pending = null; state.value = ''; emit('changed'); await load(); toast('Rebuilt from the form') } catch (e) { toast(errText(e)) }
}
defineExpose({ flush: save })
</script>
<style>
.doc-body { font-family: Helvetica, Arial, sans-serif; font-size: 10.5pt; line-height: 1.35; color: #000; }
.doc-body p { margin: 0 0 3pt; }
.doc-body ul ul { list-style: square; }
.doc-body table td, .doc-body table th { border: 1px solid #999; padding: 2px 5px; }
.doc-body table th { background: #ebebeb; }
.doc-body hr { border: 0; border-top: 2px dashed #c7c7f5; margin: 14pt 0; }
.doc-body hr::after { content: 'Page break'; display: block; text-align: center; font-size: 10px; color: #8b8bd8; }
</style>
