<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api, type SwimlaneDetail, type SwimlaneSearchResult, type SwimlaneSummary } from '../api/client'

const query = ref('')
const loading = ref(false)
const detailLoading = ref(false)
const error = ref('')
const searchResult = ref<SwimlaneSearchResult | null>(null)
const detail = ref<SwimlaneDetail | null>(null)
const selectedId = ref('')

const examples = [
  '农村公路发展规划编制',
  '省级补助资金使用监督',
  '养护工程项目备案',
  '普通国省道年度建设计划',
  '公路工程施工许可',
  '高速公路设计变更',
  '公路资金绩效管理',
]

const sourceLabel = computed(() => !searchResult.value ? '输入事项后检索' : searchResult.value.data_version.source_mode === 'workspace_drawio' ? '工作区 Draw.io 源文件' : '已发布泳道图快照')
const canvasWidth = computed(() => detail.value?.diagram.canvas_width || 1000)
const canvasHeight = computed(() => detail.value?.diagram.canvas_height || 700)
const diagramViewBox = computed(() => {
  const elements = [...(detail.value?.lanes || []), ...(detail.value?.nodes || [])]
  if (!elements.length) return `0 0 ${canvasWidth.value} ${canvasHeight.value}`

  const minX = Math.min(...elements.map((item) => Number(item.x)))
  const minY = Math.min(...elements.map((item) => Number(item.y)))
  const maxX = Math.max(...elements.map((item) => Number(item.x) + Number(item.width)))
  const maxY = Math.max(...elements.map((item) => Number(item.y) + Number(item.height)))
  const padding = Math.max(20, Math.min(canvasWidth.value, canvasHeight.value) * 0.025)
  return `${minX - padding} ${minY - padding} ${maxX - minX + padding * 2} ${maxY - minY + padding * 2}`
})
const nodeById = computed(() => new Map((detail.value?.nodes || []).map((node) => [node.node_id, node])))

async function search(selectFirst = true) {
  loading.value = true
  error.value = ''
  try {
    const next = await api.searchSwimlanes(query.value)
    searchResult.value = next
    const currentStillVisible = next.items.some((item) => item.diagram_id === selectedId.value)
    if (selectFirst && next.items.length && !currentStillVisible) await select(next.items[0])
    if (!next.items.length) detail.value = null
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason)
  } finally {
    loading.value = false
  }
}

async function select(item: SwimlaneSummary) {
  selectedId.value = item.diagram_id
  detailLoading.value = true
  try {
    detail.value = await api.getSwimlane(item.diagram_id)
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason)
  } finally {
    detailLoading.value = false
  }
}

function ask(example: string) {
  query.value = example
  void search()
}

function labelLines(value: string, size = 14): string[] {
  return (value || '').split('\n').flatMap((line) => line.match(new RegExp(`.{1,${size}}`, 'g')) || ['']).slice(0, 4)
}

function nodeCenter(node: SwimlaneDetail['nodes'][number]) {
  return { x: Number(node.x) + Number(node.width) / 2, y: Number(node.y) + Number(node.height) / 2 }
}

function edgeEndpoints(edge: SwimlaneDetail['edges'][number]) {
  const source = nodeById.value.get(edge.source_node_id)
  const target = nodeById.value.get(edge.target_node_id)
  return source && target ? { source: nodeCenter(source), target: nodeCenter(target) } : null
}

function gatewayPoints(node: SwimlaneDetail['nodes'][number]) {
  const x = Number(node.x); const y = Number(node.y); const w = Number(node.width); const h = Number(node.height)
  return `${x + w / 2},${y} ${x + w},${y + h / 2} ${x + w / 2},${y + h} ${x},${y + h / 2}`
}

function laneHeaderHeight(lane: SwimlaneDetail['lanes'][number]) {
  return Math.max(28, Number(lane.body_y || Number(lane.y) + 42) - Number(lane.y))
}

</script>

