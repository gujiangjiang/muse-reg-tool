<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { storeToRefs } from 'pinia'
import { useThemeStore } from '@/stores/theme'
import { useStatsStore } from '@/stores/stats'
import { useRuntimeStore } from '@/stores/runtime'
import { Menu, Search } from '@/icons/registry'
import AppIcon from '@/components/AppIcon.vue'
import SidebarNav from '@/components/SidebarNav.vue'

const route = useRoute()
const router = useRouter()
const theme = useThemeStore()
const statsStore = useStatsStore()
const runtime = useRuntimeStore()
const { stats, invites, registered } = storeToRefs(statsStore)
const { banner } = storeToRefs(runtime)

const collapse = ref(false)
const tipDismissed = ref(false)
const isMobile = ref(window.matchMedia('(max-width: 760px)').matches)
const mobileMenuOpen = ref(false)
const content = ref(null)
const crumb = computed(() => [route.meta.group, route.meta.title].filter(Boolean))
const showRegionTip = computed(() => ['/register', '/auto', '/proxy'].includes(route.path))

const menuOptions = computed(() =>
  router.getRoutes()
    .filter((r) => r.meta?.title)
    .map((r) => ({ value: r.path, label: `${r.meta.group} / ${r.meta.title}` })),
)
const search = ref('')
function onSearch(path) {
  if (path) router.push(path)
  search.value = ''
}

const statPills = computed(() => [
  { label: '可用邮箱', value: stats.value.available, type: 'success' },
  { label: '进行中', value: stats.value.in_use, type: 'warning' },
  { label: '已成号', value: registered.value.total, type: 'primary' },
  { label: '可兑余量', value: invites.value.remaining_uses, type: 'info' },
])

let mediaQuery
function onViewportChange(event) {
  isMobile.value = event.matches
  mobileMenuOpen.value = false
}
watch(() => route.fullPath, async () => {
  mobileMenuOpen.value = false
  await nextTick()
  content.value?.$el.scrollTo({ top: 0 })
})

onMounted(() => {
  mediaQuery = window.matchMedia('(max-width: 760px)')
  isMobile.value = mediaQuery.matches
  mediaQuery.addEventListener('change', onViewportChange)
  theme.apply()
  statsStore.startPolling()
  runtime.connectAutoStream()
})

onUnmounted(() => {
  mediaQuery?.removeEventListener('change', onViewportChange)
  statsStore.stopPolling()
  runtime.disconnectStreams()
})
</script>
<template>
  <el-container class="admin">
    <el-aside v-if="!isMobile" :width="collapse ? '72px' : '236px'" class="sidebar">
      <SidebarNav :collapsed="collapse" />
    </el-aside>
    <el-drawer
      v-model="mobileMenuOpen" direction="ltr" size="260px" :with-header="false"
      class="mobile-navigation" aria-label="导航菜单"
    >
      <SidebarNav closeable @navigate="mobileMenuOpen = false" @close="mobileMenuOpen = false" />
    </el-drawer>

    <el-container class="workspace">
      <el-header class="topbar">
        <div class="left">
          <el-button
            text circle :aria-label="isMobile ? '打开导航' : collapse ? '展开侧栏' : '收起侧栏'"
            :aria-expanded="isMobile ? mobileMenuOpen : !collapse"
            @click="isMobile ? mobileMenuOpen = true : collapse = !collapse"
          >
            <el-icon :size="19"><Menu v-if="isMobile" /><Fold v-else-if="!collapse" /><Expand v-else /></el-icon>
          </el-button>
          <el-breadcrumb separator="/">
            <el-breadcrumb-item v-for="c in crumb" :key="c">{{ c }}</el-breadcrumb-item>
          </el-breadcrumb>
        </div>
        <div class="right">
          <el-select
            v-model="search" filterable clearable placeholder="搜索菜单"
            size="small" class="search-box" aria-label="搜索菜单" @change="onSearch"
          >
            <template #prefix><el-icon><Search /></el-icon></template>
            <el-option v-for="o in menuOptions" :key="o.value" :label="o.label" :value="o.value" />
          </el-select>
          <div class="pills">
            <el-tag v-for="p in statPills" :key="p.label" :type="p.type" size="small" effect="plain">
              {{ p.label }} <b>{{ p.value }}</b>
            </el-tag>
          </div>
          <el-tooltip :content="theme.dark ? '浅色模式' : '深色模式'">
            <el-button circle text :aria-label="theme.dark ? '切换浅色模式' : '切换深色模式'" @click="theme.toggle">
              <el-icon :size="18"><Moon v-if="!theme.dark" /><Sunny v-else /></el-icon>
            </el-button>
          </el-tooltip>
        </div>
      </el-header>

      <el-main ref="content" class="content" id="main-content">
        <div v-if="showRegionTip && !tipDismissed" class="tip-banner">
          <div class="tip-content">
            <el-icon :size="16" style="color: #409eff; flex-shrink: 0"><InfoFilled /></el-icon>
            <span>
              <b>地区提示</b>：请使用稳定的目标地区代理。账号是否进入候补（waitlist），以服务端返回结果为准。
            </span>
          </div>
          <el-button text size="small" class="tip-close" aria-label="关闭地区提示" @click="tipDismissed = true">
            <el-icon :size="14"><Close /></el-icon>
          </el-button>
        </div>
        <el-alert
          v-if="banner" :title="banner" type="warning" show-icon
          class="circuit-banner" @close="runtime.dismissBanner"
        >
          <template #icon><AppIcon name="Warning" /></template>
        </el-alert>
        <router-view v-slot="{ Component }">
          <keep-alive>
            <component :is="Component" />
          </keep-alive>
        </router-view>
      </el-main>
    </el-container>
  </el-container>
</template>

<style scoped>
.admin { height: 100vh; height: 100dvh; overflow: hidden; }
.workspace { min-width: 0; }
.sidebar {
  background: var(--app-sidebar-bg);
  border-right: 1px solid var(--app-border);
  display: flex;
  flex-direction: column;
  transition: width 0.2s ease;
  overflow: hidden;
}
.topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: var(--app-header-bg);
  border-bottom: 1px solid var(--app-border);
  padding: 0 24px;
  height: 66px;
  flex-shrink: 0;
}
.topbar .left { display: flex; align-items: center; gap: 14px; min-width: 0; }
.topbar .right { display: flex; align-items: center; gap: 16px; }
.search-box { width: 180px; }
.pills { display: flex; gap: 6px; }
.pills b { color: inherit; }
.content { background: var(--app-content-bg); padding: 26px; min-width: 0; scroll-behavior: smooth; }
.circuit-banner { margin-bottom: 14px; }
.tip-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 14px;
  margin-bottom: 14px;
  border-radius: 6px;
  background: var(--el-color-primary-light-9);
  border: 1px solid var(--el-color-primary-light-7);
  font-size: 13px;
  color: var(--el-text-color-primary);
}
.tip-content {
  display: flex;
  align-items: center;
  gap: 8px;
  line-height: 1.7;
}
.tip-close { flex-shrink: 0; }
@media (max-width: 1200px) {
  .pills { display: none; }
}
@media (max-width: 760px) {
  .pills, .search-box { display: none; }
  .content { padding: 18px 12px; }
  .topbar { height: 58px; padding: 0 12px; }
  .topbar .left { gap: 8px; }
}
</style>
