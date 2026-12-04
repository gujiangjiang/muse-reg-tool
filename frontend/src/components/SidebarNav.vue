<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { APP_NAME } from '@/config/app'
import captainLogo from '@/assets/captain-logo.png'

defineProps({ collapsed: Boolean, closeable: Boolean })
const emit = defineEmits(['navigate', 'close'])
const route = useRoute()
const router = useRouter()
const groupOrder = ['概览', '注册', '数据', '配置']
const groups = computed(() => groupOrder.map(name => ({
  name,
  items: router.getRoutes().filter(r => r.meta.group === name && !r.meta.footer),
})).filter(group => group.items.length))
const supportRoutes = computed(() => router.getRoutes().filter(r => r.meta.footer))
</script>

<template>
  <div class="navigation" :class="{ collapsed }">
    <div class="brand-row">
      <router-link to="/" class="brand" :aria-label="`${APP_NAME} 首页`" @click="emit('navigate')">
        <img :src="captainLogo" alt="" class="brand-logo" />
        <span v-if="!collapsed" class="brand-copy">
          <strong>{{ APP_NAME }}</strong>
          <span>邮箱与账号管理工作台</span>
        </span>
      </router-link>
      <el-button v-if="closeable" text circle aria-label="关闭导航" @click="emit('close')">
        <el-icon><Close /></el-icon>
      </el-button>
    </div>

    <el-scrollbar class="navigation-scroll">
      <el-menu
        :default-active="route.path" router :collapse="collapsed"
        :collapse-transition="false" class="side-menu" aria-label="主导航"
        @select="emit('navigate')"
      >
        <el-menu-item-group v-for="group in groups" :key="group.name" :title="collapsed ? '' : group.name">
          <el-menu-item v-for="item in group.items" :key="item.path" :index="item.path" :aria-label="item.meta.title">
            <el-icon><component :is="item.meta.icon" /></el-icon>
            <template #title>{{ item.meta.title }}</template>
          </el-menu-item>
        </el-menu-item-group>
      </el-menu>
    </el-scrollbar>

    <nav class="support-nav" aria-label="帮助与项目信息">
      <el-tooltip
        v-for="item in supportRoutes" :key="item.path" :content="item.meta.title"
        placement="right" :disabled="!collapsed"
      >
        <router-link
          :to="item.path" class="support-link" :class="{ active: route.path === item.path }"
          :aria-label="item.meta.title" :aria-current="route.path === item.path ? 'page' : undefined"
          @click="emit('navigate')"
        >
          <el-icon :size="18"><component :is="item.meta.icon" /></el-icon>
          <span v-if="!collapsed">{{ item.meta.title }}</span>
          <span v-if="!collapsed && item.name === 'help'" class="support-hint">使用指南</span>
        </router-link>
      </el-tooltip>
    </nav>
  </div>
</template>

<style scoped>
.navigation { height: 100%; display: flex; flex-direction: column; }
.brand-row { display: flex; align-items: center; padding: 22px 18px 18px; flex-shrink: 0; }
.brand { display: flex; align-items: center; gap: 11px; min-width: 0; color: var(--app-title); text-decoration: none; }
.brand-logo { width: 36px; height: 36px; border-radius: 10px; flex-shrink: 0; }
.brand-copy { display: flex; flex-direction: column; gap: 5px; white-space: nowrap; }
.brand-copy strong { font-size: 15px; font-weight: 700; letter-spacing: -0.4px; }
.brand-copy > span { font-size: 11px; color: var(--el-text-color-secondary); letter-spacing: 0.4px; }
.brand-row > .el-button { margin-left: auto; }
.navigation-scroll { flex: 1; min-height: 0; }
.side-menu { width: 100%; border-right: 0; background: transparent; padding: 0 10px 12px; }
.side-menu :deep(.el-menu-item-group__title) { padding: 20px 14px 8px; font-size: 11px; letter-spacing: 1px; color: var(--el-text-color-secondary); }
.side-menu :deep(.el-menu-item) { height: 42px; margin: 3px 0; padding: 0 13px !important; border-radius: 8px; font-size: 13px; }
.side-menu :deep(.el-menu-item .el-icon) { font-size: 18px; margin-right: 10px; }
.side-menu :deep(.el-menu-item.is-active) { color: var(--brand); background: var(--el-color-primary-light-9); font-weight: 600; }
.support-nav { display: flex; flex-direction: column; gap: 4px; flex-shrink: 0; margin: 0 14px; padding: 12px 0 16px; border-top: 1px solid var(--app-border); }
.support-link { display: flex; align-items: center; gap: 12px; min-height: 40px; padding: 0 12px; border-radius: 8px; color: var(--el-text-color-regular); font-size: 13px; text-decoration: none; }
.support-link:hover { background: var(--el-fill-color-light); }
.support-link.active { background: var(--el-color-primary-light-9); color: var(--brand); font-weight: 600; }
.support-hint { margin-left: auto; color: var(--el-text-color-placeholder); font-size: 11px; font-weight: 400; }
.collapsed .brand-row { justify-content: center; padding: 22px 0 18px; }
.collapsed .side-menu { padding: 0 10px 12px; }
.collapsed .side-menu :deep(.el-menu-item-group__title) { padding: 8px 0; }
.collapsed .side-menu :deep(.el-menu-item .el-icon) { margin: 0; }
.collapsed .support-nav { margin: 0 10px; }
.collapsed .support-link { justify-content: center; padding: 0; }
</style>