<template>
  <section class="page-header">
    <div>
      <small>业务流程图</small>
      <h1>业务泳道图检索</h1>
      <p>按事项、处室、节点或参与主体定位跨部门业务流程，并查看原始布局还原图。</p>
    </div>
    <div class="header-stat"><span>当前来源</span><strong>{{ sourceLabel }}</strong><small>默认不加载全量；总泳道图仅校验</small></div>
  </section>

  <section class="composer panel swimlane-composer">
    <div class="composer-head"><strong>检索流程、处室或节点</strong><el-tag type="success">流程图资料</el-tag></div>
    <el-input v-model="query" maxlength="500" show-word-limit clearable placeholder="例如：养护工程项目备案" @keyup.enter="search" />
    <div class="example-row"><span>典型问题：</span><button v-for="item in examples" :key="item" @click="ask(item)">{{ item }}</button></div>
    <div class="composer-actions"><el-button type="primary" size="large" :loading="loading" @click="search">检索泳道图</el-button><span>点击左侧结果即可定位到对应页面和流程节点。</span></div>
  </section>

  <el-alert v-if="error" :title="error" type="error" show-icon class="block-gap" />

  <section v-if="searchResult" class="swimlane-layout block-gap">
    <aside class="panel swimlane-results">
      <div class="section-title"><div><small>检索结果</small><h2>匹配流程</h2></div><el-tag>{{ searchResult.items.length }} / {{ searchResult.total }}</el-tag></div>
      <p class="swimlane-result-note">{{ searchResult.message }}</p>
      <div class="swimlane-result-scroll">
        <button v-for="item in searchResult.items" :key="item.diagram_id" class="swimlane-result-item" :class="{ selected: item.diagram_id === selectedId }" @click="select(item)">
          <div class="swimlane-result-title"><strong>{{ item.title }}</strong><el-tag size="small" :type="item.retrieval_confidence === '高' ? 'success' : 'warning'">{{ item.retrieval_confidence }}</el-tag></div>
          <span>{{ item.owner_org || '处室待映射' }}<template v-if="item.owner_parent_org"> · {{ item.owner_parent_org }}</template></span>
          <small>{{ item.retrieval_reason }} · {{ item.lane_count }} 泳道 · {{ item.node_count }} 节点</small>
        </button>
        <el-empty v-if="!searchResult.items.length" :description="searchResult.message" :image-size="80" />
      </div>
    </aside>

    <section class="panel swimlane-detail" v-loading="detailLoading">
      <template v-if="detail">
        <div class="swimlane-detail-head"><div><small>{{ detail.diagram.source_file }} · {{ detail.diagram.page_name }}</small><h2>{{ detail.diagram.title }}</h2><p>{{ detail.diagram.owner_org || '处室待映射' }}<template v-if="detail.diagram.owner_parent_org"> · {{ detail.diagram.owner_parent_org }}</template><template v-if="detail.diagram.matter_name"> · 已关联：{{ detail.diagram.matter_name }}</template></p></div><div class="process-tags"><el-tag type="success">{{ detail.diagram.lane_count }} 条泳道</el-tag><el-tag>{{ detail.diagram.node_count }} 个节点</el-tag></div></div>

        <div class="swimlane-canvas-wrap">
          <svg class="swimlane-canvas" :viewBox="diagramViewBox" preserveAspectRatio="xMidYMid meet" role="img" :aria-label="`${detail.diagram.title}泳道图`" xmlns="http://www.w3.org/2000/svg">
            <defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,6 L9,3 z" fill="#607d8b" /></marker></defs>
            <g v-for="lane in detail.lanes" :key="lane.lane_id" class="svg-lane"><rect :x="lane.x" :y="lane.y" :width="lane.width" :height="lane.height" fill="#fff" stroke="#94a6af" stroke-width="1.4" /><rect :x="lane.x" :y="lane.y" :width="lane.width" :height="laneHeaderHeight(lane)" fill="#e9f1f2" stroke="#94a6af" stroke-width="1.4" /><text :x="Number(lane.x) + Number(lane.width) / 2" :y="Number(lane.y) + laneHeaderHeight(lane) / 2 + 5" text-anchor="middle" class="svg-lane-label">{{ lane.lane_name }}</text></g>
            <g v-for="edge in detail.edges" :key="edge.edge_id"><template v-if="edgeEndpoints(edge)"><line :x1="edgeEndpoints(edge)!.source.x" :y1="edgeEndpoints(edge)!.source.y" :x2="edgeEndpoints(edge)!.target.x" :y2="edgeEndpoints(edge)!.target.y" stroke="#607d8b" stroke-width="1.8" marker-end="url(#arrow)" /><text v-if="edge.label" :x="(edgeEndpoints(edge)!.source.x + edgeEndpoints(edge)!.target.x) / 2" :y="(edgeEndpoints(edge)!.source.y + edgeEndpoints(edge)!.target.y) / 2 - 5" class="svg-edge-label">{{ edge.label }}</text></template></g>
            <g v-for="node in detail.nodes" :key="node.node_id" class="svg-node"><rect v-if="node.node_type === 'activity' || node.node_type === 'document'" :x="node.x" :y="node.y" :width="node.width" :height="node.height" rx="8" fill="#fff" stroke="#294e60" stroke-width="1.4" /><polygon v-else-if="node.node_type === 'gateway'" :points="gatewayPoints(node)" fill="#fff" stroke="#294e60" stroke-width="1.4" /><ellipse v-else :cx="nodeCenter(node).x" :cy="nodeCenter(node).y" :rx="Number(node.width) / 2" :ry="Number(node.height) / 2" fill="#fff" stroke="#294e60" stroke-width="1.4" /><text v-if="node.label" :x="nodeCenter(node).x" :y="nodeCenter(node).y - (labelLines(node.label).length - 1) * 7" text-anchor="middle" class="svg-node-label"><tspan v-for="(line, index) in labelLines(node.label)" :key="index" :x="nodeCenter(node).x" :dy="index === 0 ? 0 : 14">{{ line }}</tspan></text></g>
          </svg>
        </div>

        <div class="swimlane-node-table"><h3>节点定位清单</h3><el-table :data="detail.nodes.filter((node) => node.label)" stripe max-height="310"><el-table-column prop="label" label="节点" min-width="260" /><el-table-column label="所在泳道" min-width="200"><template #default="scope">{{ detail.lanes.find((lane) => lane.lane_id === scope.row.lane_id)?.lane_name || '未归属泳道' }}</template></el-table-column><el-table-column prop="node_type" label="类型" width="110" /></el-table></div>

        <div class="swimlane-evidence"><h3>页面来源依据</h3><el-collapse><el-collapse-item v-for="item in detail.source_evidence" :key="item.evidence_id" :title="`${item.source_name} · ${item.page_or_sheet}`"><p class="evidence-text">{{ item.chunk_text }}</p></el-collapse-item></el-collapse></div>
      </template>
      <el-empty v-else description="从左侧选择一个泳道图查看" />
    </section>
  </section>
</template>
