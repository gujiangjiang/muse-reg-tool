<script setup>
import { computed } from 'vue'
import { storeToRefs } from 'pinia'
import { useRouter } from 'vue-router'
import { useStatsStore } from '@/stores/stats'
import { useRuntimeStore } from '@/stores/runtime'
import StatusDot from '@/components/StatusDot.vue'
import { ArrowRight } from '@element-plus/icons-vue'

const router = useRouter()
const { stats, invites, registered } = storeToRefs(useStatsStore())
const { autoStatus } = storeToRefs(useRuntimeStore())

const cards = computed(() => [
  { label: '可用邮箱', value: stats.value.available, tone: 'success', icon: 'Message', to: '/pool' },
  { label: '进行中邮箱', value: stats.value.in_use, tone: 'warning', icon: 'Loading', to: '/pool' },
  { label: '注册账号', value: registered.value.total, tone: 'primary', icon: 'CircleCheck', to: '/registered' },
  { label: '已兑换账号', value: registered.value.redeemed, tone: 'primary', icon: 'Select', to: '/registered' },
  { label: '已获取邀请码', value: registered.value.own_codes, tone: 'success', icon: 'Ticket', to: '/registered' },
  { label: '可兑换次数', value: invites.value.remaining_uses, tone: 'warning', icon: 'Present', to: '/invites' },
])
const setupSteps = [
  { title: '准备邮箱', description: '批量导入 iCloud 或 Hotmail / Outlook，选择收码来源。', icon: 'Message', to: '/import', help: 'icloud' },
  { title: '配置代理', description: '保存代理列表，检查格式、连通性和出口 IP。', icon: 'Connection', to: '/proxy', help: 'proxy' },
  { title: '启动任务', description: '先用一条任务检查配置，再按需开始批量运行。', icon: 'VideoPlay', to: '/register', help: 'verification' },
]

const autoStateLabel = computed(() => ({
  stopped: '未运行', running: '运行中', paused: '已暂停',
}[autoStatus.value.state] || autoStatus.value.state))
const autoStateType = computed(() => ({
  stopped: 'info', running: 'success', paused: 'warning',
}[autoStatus.value.state] || 'info'))
</script>

<template>
  <div class="page">
    <header class="page-heading">
      <div><p class="page-eyebrow">工作台</p><h1>一览任务与账号状态</h1><p class="page-subtitle">准备邮箱和代理，从这里开始管理你的注册任务。</p></div>
      <div class="heading-actions"><el-button @click="router.push('/help')">使用帮助</el-button><el-button type="primary" @click="router.push('/register')"><el-icon><VideoPlay /></el-icon>开始单次注册</el-button></div>
    </header>

    <div class="dashboard-stats">
      <router-link v-for="card in cards" :key="card.label" :to="card.to" class="metric-card" :class="`metric-${card.tone}`">
        <div class="metric-top"><span>{{ card.label }}</span><el-icon><component :is="card.icon" /></el-icon></div>
        <strong>{{ card.value }}</strong><span class="metric-link">查看详情<el-icon><ArrowRight /></el-icon></span>
      </router-link>
    </div>

    <section class="setup-section">
      <div class="section-heading"><h2>开始前的三步准备</h2><router-link to="/help">查看全部指南<el-icon><ArrowRight /></el-icon></router-link></div>
      <div class="setup-grid">
        <article v-for="(step, index) in setupSteps" :key="step.to" class="setup-card">
          <div class="setup-top"><span class="setup-number">0{{ index + 1 }}</span><el-icon :size="20"><component :is="step.icon" /></el-icon></div>
          <h3>{{ step.title }}</h3><p>{{ step.description }}</p>
          <div class="setup-actions"><router-link :to="step.to">前往配置<el-icon><ArrowRight /></el-icon></router-link><router-link :to="{ path: '/help', query: { topic: step.help } }">操作说明</router-link></div>
        </article>
      </div>
    </section>

    <el-row :gutter="16">
      <el-col :lg="14" style="margin-bottom: 16px">
        <el-card shadow="never">
          <template #header><span class="section-title" style="margin: 0">全自动批量调度状态</span></template>
          <el-descriptions :column="3" border size="small">
            <el-descriptions-item label="状态"><StatusDot :type="autoStateType" :text="autoStateLabel" /></el-descriptions-item>
            <el-descriptions-item label="并发 Worker">{{ autoStatus.concurrency || 1 }}</el-descriptions-item>
            <el-descriptions-item label="换 IP 次数">{{ autoStatus.ip_switches || 0 }}</el-descriptions-item>
            <el-descriptions-item label="成功">
              <b style="color: var(--el-color-success)">{{ autoStatus.registered_ok || 0 }}</b>
            </el-descriptions-item>
            <el-descriptions-item label="地区受限">
              <b style="color: var(--el-color-warning)">{{ autoStatus.registered_waitlist || 0 }}</b>
            </el-descriptions-item>
            <el-descriptions-item label="失败">
              <b style="color: var(--el-color-danger)">{{ autoStatus.registered_fail || 0 }}</b>
            </el-descriptions-item>
          </el-descriptions>
          <div style="margin-top: 12px; display: flex; gap: 8px; flex-wrap: wrap">
            <el-button type="primary" @click="router.push('/auto')">前往全自动批量</el-button>
            <el-button @click="router.push('/register')">单次注册调试</el-button>
          </div>
        </el-card>
      </el-col>

      <el-col :lg="10" style="margin-bottom: 16px">
        <el-card shadow="never">
          <template #header><span class="section-title" style="margin: 0">结果与常用操作</span></template>
          <el-space wrap>
            <el-button type="primary" plain @click="router.push('/invites')"><el-icon><Ticket /></el-icon>管理邀请码池</el-button>
            <el-button @click="router.push('/registered')"><el-icon><CircleCheck /></el-icon>查看凭证与导出</el-button>
            <el-button @click="router.push('/runs')"><el-icon><Document /></el-icon>查看运行记录</el-button>
          </el-space>
          <div class="hint" style="margin-top: 14px; line-height: 1.7">
            任务异常时，先在运行记录中查看具体阶段与原因。已保存的账号可在注册结果中继续检测、补兑或导出。
          </div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<style scoped>
