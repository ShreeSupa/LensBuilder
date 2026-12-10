<template>
  <header class="flex h-12 shrink-0 items-center justify-between gap-3 border-b border-gray-200 px-5">
    <div class="flex min-w-0 items-center gap-1.5 truncate text-lg"><slot /></div>
    <div class="flex shrink-0 items-center gap-2"><slot name="actions" /></div>
  </header>
</template>
