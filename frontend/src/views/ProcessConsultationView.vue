<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api, type ProcessConsultationResult } from '../api/client'

const question = ref('公路项目省级补助资金使用监督流程是什么？')
const loading = ref(false)
const error = ref('')
const result = ref<ProcessConsultationResult | null>(null)

const examples = [
  '公路项目省级补助资金使用监督流程是什么？',
  '农村公路发展规划编制需要经过哪些节点？',
  '养护工程项目备案需要提交哪些材料？',
  '普通国省道年度建设计划如何上报和审核？',
  '施工许可的办理规则和退回条件是什么？',
  '公路项目省级补助资金绩效管理流程是什么？',
  '高速公路建设项目设计变更有哪些办理步骤？',
]

const sourceLabel = computed(() => result.value?.data_version.source?.source_name || '已发布标准化快照')

async function submit() {
  if (!question.value.trim()) return
  loading.value = true
  error.value = ''
  try {
    result.value = await api.consultProcess(question.value)
    ElMessage.success('业务流程查询完成')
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
      <small>BUSINESS WORKFLOW</small>
      <h1>业务流程问答</h1>
      <p>说明行政办理的已记录流程节点、参与主体、材料线索与办理规则。</p>
    </div>
    <div class="header-stat"><span>当前来源</span><strong>{{ sourceLabel }}</strong><small>{{ result?.data_version.uses_latest_workbook ? '已读取工作区最新处室表' : '使用已发布标准化快照' }}</small></div>
  </section>

  <section class="composer panel">
    <div class="composer-head"><strong>请输入业务事项或流程问题</strong><el-tag type="success">无证据不补写</el-tag></div>
    <el-input v-model="question" type="textarea" :rows="3" maxlength="500" show-word-limit placeholder="例如：养护工程项目备案需要提交哪些材料？" @keyup.ctrl.enter="submit" />
    <div class="example-row"><span>典型问题：</span><button v-for="item in examples" :key="item" @click="ask(item)">{{ item }}</button></div>
    <div class="composer-actions"><el-button type="primary" size="large" :loading="loading" @click="submit">查询业务流程</el-button><span>材料、时限和退回规则仅在来源资料明确时展示。</span></div>
  </section>

  <el-alert v-if="error" :title="error" type="error" show-icon class="block-gap" />

  <template v-if="result">
    <section class="panel block-gap consultation-answer">
      <div class="section-title"><div><small>PROCESS ANSWER</small><h2>流程结论</h2></div><el-tag :type="result.processes.length ? 'success' : 'warning'">{{ result.processes.length ? `${result.processes.length} 个流程` : '未命中' }}</el-tag></div>
      <p>{{ result.answer }}</p>
    </section>

    <section v-for="(process, index) in result.processes" :key="process.process_id" class="panel block-gap process-card">
      <div class="process-head">
        <div><small>PROCESS {{ String(index + 1).padStart(2, '0') }}</small><h2>{{ process.matter_name }}</h2><p>{{ process.owner_org }}<template v-if="process.parent_org"> · {{ process.parent_org }}</template></p></div>
        <div class="process-tags"><el-tag type="success">数字化：{{ process.digitalized || '未标注' }}</el-tag><el-tag v-if="process.nodes.length">{{ process.nodes.length }} 个节点</el-tag></div>
      </div>
      <el-alert v-if="process.review_issue" :title="`待核验：${process.review_issue}`" type="warning" :closable="false" show-icon class="process-alert" />

      <div class="process-detail-grid">
        <div class="process-summary"><h3>流程说明</h3><p>{{ process.summary }}</p></div>
        <div><h3>已明确的材料线索</h3><div v-if="process.materials.length" class="tag-list"><el-tag v-for="item in process.materials" :key="item" type="info">{{ item }}</el-tag></div><p v-else class="muted-text">当前资料未单列材料要求。</p></div>
      </div>

      <h3 class="process-section-title">办理节点</h3>
      <div v-if="process.nodes.length" class="process-nodes">
        <article v-for="node in process.nodes" :key="node.node_id" class="process-node">
          <span class="node-number">{{ node.node_order }}</span>
          <div><div class="node-title"><strong>{{ node.node_name }}</strong><el-tag v-if="node.actor_org || node.actor_role" size="small">{{ node.actor_org || node.actor_role }}</el-tag></div><p v-if="node.input_materials"><b>输入/材料：</b>{{ node.input_materials }}</p><p v-if="node.output_result"><b>输出：</b>{{ node.output_result }}</p><small>证据 {{ node.evidence_id }}</small></div>
        </article>
      </div>
      <el-empty v-else description="当前资料有流程说明，但未能拆分出结构化节点。" />

      <div class="process-rules"><h3>办理规则与依据</h3><el-collapse v-if="process.rules.length"><el-collapse-item v-for="(rule, ruleIndex) in process.rules" :key="rule" :title="`依据 ${ruleIndex + 1}`"><p class="evidence-text">{{ rule }}</p></el-collapse-item></el-collapse><p v-else class="muted-text">当前资料未明确可拆分的办理规则。</p></div>
    </section>

    <section class="panel block-gap">
      <div class="section-title"><div><small>SOURCE EVIDENCE</small><h2>来源依据</h2></div><el-tag>{{ result.source_evidence.length }} 条</el-tag></div>
      <el-collapse><el-collapse-item v-for="item in result.source_evidence" :key="item.evidence_id" :title="`${item.source_name || '标准化快照'} · ${item.page_or_sheet || ''} · 第 ${item.row_number || '—'} 行`"><p class="evidence-text">{{ item.chunk_text }}</p></el-collapse-item></el-collapse>
      <el-alert v-for="item in result.limitations" :key="item" :title="item" type="warning" :closable="false" show-icon class="boundary-alert" />
    </section>
  </template>
</template>