.heading-actions { display: flex; margin-top: 12px; flex-shrink: 0; }
.heading-actions .el-icon { margin-right: 6px; }
.dashboard-stats { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 14px; margin-bottom: 28px; }
.metric-card { padding: 18px; border: 1px solid var(--app-border); border-radius: 12px; text-decoration: none; background: var(--el-bg-color); color: var(--app-title); transition: border-color 0.2s; }
.metric-card:hover { border-color: var(--el-color-primary-light-5); }
.metric-top { display: flex; justify-content: space-between; gap: 8px; align-items: center; font-size: 12px; color: var(--el-text-color-secondary); }
.metric-top .el-icon { color: var(--brand); font-size: 17px; }
.metric-success .metric-top .el-icon { color: var(--el-color-success); }
.metric-warning .metric-top .el-icon { color: var(--el-color-warning); }
.metric-card strong { display: block; margin: 17px 0 12px; font-size: 30px; line-height: 1; font-weight: 650; letter-spacing: -1px; }
.metric-link { display: flex; align-items: center; gap: 5px; color: var(--el-text-color-placeholder); font-size: 10px; }
.section-heading { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; gap: 12px; }
.section-heading h2 { margin: 0; font-size: 15px; color: var(--app-title); }
.section-heading a, .setup-actions a { display: inline-flex; align-items: center; gap: 6px; color: var(--brand); font-size: 12px; text-decoration: none; }
.setup-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; margin-bottom: 26px; }
.setup-card { padding: 22px; border: 1px solid var(--app-border); border-radius: 12px; background: var(--el-bg-color); }
.setup-top { display: flex; justify-content: space-between; align-items: center; color: var(--el-text-color-placeholder); }
.setup-number { font-size: 11px; letter-spacing: 1px; color: var(--brand); font-weight: 600; }
.setup-card h3 { margin: 15px 0 9px; font-size: 15px; color: var(--app-title); }
.setup-card p { font-size: 12px; line-height: 1.9; color: var(--el-text-color-secondary); min-height: 46px; margin: 0 0 18px; }
.setup-actions { display: flex; justify-content: space-between; gap: 10px; }
.setup-actions a:last-child { color: var(--el-text-color-secondary); font-size: 11px; }
@media (max-width: 1380px) { .dashboard-stats { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (max-width: 760px) { .dashboard-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; } .metric-card { padding: 16px; } .setup-grid { grid-template-columns: 1fr; gap: 10px; } .setup-card { padding: 18px; } .setup-card p { min-height: 0; } .heading-actions { margin-top: 0; } }
</style>
