<script setup>
const model = defineModel()
defineProps({
  options: { type: Array, default: () => [] },
  placeholder: { type: String, default: '' },
})
</script>

<template>
  <el-select
    v-model="model" filterable clearable allow-create default-first-option
    :reserve-keyword="false" :placeholder="placeholder"
  >
    <el-option v-for="p in options" :key="p" :label="p" :value="p" />
  </el-select>
</template>
