<script setup lang="ts">
import { DataAnalysis, Connection, Files, MagicStick } from '@element-plus/icons-vue'
</script>

<template>
  <el-container class="app-shell">
    <el-aside width="230px" class="side-nav">
      <div class="brand">
        <span class="brand-mark">路</span>
        <div><strong>公路数据 Agent</strong><small>证据约束 · 元数据服务</small></div>
      </div>
      <el-menu router :default-active="$route.path" class="nav-menu">
        <el-menu-item index="/"><el-icon><MagicStick /></el-icon><span>Agent 工作台</span></el-menu-item>
        <el-menu-item index="/graph"><el-icon><Connection /></el-icon><span>证据链图谱</span></el-menu-item>
        <el-menu-item index="/mappings"><el-icon><DataAnalysis /></el-icon><span>语义映射审核</span></el-menu-item>
        <el-menu-item index="/imports"><el-icon><Files /></el-icon><span>数据导入管理</span></el-menu-item>
      </el-menu>
      <div class="boundary-note">
        <strong>当前能力边界</strong>
        <p>只发现元数据、流程与关系，不生成真实金额、进度、排名、风险或绩效结论。</p>
      </div>
    </el-aside>
    <el-main class="page-main"><router-view /></el-main>
  </el-container>
</template>
