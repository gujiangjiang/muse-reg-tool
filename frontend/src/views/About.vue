<script setup>
import { useRouter } from 'vue-router'
import { ArrowRight, Link } from '@element-plus/icons-vue'
import { APP_NAME, APP_VERSION, PROJECT_URL } from '@/config/app'
import captainLogo from '@/assets/captain-logo.png'

const router = useRouter()
const features = [
  { icon: 'Message', title: '多种邮箱来源', text: 'iCloud 中转、Hotmail / Outlook、Cloudflare 临时邮箱与手动验证码。' },
  { icon: 'Connection', title: '代理与任务管理', text: '代理池、并发批量任务、实时日志，以及暂停和恢复。' },
  { icon: 'CircleCheck', title: '账号与邀请码', text: '保存注册结果、查看账号状态、管理邀请码并按需导出。' },
]
</script>

<template>
  <div class="page about-page">
    <header class="page-heading">
      <div>
        <p class="page-eyebrow">项目信息</p>
        <h1>关于 {{ APP_NAME }}</h1>
        <p class="page-subtitle">版本、项目地址，以及使用这套工具时需要了解的信息。</p>
      </div>
    </header>

    <section class="about-hero">
      <div class="product-identity">
        <img :src="captainLogo" alt="Muse Reg Tool 标志" class="product-logo" />
        <div>
          <div class="product-title">
            <h2>{{ APP_NAME }}</h2>
            <el-tag effect="plain" round>v{{ APP_VERSION }}</el-tag>
          </div>
          <p>邮箱与账号管理工作台</p>
        </div>
      </div>
      <p class="product-description">面向 muse.ai 的注册流程与账号管理工具。将邮箱、代理、验证码、任务日志和注册结果放在同一处，让配置与日常管理更清楚。</p>
      <div class="product-actions">
        <el-button type="primary" @click="router.push('/help')">查看使用帮助<el-icon><ArrowRight /></el-icon></el-button>
        <el-button tag="a" :href="PROJECT_URL" target="_blank" rel="noopener noreferrer">
          <el-icon><Link /></el-icon>GitHub 项目
        </el-button>
      </div>
    </section>

    <div class="about-features">
      <section v-for="feature in features" :key="feature.title">
        <el-icon :size="22"><component :is="feature.icon" /></el-icon>
        <h3>{{ feature.title }}</h3>
        <p>{{ feature.text }}</p>
      </section>
    </div>

    <div class="about-details">
      <section class="about-card">
        <h2>版本与本地数据</h2>
        <dl>
          <div><dt>当前版本</dt><dd class="mono">{{ APP_VERSION }}</dd></div>
          <div>
            <dt>项目许可证</dt>
            <dd>
              <a :href="`${PROJECT_URL}/blob/main/LICENSE`" target="_blank" rel="noopener noreferrer">
                AGPL-3.0<el-icon><Link /></el-icon>
              </a>
            </dd>
          </div>
          <div><dt>邮箱与注册结果</dt><dd>保存在服务端数据库中</dd></div>
          <div><dt>代理池与界面设置</dt><dd>保存在当前浏览器中</dd></div>
        </dl>
        <p class="detail-note">版本号随软件构建更新。数据库默认在项目 var/ 目录，已有旧数据或自定义路径时以实际配置为准。</p>
        <a class="text-link" :href="`${PROJECT_URL}/blob/main/docs/changelog.md`" target="_blank" rel="noopener noreferrer">
          查看版本变更<el-icon><ArrowRight /></el-icon>
        </a>
      </section>
      <section class="about-card">
        <h2>来源与致谢</h2>
        <p>感谢原始项目与协议实现的贡献者。本项目保留来源说明及原有许可证。</p>
        <a class="credit-link" href="https://github.com/kakawaa/muse-JP-Reg" target="_blank" rel="noopener noreferrer">
          <span><strong>kakawaa / muse-JP-Reg</strong><small>原始代码与项目来源</small></span>
          <el-icon><Link /></el-icon>
        </a>
        <a class="credit-link" href="https://github.com/duwqijlk/muse-protocol" target="_blank" rel="noopener noreferrer">
          <span><strong>duwqijlk / muse-protocol</strong><small>HTTP 协议实现与研究来源</small></span>
          <el-icon><Link /></el-icon>
        </a>
      </section>
    </div>
    <p class="about-note">本项目为独立工具，与 muse.ai 官方无隶属关系。请遵守目标站点的服务条款，仅操作自己有权使用的邮箱和账号。服务端协议及地区策略可能变化，实际结果以站点返回为准。</p>
  </div>
