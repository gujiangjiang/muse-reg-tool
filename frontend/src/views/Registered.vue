<script setup>
import { storeToRefs } from 'pinia'
import { useConfirm } from '@/composables/useConfirm'
import { copyText, fmtTime } from '@/api/request'
import { useFormStore } from '@/stores/form'
import { useProxyStore } from '@/stores/proxy'
import { useStatsStore } from '@/stores/stats'
import { useRuntimeStore } from '@/stores/runtime'
import StatusDot from '@/components/StatusDot.vue'
import CredentialDialog from '@/components/registered/CredentialDialog.vue'
import ExportDialog from '@/components/registered/ExportDialog.vue'
import RedeemDialog from '@/components/registered/RedeemDialog.vue'
import { useCredentials } from '@/composables/useCredentials'
import { useLiveCheck } from '@/features/registered/useLiveCheck'
import { useRedemption } from '@/features/registered/useRedemption'
import { useExport } from '@/features/registered/useExport'
import { REGISTERED_PAGE_SIZE as PAGE_SIZE, useRegisteredList } from '@/features/registered/useRegisteredList'
import ProxySelect from '@/components/ProxySelect.vue'

const { form } = storeToRefs(useFormStore())
const { list: proxyList } = storeToRefs(useProxyStore())
const statsStore = useStatsStore()
const { invites } = storeToRefs(statsStore)
const runtime = useRuntimeStore()
const { dataVersion } = storeToRefs(runtime)

const confirm = useConfirm({ customClass: 'confirm-multiline' })
const { rows, total, summary, page, filter, selected, loading, load, deleteOne, deleteSelected, deleteAll } =
  useRegisteredList({ dataVersion, confirm, statsStore })

const REG_STATUS = {
  redeemed: { type: 'success', text: '已兑换' },
  activated: { type: 'primary', text: '已激活' },
  registered_pending_redemption: { type: 'warning', text: '待兑码' },
  registered_waitlist: { type: 'danger', text: '地区受限' },
  registered_unactivated: { type: 'info', text: '未引导' },
}

const LIVE_TYPE = {
  live: 'success',
  forbidden: 'warning',
  token_invalid: 'danger',
  error: 'danger',
}

function liveOf(row) { return row.live_check || null }

const { checking, result: checkResult, check: doCheck } = useLiveCheck({ rows, selected, form, statsStore })
const {
  visible: redeemVisible, saving: redeemSaving, emails: redeemEmails,
  mode: redeemMode, code: redeemCode, autoPool: redeemAutoPool, open: openRedeem, submit: submitRedeem,
} = useRedemption({ form, invites, statsStore, load })
const {
  formats: exportFormats, exporting, visible: exportVisible, text: exportText,
  count: exportCount, filename: exportFilename, label: exportLabel,
  emails: exportedEmails, deleting: deletingExported, buttonText: exportBtnText,
  loadFormats: loadExportFormats, run: doExport, download: downloadExport,
  downloadAndDelete,
} = useExport({ selected, confirm, statsStore, runtime, load })
const {
  visible: credVisible, email: credEmail, data: credData,
  view: viewCred, copyField: copyCell,
} = useCredentials()

function openRedeemOne(row) { openRedeem([row.email]) }
function openRedeemSelected() { openRedeem(selected.value.map(row => row.email)) }

</script>

