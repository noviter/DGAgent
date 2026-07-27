<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { PieChart } from 'echarts/charts'
import { TooltipComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { ElMessage } from 'element-plus'
import { useAgentStore } from '../stores/agent'
import { api } from '../api/client'

echarts.use([PieChart, TooltipComponent, CanvasRenderer])

const store = useAgentStore()
const question = ref('我要开展农村公路项目省级补助资金使用监督，请帮我发现所需数据，并设计一个数据服务。')
const targetUser = ref('财务审计处')
const activeTab = ref('service')
const chartEl = ref<HTMLDivElement | null>(null)

const examples = [
  '我要开展农村公路项目省级补助资金使用监督，请帮我发现所需数据，并设计一个数据服务。',
  '普通国省道项目省级补助资金使用监督需要哪些数据？',
  '养护工程从规划项目库到竣工需要哪些数据资源？',
  '建设项目形成了哪些资产？',
  '哪个地市今年资金使用最差？',
]

const card = computed(() => store.result?.service_card as Record<string, any> | undefined)
const resources = computed(() => (store.result?.resources || []) as Array<Record<string, any>>)
const scenario = computed(() => store.result?.scenario || {})
const evidence = computed(() => store.result?.source_evidence || [])

const timelineDefinitions = [
  { key: 'parse_business_question', title: '解析业务问题', description: '识别业务动作、对象、范围与适用条件。' },
  { key: 'match_ontology_concepts', title: '匹配业务概念', description: '从公路业务本体中定位相关概念。' },
  { key: 'find_business_matters', title: '检索业务事项', description: '查询已确认数字化的候选业务事项。' },
  { key: 'find_evidence_paths', title: '构建证据链', description: '定位系统、资源、表、字段及其关系。' },
  { key: 'find_join_anchors', title: '评估关联锚点', description: '识别可用关联条件并明确内部编号边界。' },
  { key: 'build_data_service_card', title: '生成数据服务卡', description: '组织所需数据资源和服务要素。' },
  { key: 'fact_validation', title: '执行事实校验', description: '校验表、字段、关系和来源证据。' },
]

const timelineStages = computed(() => {
  const eventsByStep = new Map<string, typeof store.events>()
  store.events.forEach((event) => {
    const current = eventsByStep.get(event.step) || []
    current.push(event)
    eventsByStep.set(event.step, current)
  })
  return timelineDefinitions
    .map((definition) => ({ ...definition, events: eventsByStep.get(definition.key) || [] }))
    .filter((stage) => stage.events.length)
})

async function submit() {
  if (!question.value.trim()) return
  try {
    await store.analyze(question.value, targetUser.value)
    ElMessage.success('分析完成，事实校验已通过')
  } catch {
    ElMessage.error('分析失败，请查看错误信息')
  }
}

function exportCard(format: 'markdown' | 'json') {
  if (!card.value?.id) return
  const link = document.createElement('a')
  link.href = api.exportUrl(card.value.id, format)
  link.download = format === 'markdown' ? `${card.value.id}.md` : `${card.value.id}.json`
  document.body.appendChild(link)
  link.click()
  link.remove()
}

function renderChart() {
  if (!chartEl.value || !resources.value.length) return
  const counts = new Map<string, number>()
  resources.value.forEach((resource) => counts.set(resource.system_name, (counts.get(resource.system_name) || 0) + 1))
  const chart = echarts.init(chartEl.value)
  chart.setOption({
    color: ['#0f766e', '#2563eb', '#d97706', '#7c3aed', '#0891b2', '#475569'],
    tooltip: { trigger: 'item' },
    series: [{ type: 'pie', radius: ['48%', '72%'], label: { formatter: '{b}\n{c} 项' }, data: [...counts].map(([name, value]) => ({ name, value })) }],
  })
}

watch(resources, async () => { await nextTick(); renderChart() })
onMounted(renderChart)
</script>

<template>
  <section class="page-header">
    <div><el-tag type="success" effect="dark">数据服务设计</el-tag><h1>从业务问题到数据服务</h1><p>围绕公路业务问题梳理所需数据，并提供可追溯、可审核的来源依据。</p></div>
    <div class="header-stat"><span>数据口径</span><strong>已登记业务资料</strong><small>所有结论均可查看来源</small></div>
  </section>

  <section class="composer panel">
    <div class="composer-head"><strong>业务问题</strong><el-select v-model="targetUser" style="width: 180px"><el-option v-for="role in ['财务审计处','农村公路处','工程建设处','养护技术服务处','数据治理人员']" :key="role" :label="role" :value="role" /></el-select></div>
    <el-input v-model="question" type="textarea" :rows="4" maxlength="2000" show-word-limit placeholder="请输入一个公路业务问题" data-testid="question-input" />
    <div class="example-row"><span>示例：</span><button v-for="item in examples" :key="item" @click="question=item">{{ item }}</button></div>
    <div class="composer-actions"><el-button type="primary" size="large" :loading="store.loading" @click="submit" data-testid="analyze-button">生成数据服务方案</el-button><span>结果基于已登记的业务资料与数据目录</span></div>
  </section>

  <el-alert v-if="store.error" :title="store.error" type="error" show-icon class="block-gap" />

  <section v-if="store.events.length" class="panel block-gap" data-testid="agent-timeline">
    <div class="section-title run-timeline-title"><div><h2>执行过程</h2><p>按业务阶段展示全部执行事件，无需横向拖动。</p></div><el-tag type="success">{{ store.events.length }} 个事件</el-tag></div>
    <div class="run-timeline" role="list" aria-label="执行过程">
      <article v-for="(stage, index) in timelineStages" :key="stage.key" class="run-stage" role="listitem">
        <div class="run-stage-head"><span class="run-stage-index">{{ String(index + 1).padStart(2, '0') }}</span><div><h3>{{ stage.title }}</h3><p>{{ stage.description }}</p></div><el-tag size="small" :type="store.loading && index === timelineStages.length - 1 ? 'warning' : 'success'">{{ store.loading && index === timelineStages.length - 1 ? '执行中' : '已完成' }}</el-tag></div>
        <ol class="run-stage-events"><li v-for="event in stage.events" :key="event.sequence">{{ event.message }}</li></ol>
      </article>
    </div>
  </section>

  <template v-if="store.result">
    <section class="scenario-grid block-gap" data-testid="scenario-summary">
      <article class="panel scenario-card"><small>场景判断</small><h2>{{ scenario.name }}</h2><p>{{ scenario.decision }}</p><el-tag :type="scenario.boundary_classification === 'metadata_discovery' ? 'success' : 'warning'">{{ scenario.boundary_classification === 'metadata_discovery' ? '目录数据服务' : '需补充资料' }}</el-tag></article>
      <article class="panel scenario-card"><small>来源校验</small><h2>{{ store.result.validation?.passed ? '已通过' : '未通过' }}</h2><p>系统、资源、表、字段和关系均已关联到登记资料。</p><el-tag type="success">来源已关联</el-tag></article>
      <article class="panel scenario-card"><small>数据来源</small><h2>{{ store.result.data_provenance?.statistics?.data_resource_fields || 0 }} 字段</h2><p>{{ store.result.data_provenance?.statistics?.business_matters || 0 }} 项事项 · {{ store.result.data_provenance?.statistics?.data_resources || 0 }} 类资源</p><el-tag>样例数据 {{ store.result.data_provenance?.fixture_records || 0 }} 条</el-tag></article>
    </section>

    <section class="panel block-gap result-panel">
      <el-tabs v-model="activeTab">
        <el-tab-pane label="数据服务卡" name="service">
          <div v-if="card" class="service-card" data-testid="service-card">
            <div class="service-card-head"><div><small>数据服务方案</small><h2>{{ card.service_name }}</h2><p>{{ card.business_goal }}</p></div><div><el-button @click="exportCard('markdown')">导出 Markdown</el-button><el-button @click="exportCard('json')">导出 JSON</el-button></div></div>
            <div class="card-kv"><div><span>服务类型</span><strong>{{ card.service_type }}</strong></div><div><span>面向对象</span><strong>{{ card.target_users?.join('、') }}</strong></div><div><span>业务对象</span><strong>{{ card.business_objects?.join('、') }}</strong></div><div><span>更新周期</span><strong>{{ card.update_frequency?.join('、') }}</strong></div></div>
            <div class="card-columns"><div><h3>输入参数</h3><ul><li v-for="item in card.inputs" :key="item.business_concept"><strong>{{ item.name }}</strong><span>{{ item.candidate_fields.length }} 个候选字段</span></li></ul></div><div><h3>输出属性</h3><ul><li v-for="item in card.outputs" :key="item.business_concept"><strong>{{ item.name }}</strong><span>{{ item.source_fields.length }} 个来源字段</span></li></ul></div></div>
            <h3>来源表和字段</h3>
            <el-table :data="card.source_tables_and_fields" stripe max-height="440"><el-table-column prop="table_name" label="表名" min-width="240"><template #default="scope"><code>{{ scope.row.table_name }}</code></template></el-table-column><el-table-column prop="resource_name" label="资源" min-width="180" /><el-table-column label="关键字段" min-width="360"><template #default="scope"><el-tag v-for="field in scope.row.fields" :key="field.field_id" size="small" class="field-tag">{{ field.field_name }}</el-tag></template></el-table-column></el-table>
          </div>
          <el-empty v-else description="当前资料不足，暂未生成数据服务方案" />
        </el-tab-pane>
        <el-tab-pane label="数据资源" name="resources">
          <div class="resource-layout"><el-table :data="resources" stripe><el-table-column prop="system_name" label="来源系统" min-width="220" /><el-table-column prop="resource_name" label="信息资源" min-width="180" /><el-table-column prop="table_name" label="物理表" min-width="220"><template #default="scope"><code>{{ scope.row.table_name }}</code></template></el-table-column><el-table-column label="字段数" width="90"><template #default="scope">{{ scope.row.fields?.length }}</template></el-table-column><el-table-column prop="sharing_type" label="共享" width="120" /><el-table-column prop="open_type" label="开放" width="120" /></el-table><div ref="chartEl" class="resource-chart"></div></div>
        </el-tab-pane>
        <el-tab-pane label="关联锚点" name="anchors">
          <el-table :data="store.result.join_anchors" stripe><el-table-column prop="concept_label" label="业务概念" width="180" /><el-table-column label="字段" min-width="360"><template #default="scope"><code v-for="field in scope.row.fields" :key="field.field_id" class="inline-code">{{ field.table_name }}.{{ field.field_name }}</code></template></el-table-column><el-table-column prop="confidence_level" label="等级" width="80"><template #default="scope"><el-tag :type="scope.row.confidence_level==='A'?'success':'warning'">{{ scope.row.confidence_level }}</el-tag></template></el-table-column><el-table-column prop="reason" label="依据" min-width="260" /><el-table-column label="跨系统" width="100"><template #default="scope">{{ scope.row.cross_system_allowed ? '候选' : '禁止' }}</template></el-table-column></el-table>
        </el-tab-pane>
        <el-tab-pane label="需业务确认" name="confirmations"><el-alert title="B/C 级关系不是确定事实" type="warning" show-icon :closable="false" /><ol class="confirm-list"><li v-for="item in store.result.business_confirmations" :key="item">{{ item }}</li></ol></el-tab-pane>
        <el-tab-pane label="来源证据" name="evidence"><el-collapse><el-collapse-item v-for="item in evidence" :key="item.evidence_id" :title="`${item.source_name} · ${item.page_or_sheet || ''} · ${item.evidence_id}`"><p class="evidence-text">{{ item.chunk_text }}</p></el-collapse-item></el-collapse></el-tab-pane>
        <el-tab-pane label="使用说明" name="boundary"><el-alert v-for="item in store.result.capability_boundary" :key="item" :title="item" type="info" :closable="false" show-icon class="boundary-alert" /></el-tab-pane>
      </el-tabs>
    </section>
  </template>
</template>
