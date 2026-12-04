import { defineStore } from 'pinia'
import { ref, watch } from 'vue'
import { readStored, writeStored } from '../utils/storage.js'

const KEY = 'dango_theme_dark'

export const useThemeStore = defineStore('theme', () => {
  const dark = ref(readStored(KEY) === '1')

  function apply() {
    document.documentElement.classList.toggle('dark', dark.value)
  }
  function toggle() {
    dark.value = !dark.value
  }

  watch(dark, (v) => {
    writeStored(KEY, v ? '1' : '0')
    apply()
  }, { immediate: true })

  return { dark, toggle, apply }
})
