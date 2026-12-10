import { reactive } from 'vue'
import { call } from 'frappe-ui'

function lastMonth() {
  const d = new Date(); d.setDate(1); d.setMonth(d.getMonth() - 1)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-01`
}
const saved = (k, v) => { try { return localStorage.getItem(k) || v } catch { return v } }

export const store = reactive({
  boot: null,
  client: saved('lens.client', ''),
  period: saved('lens.period', lastMonth()),
  mini: saved('lens.mini', '') === '1',
  toast: '',
})

export function remember(k, v) { try { localStorage.setItem('lens.' + k, v) } catch {} }

export async function loadBoot() {
  store.boot = await call('lens_builder.api.boot')
  const ids = store.boot.clients.map((c) => c.name)
  if (!ids.includes(store.client)) store.client = ids[0] || ''
}

let t
export function toast(msg) { store.toast = msg; clearTimeout(t); t = setTimeout(() => (store.toast = ''), 2600) }

export const monthLabel = (p) => p ? new Date(p.slice(0, 7) + '-15').toLocaleString('en-US', { month: 'long', year: 'numeric' }) : ''

export function monthOptions(n = 15) {
  const out = []; const d = new Date(); d.setDate(1)
  for (let i = 0; i < n; i++) { const v = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-01`; out.push({ label: monthLabel(v), value: v }); d.setMonth(d.getMonth() - 1) }
  return out
}

export const errText = (e) => (e?.messages && e.messages.join(' ')) || e?.message || String(e)
