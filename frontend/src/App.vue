<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { DataAnalysis, Connection, Files, Lock, MagicStick, OfficeBuilding, Operation, Share, SwitchButton } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { api } from './api/client'

const authenticated = ref(Boolean(api.getAuthToken()))
const checkingSession = ref(authenticated.value)
const loginLoading = ref(false)
const loginForm = reactive({
  username: 'demo',
  password: '',
})

onMounted(async () => {
  if (!authenticated.value) return
  try {
    await api.me()
  } catch {
    api.clearAuthToken()
    authenticated.value = false
  } finally {
    checkingSession.value = false
  }
})

async function login() {
  loginLoading.value = true
  try {
    await api.login(loginForm.username, loginForm.password)
    authenticated.value = true
    loginForm.password = ''
    ElMessage.success('登录成功')
  } catch {
    ElMessage.error('账号或密码不正确')
  } finally {
    loginLoading.value = false
  }
}

async function logout() {
  await api.logout()
  authenticated.value = false
}
</script>

<template>
  <div v-if="!authenticated && !checkingSession" class="login-shell">
    <div class="login-panel">
      <div class="login-brand">
        <span class="brand-mark">路</span>
        <div>
          <strong>公路数据 Agent</strong>
          <small>智能体网页登录</small>
        </div>
      </div>
      <el-form class="login-form" @submit.prevent="login">
        <el-form-item>
          <el-input v-model="loginForm.username" size="large" placeholder="账号" autocomplete="username">
            <template #prefix><el-icon><Lock /></el-icon></template>
          </el-input>
        </el-form-item>
        <el-form-item>
          <el-input
            v-model="loginForm.password"
            size="large"
            placeholder="密码"
            type="password"
            autocomplete="current-password"
            show-password
            @keyup.enter="login"
          />
        </el-form-item>
        <el-button type="primary" size="large" :loading="loginLoading" class="login-button" @click="login">
          登录
        </el-button>
      </el-form>
      <p class="login-footnote">提交演示账号由项目负责人单独提供。</p>
    </div>
  </div>
  <div v-else-if="checkingSession" class="session-loading">
    <el-icon><MagicStick /></el-icon>
  </div>
  <el-container v-else class="app-shell">
    <el-aside width="230px" class="side-nav">
      <div class="brand">
        <span class="brand-mark">路</span>
        <div><strong>公路数据 Agent</strong><small>证据约束 · 元数据服务</small></div>
      </div>
      <el-menu router :default-active="$route.path" class="nav-menu">
        <el-menu-item index="/organization"><el-icon><OfficeBuilding /></el-icon><span>处室职能咨询</span></el-menu-item>
        <el-menu-item index="/process"><el-icon><Operation /></el-icon><span>业务流程问答</span></el-menu-item>
        <el-menu-item index="/swimlanes"><el-icon><Share /></el-icon><span>业务泳道图检索</span></el-menu-item>
        <el-menu-item index="/"><el-icon><MagicStick /></el-icon><span>Agent 工作台</span></el-menu-item>
        <el-menu-item index="/graph"><el-icon><Connection /></el-icon><span>证据链图谱</span></el-menu-item>
        <el-menu-item index="/mappings"><el-icon><DataAnalysis /></el-icon><span>语义映射审核</span></el-menu-item>
        <el-menu-item index="/imports"><el-icon><Files /></el-icon><span>数据导入管理</span></el-menu-item>
      </el-menu>
      <div class="boundary-note">
        <strong>当前能力边界</strong>
        <p>只发现元数据、流程与关系，不生成真实金额、进度、排名、风险或绩效结论。</p>
        <el-button class="logout-button" :icon="SwitchButton" size="small" text @click="logout">退出</el-button>
      </div>
    </el-aside>
    <el-main class="page-main"><router-view /></el-main>
  </el-container>
</template>
