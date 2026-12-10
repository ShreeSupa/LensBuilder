<template>
  <div class="flex flex-col overflow-hidden rounded-xl border border-gray-200 bg-gray-100" :style="{ height }">
    <div class="flex shrink-0 items-center justify-between gap-2 border-b border-gray-200 bg-white px-3 py-1.5 text-sm">
      <span class="font-medium">{{ title }}</span>
      <span class="text-gray-600">{{ error ? '' : loading ? 'Loading…' : `Page ${current} of ${pages}` }}</span>
      <div class="flex items-center gap-1">
        <button class="grid h-7 w-7 place-items-center rounded hover:bg-gray-100" aria-label="Zoom out" @click="setZoom(-0.15)">−</button>
        <span class="w-11 text-center tabular-nums">{{ Math.round(zoom * 100) }}%</span>
        <button class="grid h-7 w-7 place-items-center rounded hover:bg-gray-100" aria-label="Zoom in" @click="setZoom(0.15)">+</button>
        <a :href="src" target="_blank" class="ml-2 rounded px-2 py-1 text-gray-700 hover:bg-gray-100">Open</a>
      </div>
    </div>
    <div class="flex min-h-0 flex-1">
      <div class="hidden w-28 shrink-0 overflow-auto border-r border-gray-200 bg-white p-2 md:block">
        <button v-for="n in pages" :key="n" class="mb-2 block w-full rounded border p-0.5 text-center text-xs text-gray-500" :class="n === current ? 'border-gray-900' : 'border-gray-200'" @click="goTo(n)">
          <canvas :ref="(el) => (thumbs[n] = el)" class="block w-full bg-white" />{{ n }}
        </button>
      </div>
      <div ref="scroller" class="min-w-0 flex-1 overflow-auto p-4" @scroll="onScroll">
        <p v-if="error" class="p-6 text-center text-red-600">{{ error }}</p>
        <div v-for="n in pages" :key="n" :ref="(el) => (wraps[n] = el)" class="mx-auto mb-4 w-fit bg-white shadow">
          <canvas :ref="(el) => (canvases[n] = el)" class="block" />
        </div>
      </div>
    </div>
  </div>
</template>
<script setup>
import { onBeforeUnmount, ref, watch, nextTick } from 'vue'
import * as pdfjs from 'pdfjs-dist/build/pdf.min.mjs'
// Bundled as text and started from a Blob, so it works whatever MIME type the server gives .mjs files.
import workerSource from 'pdfjs-dist/build/pdf.worker.min.mjs?raw'

const workerUrl = URL.createObjectURL(new Blob([workerSource], { type: 'text/javascript' }))
// One worker per open document: destroying a document then cannot break the next one.
let worker = null
function freshWorker() {
  worker?.destroy()
  worker = new pdfjs.PDFWorker({ port: new Worker(workerUrl, { type: 'module' }) })
  return worker
}

const props = defineProps({ src: String, title: { type: String, default: 'Preview' }, height: { type: String, default: '780px' } })
const pages = ref(0), current = ref(1), zoom = ref(1), loading = ref(false), error = ref('')
const canvases = {}, thumbs = {}, wraps = {}, scroller = ref(null)
let doc = null, token = 0

async function load() {
  const my = ++token
  error.value = ''; loading.value = true; pages.value = 0
  try {
    // Fetch with the user's session, so private files render here instead of downloading.
    const res = await fetch(props.src, { credentials: 'same-origin' })
    if (!res.ok) throw new Error(`Could not load the PDF (${res.status})`)
    const data = new Uint8Array(await res.arrayBuffer())
    if (doc) await doc.destroy()
    doc = await pdfjs.getDocument({ data, worker: freshWorker() }).promise
    if (my !== token) return
    pages.value = doc.numPages
    await nextTick()
    await renderAll(my)
  } catch (e) { error.value = e.message || String(e) } finally { if (my === token) loading.value = false }
}

async function renderAll(my) {
  const width = (scroller.value?.clientWidth || 800) - 40
  for (let n = 1; n <= pages.value; n++) {
    if (my !== token) return
    const page = await doc.getPage(n)
    const base = page.getViewport({ scale: 1 })
    const scale = Math.min(2.5, (width / base.width) * zoom.value)
    const dpr = window.devicePixelRatio || 1
    draw(page, canvases[n], scale, dpr)
    draw(page, thumbs[n], 90 / base.width, dpr)
  }
}

function draw(page, canvas, scale, dpr) {
  if (!canvas) return
  const vp = page.getViewport({ scale })
  canvas.width = Math.floor(vp.width * dpr); canvas.height = Math.floor(vp.height * dpr)
  canvas.style.width = Math.floor(vp.width) + 'px'; canvas.style.height = Math.floor(vp.height) + 'px'
  page.render({ canvasContext: canvas.getContext('2d'), viewport: vp, transform: dpr !== 1 ? [dpr, 0, 0, dpr, 0, 0] : null })
}

function setZoom(d) { zoom.value = Math.min(2, Math.max(0.4, +(zoom.value + d).toFixed(2))); if (doc) renderAll(token) }
function goTo(n) { wraps[n]?.scrollIntoView({ behavior: 'smooth', block: 'start' }) }
function onScroll() {
  const top = scroller.value.scrollTop + 60
  for (let n = 1; n <= pages.value; n++) if (wraps[n] && wraps[n].offsetTop <= top) current.value = n
}

watch(() => props.src, (s) => s && load(), { immediate: true })
onBeforeUnmount(async () => { token++; await doc?.destroy(); worker?.destroy(); worker = null })
</script>
