<script setup lang="ts">
import cytoscape, { type Core } from 'cytoscape'
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useAgentStore } from '../stores/agent'

const store = useAgentStore()
const graphEl = ref<HTMLDivElement | null>(null)
const confidence = ref<string[]>(['A', 'B'])
const selected = ref<Record<string, any> | null>(null)
let cy: Core | null = null
const graph = computed(() => store.result?.evidence_chain || { nodes: [], edges: [] })
const selectedEvidence = computed(() => {
  const evidenceId = selected.value?.evidence_id
  return (store.result?.source_evidence || []).find((item: Record<string, any>) => item.evidence_id === evidenceId)
})

function render() {
  if (!graphEl.value) return
  cy?.destroy()
  const edges = graph.value.edges.filter((edge) => confidence.value.includes(edge.confidence_level))
  const ids = new Set(edges.flatMap((edge) => [edge.source, edge.target]))
  const nodes = graph.value.nodes.filter((node) => ids.has(node.id))
  cy = cytoscape({
    container: graphEl.value,
    elements: [
      ...nodes.map((node) => ({ data: { ...node } })),
      ...edges.map((edge) => ({ data: { ...edge, label: `${edge.relation} · ${edge.confidence_level}` } })),
    ],
    layout: { name: 'cose', animate: false, padding: 30 },
    style: [
      { selector: 'node', style: { label: 'data(label)', 'background-color': '#0f766e', color: '#17324d', 'font-size': '10px', 'text-wrap': 'wrap', 'text-max-width': '110px', 'text-valign': 'bottom', 'text-margin-y': 8, width: 34, height: 34 } },
      { selector: 'node[type="DataField"]', style: { 'background-color': '#2563eb', width: 20, height: 20 } },
      { selector: 'node[type="BusinessMatter"]', style: { 'background-color': '#d97706', shape: 'round-rectangle', width: 42, height: 28 } },
      { selector: 'node[type="InformationSystem"]', style: { 'background-color': '#7c3aed', shape: 'diamond' } },
      { selector: 'edge', style: { label: 'data(label)', width: 1.5, 'line-color': '#94a3b8', 'target-arrow-color': '#94a3b8', 'target-arrow-shape': 'triangle', 'curve-style': 'bezier', 'font-size': 7, 'text-background-color': '#ffffff', 'text-background-opacity': 0.9 } },
      { selector: 'edge[confidence_level="B"], edge[confidence_level="C"]', style: { 'line-style': 'dashed', 'line-color': '#d97706', 'target-arrow-color': '#d97706' } },
      { selector: ':selected', style: { 'border-width': 4, 'border-color': '#f59e0b', 'line-color': '#f59e0b', 'target-arrow-color': '#f59e0b' } },
    ],
  })
  cy.on('tap', 'node', (event) => { selected.value = event.target.data() })
  cy.on('dbltap', 'node', (event) => { event.target.connectedEdges().connectedNodes().select() })
}

watch([graph, confidence], async () => { await nextTick(); render() }, { deep: true })
onMounted(render)
onUnmounted(() => cy?.destroy())
</script>

<template>
  <section class="page-header"><div><small>EVIDENCE GRAPH</small><h1>证据链图谱</h1><p>A 级关系为实线，B/C 级候选关系为虚线；双击节点可高亮相邻路径。</p></div><el-checkbox-group v-model="confidence"><el-checkbox-button label="A">A 级</el-checkbox-button><el-checkbox-button label="B">B 级</el-checkbox-button><el-checkbox-button label="C">C 级</el-checkbox-button></el-checkbox-group></section>
  <div v-if="!store.result" class="panel"><el-empty description="请先在 Agent 工作台运行一个问题" /></div>
  <section v-else class="graph-layout">
    <div class="panel graph-panel"><div ref="graphEl" class="cytoscape" data-testid="evidence-graph"></div></div>
    <aside class="panel detail-panel"><small>节点详情</small><template v-if="selected"><h2>{{ selected.label }}</h2><el-descriptions :column="1" border><el-descriptions-item label="类型">{{ selected.type }}</el-descriptions-item><el-descriptions-item label="节点 ID">{{ selected.id }}</el-descriptions-item><el-descriptions-item label="证据 ID">{{ selected.evidence_id || '业务问题节点' }}</el-descriptions-item><el-descriptions-item v-if="selectedEvidence" label="来源">{{ selectedEvidence.source_name }} · {{ selectedEvidence.page_or_sheet }}</el-descriptions-item></el-descriptions><el-alert v-if="selectedEvidence" title="来源证据" type="info" :closable="false"><p class="evidence-text">{{ selectedEvidence.chunk_text }}</p></el-alert><pre>{{ selected.properties }}</pre></template><el-empty v-else description="点击节点查看详情" /></aside>
  </section>
</template>
