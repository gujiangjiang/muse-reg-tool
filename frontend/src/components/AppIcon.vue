<script setup>
import { computed } from 'vue'
import { ICON_PATHS } from '@/icons/paths'

const props = defineProps({ name: { type: String, required: true } })
const paths = computed(() => ICON_PATHS[props.name] || ICON_PATHS.QuestionFilled)
</script>

<template>
  <svg
    class="app-icon" :class="{ 'app-icon-loading': name === 'Loading' }"
    viewBox="0 0 24 24" width="1em" height="1em" fill="none"
    stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"
    aria-hidden="true" focusable="false"
  >
    <path v-for="(path, index) in paths" :key="index" :d="path" />
  </svg>
</template>

<style scoped>
.app-icon { display: block; flex: none; }
.app-icon-loading { animation: app-icon-spin 1.1s linear infinite; }
@keyframes app-icon-spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .app-icon-loading { animation-duration: 3s; } }
</style>