</template>

<style scoped>
.about-page { max-width: 1180px; margin: 0 auto; }
.about-hero { padding: 32px; border-radius: 16px; border: 1px solid var(--app-border); background: var(--el-bg-color); }
.product-identity { display: flex; align-items: center; gap: 18px; }
.product-logo { width: 64px; height: 64px; border-radius: 16px; }
.product-title { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }
.product-title h2 { font-size: 25px; letter-spacing: -0.6px; margin: 0; color: var(--app-title); }
.product-identity p { margin: 9px 0 0; font-size: 13px; color: var(--el-text-color-secondary); }
.product-description { max-width: 700px; font-size: 14px; line-height: 1.9; margin: 24px 0; color: var(--el-text-color-regular); }
.product-actions { display: flex; gap: 10px; flex-wrap: wrap; }
.product-actions .el-button + .el-button { margin: 0; }
.product-actions .el-icon { margin: 0 6px; }
.about-features { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); margin: 24px 0; gap: 16px; }
.about-features section { border: 1px solid var(--app-border); border-radius: 12px; padding: 24px; background: var(--el-bg-color); }
.about-features .el-icon { color: var(--brand); }
.about-features h3 { margin: 15px 0 8px; font-size: 14px; color: var(--app-title); }
.about-features p { font-size: 12px; line-height: 1.9; color: var(--el-text-color-secondary); margin: 0; }
.about-details { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 20px; }
.about-card { padding: 26px; border: 1px solid var(--app-border); border-radius: 12px; background: var(--el-bg-color); }
.about-card h2 { font-size: 15px; margin: 0 0 18px; color: var(--app-title); }
.about-card dl { margin: 0; }
.about-card dl > div { display: flex; justify-content: space-between; gap: 20px; margin-bottom: 17px; font-size: 12px; }
.about-card dt { color: var(--el-text-color-secondary); flex-shrink: 0; }
.about-card dd { color: var(--el-text-color-regular); margin: 0; text-align: right; }
.about-card a { color: var(--brand); text-decoration: none; }
.about-card dd a { display: flex; align-items: center; gap: 5px; }
.about-card p { font-size: 12px; line-height: 1.9; color: var(--el-text-color-secondary); }
.detail-note { padding-top: 12px; border-top: 1px solid var(--el-border-color-extra-light); }
.text-link { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; margin-top: 6px; }
.credit-link { display: flex; align-items: center; justify-content: space-between; padding: 16px 0; border-bottom: 1px solid var(--el-border-color-extra-light); gap: 12px; }
.credit-link:last-child { border: 0; }
.credit-link span { display: flex; flex-direction: column; gap: 8px; }
.credit-link strong { font-size: 12px; font-weight: 500; }
.credit-link small { color: var(--el-text-color-secondary); font-size: 11px; }
.about-note { margin: 24px 4px 10px; font-size: 11px; line-height: 1.9; color: var(--el-text-color-secondary); }
@media (max-width: 760px) { .about-hero, .about-card { padding: 22px; } .product-identity { gap: 12px; } .product-logo { width: 48px; height: 48px; border-radius: 12px; } .product-title h2 { font-size: 20px; } .product-title { gap: 8px; } .about-features, .about-details { grid-template-columns: 1fr; gap: 12px; } .about-features { margin: 16px 0; } .about-features section { padding: 20px; } }
</style>
