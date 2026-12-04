<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowDown, ArrowRight, CopyDocument, Search } from '@element-plus/icons-vue'
import { helpCategories, helpGuides, filterHelpGuides } from '@/content/help'
import { copyText } from '@/api/request'

const route = useRoute()
const router = useRouter()
const query = ref('')
const category = ref('all')
const opened = ref('icloud')
const guides = computed(() => filterHelpGuides(query.value, category.value))
const quickLinks = [
  { id: 'icloud', label: '批量导入 iCloud', detail: '邮箱 + 取件链接', icon: 'Message' },
  { id: 'outlook', label: '导入 Hotmail / Outlook', detail: '微软邮箱四段格式', icon: 'Upload' },
  { id: 'proxy', label: '配置代理池', detail: '格式、保存与使用', icon: 'Connection' },
]

async function showTopic(id) {
  const guide = helpGuides.find(item => item.id === id)
  if (!guide) return
  query.value = ''
  category.value = 'all'
  opened.value = id
  await nextTick()
  document.getElementById(`guide-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

watch(() => route.query.topic, topic => { if (topic) showTopic(topic) }, { immediate: true })

function resetSearch() { query.value = ''; category.value = 'all' }
</script>

<template>
  <div class="page help-page">
    <header class="page-heading">
      <div>
        <p class="page-eyebrow">使用指南</p>
        <h1>需要帮助？从这里开始。</h1>
        <p class="page-subtitle">从邮箱导入到任务结果，按步骤完成配置。</p>
      </div>
      <el-input v-model="query" clearable class="help-search" placeholder="搜索 iCloud、Hotmail、代理…" aria-label="搜索帮助">
        <template #prefix><el-icon><Search /></el-icon></template>
      </el-input>
    </header>

    <div class="quick-guides">
      <button v-for="(link, index) in quickLinks" :key="link.id" class="quick-guide" @click="showTopic(link.id)">
        <span class="quick-icon" :class="`quick-icon-${index}`"><el-icon :size="21"><component :is="link.icon" /></el-icon></span>
        <span class="quick-copy"><strong>{{ link.label }}</strong><span>{{ link.detail }}</span></span>
        <el-icon class="quick-arrow"><ArrowRight /></el-icon>
      </button>
    </div>

    <div class="help-layout">
      <section class="guides-column" aria-label="操作指南">
        <div class="category-tabs" aria-label="帮助分类">
          <button
            v-for="item in helpCategories" :key="item.id" :class="{ selected: category === item.id }"
            :aria-pressed="category === item.id" @click="category = item.id"
          >{{ item.label }}</button>
        </div>
        <p v-if="query.trim()" class="search-summary" role="status">找到 {{ guides.length }} 篇相关指南</p>

        <article v-for="guide in guides" :key="guide.id" :id="`guide-${guide.id}`" class="guide-card">
          <h2 class="guide-heading">
            <button
              class="guide-toggle" :aria-expanded="opened === guide.id || !!query.trim()"
              :aria-controls="`guide-body-${guide.id}`" @click="opened = opened === guide.id ? '' : guide.id"
            >
              <span class="guide-icon"><el-icon :size="19"><component :is="guide.icon" /></el-icon></span>
              <span class="guide-title"><strong>{{ guide.title }}</strong><span>{{ guide.description }}</span></span>
              <el-icon class="guide-chevron" :class="{ expanded: opened === guide.id || query.trim() }"><ArrowDown /></el-icon>
            </button>
          </h2>
          <div v-show="opened === guide.id || query.trim()" :id="`guide-body-${guide.id}`" class="guide-body">
            <ol v-if="guide.steps" class="guide-steps">
              <li v-for="(step, index) in guide.steps" :key="step"><span class="step-number">{{ index + 1 }}</span><p>{{ step }}</p></li>
            </ol>
            <div v-if="guide.sample" class="example-block">
              <div class="example-top"><span>{{ guide.sample.label }}</span><el-button text size="small" @click="copyText(guide.sample.text)"><el-icon><CopyDocument /></el-icon>复制示例</el-button></div>
              <pre tabindex="0" :aria-label="guide.sample.label"><code>{{ guide.sample.text }}</code></pre>
              <p class="example-caption">{{ guide.sample.caption }}</p>
            </div>
            <div v-if="guide.notes" class="guide-notes"><p v-for="note in guide.notes" :key="note">{{ note }}</p></div>
            <div v-if="guide.questions" class="faq-list">
              <section v-for="item in guide.questions" :key="item.title"><h3>{{ item.title }}</h3><p>{{ item.answer }}</p></section>
            </div>
            <div class="guide-actions"><el-button v-for="action in guide.actions" :key="action.to" type="primary" plain size="small" @click="router.push(action.to)">{{ action.label }}<el-icon class="action-arrow"><ArrowRight /></el-icon></el-button></div>
          </div>
        </article>
        <div v-if="!guides.length" class="help-empty">
          <el-empty description="没有找到相关指南，试试其他关键词" :image-size="80"><el-button @click="resetSearch">查看全部指南</el-button></el-empty>
        </div>
      </section>

      <aside class="help-aside">
        <section class="help-side-card start-card">
          <span class="side-card-label">第一次使用</span>
          <h2>先跑通一条任务</h2>
          <p>确认邮箱能收码、代理可连接，再开启批量任务。</p>
          <ol><li>选择来源，导入邮箱</li><li>保存代理，检查网络</li><li>单次验证，再按需批量</li></ol>
          <el-button type="primary" @click="showTopic('quickstart')">查看完整步骤<el-icon class="action-arrow"><ArrowRight /></el-icon></el-button>
        </section>
        <section class="help-side-card">
          <h2>常用入口</h2>
          <router-link v-for="link in [{ to: '/settings/mail', label: '邮箱配置' }, { to: '/import', label: '导入邮箱' }, { to: '/proxy', label: '代理池' }, { to: '/runs', label: '运行记录' }]" :key="link.to" :to="link.to" class="side-link">{{ link.label }}<el-icon><ArrowRight /></el-icon></router-link>
        </section>
        <p class="help-footnote">此帮助随软件提供，离线也能查阅。示例均为占位内容，请替换为自己的邮箱、凭据和代理。</p>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.help-page { max-width: 1440px; margin: 0 auto; }
.help-search { width: 310px; margin-top: 16px; }
.help-search :deep(.el-input__wrapper) { min-height: 40px; border-radius: 9px; }
.quick-guides { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; margin-bottom: 28px; }
.quick-guide { display: flex; align-items: center; gap: 13px; padding: 19px 18px; border: 1px solid var(--app-border); border-radius: 12px; background: var(--el-bg-color); text-align: left; cursor: pointer; transition: border-color 0.2s, transform 0.2s; font: inherit; }
.quick-guide:hover { border-color: var(--el-color-primary-light-5); transform: translateY(-2px); }
.quick-icon { width: 44px; height: 44px; display: grid; place-items: center; flex-shrink: 0; border-radius: 12px; color: var(--brand); background: var(--el-color-primary-light-9); }
.quick-icon-1 { color: var(--el-color-success); background: var(--el-color-success-light-9); }
.quick-icon-2 { color: var(--el-color-warning); background: var(--el-color-warning-light-9); }
.quick-copy { display: flex; flex-direction: column; gap: 7px; min-width: 0; }
.quick-copy strong { font-size: 13px; color: var(--app-title); font-weight: 600; }
.quick-copy > span { font-size: 12px; color: var(--el-text-color-secondary); }
.quick-arrow { margin-left: auto; color: var(--el-text-color-placeholder); flex-shrink: 0; }
.help-layout { display: grid; grid-template-columns: minmax(0, 1fr) 264px; gap: 22px; align-items: start; }
.guides-column { min-width: 0; }
.category-tabs { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 16px; }
.category-tabs button { padding: 9px 12px; border: 0; border-radius: 7px; background: transparent; color: var(--el-text-color-regular); font: inherit; font-size: 12px; cursor: pointer; }
.category-tabs button:hover { background: var(--el-fill-color); }
.category-tabs button.selected { background: var(--app-title); color: var(--el-bg-color); font-weight: 600; }
.search-summary { color: var(--el-text-color-secondary); font-size: 12px; margin: 0 0 14px; }
.guide-card { border: 1px solid var(--app-border); border-radius: 12px; background: var(--el-bg-color); margin-bottom: 12px; scroll-margin-top: 16px; overflow: hidden; }
.guide-heading { margin: 0; }
.guide-toggle { display: flex; align-items: center; width: 100%; gap: 13px; padding: 20px; background: transparent; border: 0; text-align: left; font: inherit; cursor: pointer; color: var(--app-title); }
.guide-icon { display: grid; place-items: center; width: 34px; height: 36px; color: var(--el-text-color-secondary); flex-shrink: 0; }
.guide-title { display: flex; flex-direction: column; gap: 7px; min-width: 0; }
.guide-title strong { font-size: 14px; font-weight: 600; line-height: 1.5; }
.guide-title > span { font-size: 12px; line-height: 1.7; color: var(--el-text-color-secondary); font-weight: 400; }
.guide-chevron { margin-left: auto; color: var(--el-text-color-placeholder); flex-shrink: 0; transition: transform 0.2s; }
.guide-chevron.expanded { transform: rotate(180deg); }
.guide-body { padding: 0 24px 24px; border-top: 1px solid var(--el-border-color-extra-light); }
.guide-steps { list-style: none; padding: 8px 0 0; margin: 8px 0 20px; }
.guide-steps li { display: flex; gap: 12px; align-items: flex-start; margin-bottom: 15px; }
.step-number { display: grid; place-items: center; width: 23px; height: 23px; border-radius: 50%; flex-shrink: 0; color: var(--brand); background: var(--el-color-primary-light-9); font-size: 11px; font-weight: 600; margin-top: 1px; }
.guide-steps p { margin: 0; color: var(--el-text-color-regular); font-size: 13px; line-height: 1.9; }
.example-block { border: 1px solid var(--app-border); border-radius: 9px; margin-bottom: 18px; overflow: hidden; }
.example-top { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 7px 12px; background: var(--el-fill-color-light); color: var(--el-text-color-regular); font-size: 11px; }
.example-top .el-icon { margin-right: 5px; }
.example-block pre { max-width: 100%; margin: 0; padding: 16px 14px; overflow-x: auto; font-size: 12px; line-height: 1.9; color: var(--el-text-color-primary); background: var(--el-fill-color-lighter); }
.example-block code { font-family: ui-monospace, 'SF Mono', Menlo, Consolas, monospace; }
.example-caption { margin: 0; padding: 10px 14px; color: var(--el-text-color-secondary); font-size: 11px; line-height: 1.8; border-top: 1px solid var(--app-border); }
.guide-notes { border-left: 2px solid var(--el-color-primary-light-7); padding-left: 14px; margin-bottom: 18px; }
.guide-notes p { margin: 8px 0; font-size: 12px; color: var(--el-text-color-secondary); line-height: 1.9; }
.guide-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 18px; }
.guide-actions .el-button + .el-button { margin-left: 0; }
.action-arrow { margin-left: 6px; }
.help-aside { padding-top: 49px; }
.help-side-card { padding: 22px; border: 1px solid var(--app-border); border-radius: 12px; background: var(--el-bg-color); margin-bottom: 16px; }
.start-card { background: var(--app-sidebar-bg); }
.side-card-label { font-size: 11px; color: var(--brand); font-weight: 600; }
.help-side-card h2 { font-size: 14px; line-height: 1.6; margin: 10px 0; color: var(--app-title); }
.help-side-card p, .help-side-card li { font-size: 12px; color: var(--el-text-color-secondary); line-height: 1.9; }
.help-side-card ol { padding-left: 18px; margin: 16px 0 20px; }
.help-side-card li { padding: 3px 0 3px 2px; }
.side-link { display: flex; justify-content: space-between; align-items: center; padding: 11px 0; text-decoration: none; color: var(--el-text-color-regular); font-size: 12px; border-bottom: 1px solid var(--el-border-color-extra-light); }
.side-link:last-child { border: 0; }
.side-link:hover { color: var(--brand); }
.help-footnote { padding: 0 6px; font-size: 11px; color: var(--el-text-color-secondary); line-height: 1.9; }
.faq-list section { padding: 17px 0; border-bottom: 1px solid var(--el-border-color-extra-light); }
.faq-list section:last-child { border: 0; }
.faq-list h3 { font-size: 13px; margin: 0 0 8px; color: var(--app-title); }
.faq-list p { margin: 0; color: var(--el-text-color-regular); font-size: 12px; line-height: 1.9; }
@media (max-width: 1120px) { .help-layout { grid-template-columns: minmax(0, 1fr); } .help-aside { display: none; } }
@media (max-width: 760px) {
  .help-search { width: 100%; margin: 0; }
  .quick-guides { grid-template-columns: 1fr; gap: 8px; margin-bottom: 20px; }
  .quick-guide { padding: 14px; }
  .quick-icon { width: 38px; height: 38px; }
  .category-tabs { gap: 2px; }
  .category-tabs button { padding: 9px; }
  .guide-toggle { padding: 16px 12px; gap: 8px; }
  .guide-body { padding: 0 16px 20px; }
  .guide-icon { width: 27px; }
}
</style>
