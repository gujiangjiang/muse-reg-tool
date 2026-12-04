<script setup>
import { copyText } from '@/utils/clipboard'
const visible = defineModel('visible', { type: Boolean, default: false })
const props = defineProps({
  text: { type: String, default: '' }, count: { type: Number, default: 0 },
  filename: { type: String, default: '' }, label: { type: String, default: '' },
  emails: { type: Array, default: () => [] }, deleting: { type: Boolean, default: false },
})
const emit = defineEmits(['download', 'download-and-delete'])
</script>

<template>
  <el-dialog v-model="visible" width="720px" top="8vh">
    <template #header>
      <div style="display: flex; align-items: center; gap: 12px">
        <span style="font-weight: 600">导出 · {{ label }}</span>
        <el-tag size="small" type="info">共 {{ count }} 个账号</el-tag>
      </div>
    </template>
    <el-input :model-value="text" type="textarea" :rows="14" readonly class="mono" />
    <template #footer>
      <el-button @click="copyText(text)"><el-icon><CopyDocument /></el-icon>复制全部</el-button>
      <el-button type="primary" @click="emit('download')"><el-icon><Download /></el-icon>下载 {{ filename }}</el-button>
      <el-button type="danger" plain :loading="deleting" :disabled="!emails.length" @click="emit('download-and-delete')">
        <el-icon><Delete /></el-icon>下载并删除这 {{ emails.length }} 个号
      </el-button>
    </template>
  </el-dialog>
</template>
