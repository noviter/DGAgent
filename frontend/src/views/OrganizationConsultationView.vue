<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api, type OrganizationConsultationResult } from '../api/client'

const question = ref('农村公路规划由哪个处室负责？')
const loading = ref(false)
const error = ref('')
const result = ref<OrganizationConsultationResult | null>(null)

const examples = [
  '公路管理处主要负责哪些工作？',
  '农村公路规划由哪个处室负责？',
  '财务审计处和规划处在补助资金中各做什么？',
  '哪些处室负责普通国省道年度计划？',
  '工程建设处的职责边界是什么？',
  '高速公路管理处有哪些职责？',
  '养护技术服务处负责哪些事项？',
]

const sourceLabel = computed(() => result.value?.data_version.source?.source_name || '已发布标准化快照')

async function submit() {
  if (!question.value.trim()) return
  loading.value = true
  error.value = ''
  try {
    result.value = await api.consultOrganization(question.value)
    ElMessage.success('处室职责查询完成')
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason)
  } finally {
    loading.value = false
  }
}

function ask(example: string) {
  question.value = example
  void submit()
}
</script>

<template>
  <section class="page-header">
    <div>
      <small>OFFICE RESPONSIBILITY</small>
      <h1>处室职能咨询</h1>
      <p>查询厅机关及下属单位的职责边界、业务范围与已记录的协同线索。</p>
    </div>
    <div class="header-stat"><span>当前来源</span><strong>{{ sourceLabel }}</strong><small>{{ result?.data_version.uses_latest_workbook ? '已读取工作区最新处室表' : '使用已发布标准化快照' }}</small></div>
  </section>

  <section class="composer panel">
    <div class="composer-head"><strong>请输入处室、职责或业务事项</strong><el-tag type="success">证据约束</el-tag></div>
    <el-input v-model="question" type="textarea" :rows="3" maxlength="500" show-word-limit placeholder="例如：农村公路规划由哪个处室负责？" @keyup.ctrl.enter="submit" />
    <div class="example-row"><span>典型问题：</span><button v-for="item in examples" :key="item" @click="ask(item)">{{ item }}</button></div>
    <div class="composer-actions"><el-button type="primary" size="large" :loading="loading" @click="submit">查询处室职能</el-button><span>仅基于处室梳理表的已记录内容，不推断未登记的协同关系。</span></div>
  </section>

  <el-alert v-if="error" :title="error" type="error" show-icon class="block-gap" />

  <template v-if="result">
    <section class="panel block-gap consultation-answer">
      <div class="section-title"><div><small>CONSULTATION RESULT</small><h2>咨询结论</h2></div><el-tag :type="result.organizations.length ? 'success' : 'warning'">{{ result.organizations.length ? `${result.organizations.length} 个处室` : '未命中' }}</el-tag></div>
      <p>{{ result.answer }}</p>
      <el-alert :title="result.collaboration_note" type="info" :closable="false" show-icon />
    </section>

    <section v-if="result.organizations.length" class="office-grid block-gap">
      <article v-for="org in result.organizations" :key="org.org_id" class="panel office-card">
        <div class="office-card-head"><div><small>{{ org.parent_org || '所属单位待确认' }}</small><h2>{{ org.org_name }}</h2></div><el-tag>{{ org.matter_total }} 项事项</el-tag></div>
        <h3>职责范围</h3>
        <ul><li v-for="item in org.responsibility_clauses" :key="item">{{ item }}</li><li v-if="!org.responsibility_clauses.length">当前表格未填写职责原文。</li></ul>
        <p class="office-card-foot">本次命中 {{ org.matched_matter_count }} 项关联事项 · 证据 {{ org.evidence_id }}</p>
      </article>
    </section>

    <section v-if="result.matched_matters.length" class="panel block-gap">
      <div class="section-title"><div><small>RECORDED MATTERS</small><h2>关联职责事项</h2></div><el-tag>{{ result.matched_matters.length }} 项</el-tag></div>
      <el-table :data="result.matched_matters" stripe max-height="480">
        <el-table-column prop="matter_name" label="事项" min-width="300" />
        <el-table-column prop="function_type" label="职能类型" width="110" />
        <el-table-column prop="digitalized" label="数字化" width="100"><template #default="scope"><el-tag size="small" :type="scope.row.digitalized === '有' ? 'success' : 'info'">{{ scope.row.digitalized || '未标注' }}</el-tag></template></el-table-column>
        <el-table-column prop="related_system_names" label="关联系统" min-width="240"><template #default="scope">{{ scope.row.related_system_names || '资料未标注' }}</template></el-table-column>
        <el-table-column prop="review_issue" label="待核验说明" min-width="240"><template #default="scope">{{ scope.row.review_issue || '—' }}</template></el-table-column>
      </el-table>
    </section>

    <section class="panel block-gap">
      <div class="section-title"><div><small>SOURCE EVIDENCE</small><h2>来源依据</h2></div><el-tag>{{ result.source_evidence.length }} 条</el-tag></div>
      <el-collapse>
        <el-collapse-item v-for="item in result.source_evidence" :key="item.evidence_id" :title="`${item.source_name || '标准化快照'} · ${item.page_or_sheet || ''} · 第 ${item.row_number || '—'} 行`">
          <p class="evidence-text">{{ item.chunk_text }}</p>
        </el-collapse-item>
      </el-collapse>
      <el-alert v-for="item in result.limitations" :key="item" :title="item" type="warning" :closable="false" show-icon class="boundary-alert" />
    </section>
  </template>
</template>
