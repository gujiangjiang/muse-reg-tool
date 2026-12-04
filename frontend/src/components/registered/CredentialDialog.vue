<script setup>
import { computed } from 'vue'
import { copyText } from '@/utils/clipboard'

const visible = defineModel('visible', { type: Boolean, default: false })
const props = defineProps({ email: { type: String, default: '' }, data: { type: Object, default: null } })
const CRED_KEYS = [
  'own_code', 'used_invite_code', 'account_id', 'status', 'stage',
  'session_token', 'cookie_header', 'access_token', 'device_id', 'ip', 'relay_url',
]
const rows = computed(() => !props.data ? [] : CRED_KEYS.filter(k => props.data[k])
  .map(key => ({ key, val: String(props.data[key]) })))
function copyAll() { if (props.data) copyText(JSON.stringify(props.data, null, 2)) }
</script>

<template>
  <el-dialog v-model="visible" :title="email" width="760px" top="6vh">
    <template #header>
      <div style="display: flex; align-items: center; gap: 12px">
        <span class="mono" style="font-weight: 600">{{ email }}</span>
        <el-button size="small" @click="copyAll">复制完整 JSON</el-button>
      </div>
    </template>
    <div v-for="r in rows" :key="r.key" style="margin-bottom: 12px">
      <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 4px">
        <span class="mono" style="font-weight: 600; color: var(--brand)">{{ r.key }}</span>
        <el-tag size="small" type="info">len={{ r.val.length }}</el-tag>
        <el-button size="small" @click="copyText(r.val)">复制</el-button>
      </div>
      <el-input :model-value="r.val" :type="r.val.length > 80 ? 'textarea' : 'text'" :rows="2" readonly class="mono" />
    </div>
    <el-empty v-if="!rows.length" description="无凭证字段" />
  </el-dialog>
</template>
