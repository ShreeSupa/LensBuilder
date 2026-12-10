<template>
  <PageBar>Help</PageBar>
  <div class="flex-1 overflow-auto p-5">
    <div class="max-w-3xl space-y-5 text-base text-gray-700">
      <h1 class="text-xl font-semibold text-gray-900">How Lens Builder works</h1>
      <section><h2 class="mb-1 font-semibold text-gray-900">Each month</h2>
        <ol class="list-decimal space-y-1 pl-5"><li>Reports arrive by email from the accounting system. Every attachment is stored, unzipped and filed by property and month. Anything that can't be placed waits in the Inbox.</li>
          <li>Open a property and write the month's summary on the Summary tab. Open items, insurance and occupants carry over; add dated updates. Submit it for review, then approve it.</li>
          <li>When every report in the package is in and the summary is approved, the report builds itself: cover, contents, summary and the received reports, with Excel and CSV turned into PDF pages.</li>
          <li>Download it from the Report tab or the Reports page, send it, and mark it sent.</li></ol></section>
      <section><h2 class="mb-1 font-semibold text-gray-900">Setting up a client</h2>
        <ol class="list-decimal space-y-1 pl-5"><li>Settings › Client: name, the addresses reports come from, letterhead and cover text.</li><li>Settings › Properties: import the property list with each property's reports.</li><li>Report types: note where each report comes from and, if needed, which file-name words match it.</li><li>Settings › Summary: sections, tables and labels of the written summary.</li></ol></section>
    </div>
  </div>
</template>
<script setup>import PageBar from '../components/PageBar.vue'</script>
