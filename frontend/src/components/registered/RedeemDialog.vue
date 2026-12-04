<script setup>
const visible = defineModel('visible', { type: Boolean, default: false })
defineProps({
  emails: { type: Array, default: () => [] }, mode: { type: String, default: 'pool' },
  code: { type: String, default: '' }, autoPool: { type: Boolean, default: true },
  remainingUses: { type: Number, default: 0 }, saving: { type: Boolean, default: false },
})
const emit = defineEmits(['update:mode', 'update:code', 'update:autoPool', 'submit'])
</script>

<template>
  <el-dialog v-model="visible" title="补兑 Muse 邀请码" width="520px" top="12vh">
    <p class="hint" style="margin-bottom: 14px">
      将对选中的 <b>{{ emails.length }}</b> 个账号自动执行：<code>wake_vm</code>（必调，防止误判 invalid）→ <code>stateful-sharing</code> → <code>redeem</code> → 提取本账号专属邀请码。
    </p>
    <el-form label-position="top">
      <el-form-item label="兑换来源">
        <el-radio-group :model-value="mode" @update:model-value="emit('update:mode', $event)">
          <el-radio value="pool">从邀请码池取码（余 {{ remainingUses }} 次）</el-radio>
          <el-radio value="single">手动指定邀请码</el-radio>
        </el-radio-group>
      </el-form-item>
      <el-form-item v-if="mode === 'single'" label="邀请码">
        <el-input :model-value="code" class="mono" placeholder="输入有效 Muse 邀请码" @update:model-value="emit('update:code', $event)" />
      </el-form-item>
      <el-form-item>
        <el-checkbox :model-value="autoPool" @update:model-value="emit('update:autoPool', $event)">兑换后产出的自有邀请码自动加入邀请码池</el-checkbox>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="visible = false">取消</el-button>
      <el-button type="primary" :loading="saving" @click="emit('submit')">立即兑换</el-button>
    </template>
  </el-dialog>
</template>