<template>
  <div class="page">
    <el-card shadow="never">
      <template #header>
        <div style="display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px">
          <span class="section-title" style="margin: 0">Muse 注册结果</span>
          <el-space wrap>
            <el-tag size="small" type="success" effect="plain">已兑换 {{ summary.redeemed }}</el-tag>
            <el-tag size="small" type="primary" effect="plain">已激活 {{ summary.activated }}</el-tag>
            <el-tag size="small" type="warning" effect="plain">地区受限 {{ summary.waitlist }}</el-tag>
            <el-tag size="small" type="info" effect="plain">自有码 {{ summary.own_codes }}</el-tag>
          </el-space>
        </div>
      </template>

      <el-space wrap style="margin-bottom: 12px">
        <el-button @click="load(false)"><el-icon><Refresh /></el-icon>刷新</el-button>
        <el-select v-model="filter" style="width: 150px" @change="load(true)">
          <el-option label="全部账号" value="all" />
          <el-option label="已兑换全权" value="redeemed" />
          <el-option label="有自有邀请码" value="has_own_code" />
          <el-option label="已激活(未兑码)" value="activated" />
          <el-option label="地区受限(waitlist)" value="waitlist" />
          <el-option label="未测活" value="unchecked" />
          <el-option label="测活正常(200)" value="live" />
          <el-option label="无权限/失效" value="token_invalid" />
        </el-select>

        <ProxySelect
          v-model="form.proxy" :options="proxyList" placeholder="测活/补兑代理（推荐JP）"
          style="width: 230px"
        />

        <el-button :loading="checking" @click="doCheck('unchecked')">测活未测</el-button>
        <el-button :loading="checking" @click="doCheck('all')">测活本页</el-button>
        <el-button :loading="checking" :disabled="!selected.length" @click="doCheck('selected')">
          测活选中 ({{ selected.length }})
        </el-button>

        <el-button type="success" plain :disabled="!selected.length" @click="openRedeemSelected">
          补兑邀请码 ({{ selected.length }})
        </el-button>

        <el-divider direction="vertical" />

        <el-dropdown trigger="click" @command="doExport" @visible-change="(v) => v && loadExportFormats()">
          <el-button :loading="exporting" type="primary" plain>
            <el-icon><Download /></el-icon>{{ exportBtnText }}
            <el-icon class="el-icon--right"><ArrowDown /></el-icon>
          </el-button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item v-for="f in exportFormats" :key="f.id" :command="f" :divided="f.mode === 'download'">
                {{ f.label }}
                <span v-if="f.note" class="hint" style="margin-left: 6px">{{ f.note }}</span>
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>

        <el-button type="danger" plain :disabled="!selected.length" @click="deleteSelected">
          删除选中 ({{ selected.length }})
        </el-button>
        <el-button type="danger" plain @click="deleteAll">清空全部</el-button>
        <span class="hint">{{ checkResult }}</span>
      </el-space>

      <el-skeleton v-if="loading && !rows.length" :rows="6" animated style="padding: 8px 0" />
      <el-table
        v-else
        v-loading="loading" :data="rows" size="small" stripe
        @selection-change="(v) => (selected = v)"
      >
        <el-table-column type="selection" width="42" />
        <el-table-column prop="email" label="邮箱" min-width="195" show-overflow-tooltip />
        <el-table-column label="注册状态" width="110">
          <template #default="{ row }">
            <StatusDot
              :type="(REG_STATUS[row.status] || {}).type || 'info'"
              :text="(REG_STATUS[row.status] || {}).text || row.status || '未知'"
            />
          </template>
        </el-table-column>
        <el-table-column label="自有邀请码" min-width="155">
          <template #default="{ row }">
            <el-button
              v-if="row.own_code" size="small" text type="success"
              class="cell-copy mono" @click="copyText(row.own_code)"
            >
              {{ row.own_code }}<el-icon class="ico"><CopyDocument /></el-icon>
            </el-button>
            <span v-else class="hint">—</span>
          </template>
        </el-table-column>
        <el-table-column label="Hatch测活" width="125">
          <template #default="{ row }">
            <StatusDot
              v-if="liveOf(row)"
              :type="LIVE_TYPE[liveOf(row).status] || 'info'"
              :text="liveOf(row).label"
            />
            <span v-else class="hint">—</span>
          </template>
        </el-table-column>
        <el-table-column label="Account ID" min-width="145" show-overflow-tooltip>
          <template #default="{ row }">
            <span v-if="row.account_id" class="mono" style="font-size: 12px">{{ row.account_id }}</span>
            <span v-else class="hint">—</span>
          </template>
        </el-table-column>
        <el-table-column label="hatch_sess" width="105" align="center">
          <template #default="{ row }">
            <el-button v-if="row.st_len > 0" size="small" text type="primary" @click="copyCell(row.email, 'session_token')">
              <el-icon><CopyDocument /></el-icon>{{ row.st_len }}
            </el-button>
            <span v-else class="hint">—</span>
          </template>
        </el-table-column>
        <el-table-column prop="ip" label="出口 IP" width="130" show-overflow-tooltip>
          <template #default="{ row }">
            <span v-if="row.ip" class="mono" style="font-size: 12px">{{ row.ip }}</span>
            <span v-else class="hint">—</span>
          </template>
        </el-table-column>
        <el-table-column label="时间" width="155">
          <template #default="{ row }">{{ fmtTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="190" fixed="right">
          <template #default="{ row }">
            <el-button size="small" text @click="viewCred(row.email)">查看凭证</el-button>
            <el-button
              v-if="row.status !== 'redeemed' && row.st_len > 0"
              size="small" text type="success" @click="openRedeemOne(row)"
            >补兑</el-button>
            <el-button size="small" text type="danger" @click="deleteOne(row.email)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无 Muse 注册结果，去「单次注册」或「全自动批量」开始" :image-size="70" />
        </template>
      </el-table>

      <div style="display: flex; justify-content: center; margin-top: 14px">
        <el-pagination
          v-model:current-page="page" :page-size="PAGE_SIZE" :total="total"
          layout="prev, pager, next, total" background
        />
      </div>

      <ExportDialog
        v-model:visible="exportVisible" :text="exportText" :count="exportCount"
        :filename="exportFilename" :label="exportLabel" :emails="exportedEmails"
        :deleting="deletingExported" @download="downloadExport" @download-and-delete="downloadAndDelete"
      />
      <CredentialDialog v-model:visible="credVisible" :email="credEmail" :data="credData" />
      <RedeemDialog
        v-model:visible="redeemVisible" v-model:mode="redeemMode" v-model:code="redeemCode"
        v-model:auto-pool="redeemAutoPool" :emails="redeemEmails"
        :remaining-uses="invites.remaining_uses" :saving="redeemSaving" @submit="submitRedeem"
      />
    </el-card>
  </div>
</template>

<style scoped>
:deep(.el-button.cell-copy.el-button--small) {
  padding: 0 6px 0 0;
  height: 20px;
  font-size: 12px;
}
:deep(.cell-copy .ico) {
  margin-left: 5px;
  opacity: 0;
  transition: opacity 0.12s;
}
:deep(.cell-copy:hover .ico) { opacity: 0.65; }
</style>

<style>
.confirm-multiline .el-message-box__message { white-space: pre-line; }
</style>
