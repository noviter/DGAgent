<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { computed, ref } from 'vue'
import { api } from '../api/client'
import { useAgentStore } from '../stores/agent'

const store = useAgentStore()
const reviewed = ref<Record<string, string>>({})
const mappings = computed(() => store.result?.join_anchors || [])

async function review(id: string, decision: 'approved' | 'rejected') {
  await api.reviewMapping(id, decision, decision === 'approved' ? '演示确认' : '演示驳回')
  reviewed.value[id] = decision
  ElMessage.success(decision === 'approved' ? '已确认候选映射' : '已驳回候选映射')
}
</script>

<template>
  <section class="page-header"><div><small>映射审核</small><h1>语义映射审核</h1><p>审核字段与业务概念的对应关系、跨系统关联条件和内部编号适用范围。</p></div></section>
  <section class="panel">
    <el-alert title="批准只代表人工确认当前候选；XMID/PROJECTID/PROJID 不会因此成为跨系统主键。" type="warning" show-icon :closable="false" />
    <el-table :data="mappings" stripe class="block-gap"><el-table-column prop="concept_label" label="映射概念" width="180" /><el-table-column label="候选字段" min-width="420"><template #default="scope"><code v-for="field in scope.row.fields" :key="field.field_id" class="inline-code">{{ field.table_name }}.{{ field.field_name }}</code></template></el-table-column><el-table-column prop="confidence_level" label="等级" width="80" /><el-table-column prop="reason" label="依据" min-width="260" /><el-table-column label="状态" width="110"><template #default="scope">{{ reviewed[scope.row.mapping_id] || scope.row.human_confirmation_status }}</template></el-table-column><el-table-column label="操作" width="170"><template #default="scope"><el-button size="small" type="success" @click="review(scope.row.mapping_id,'approved')">确认</el-button><el-button size="small" type="danger" @click="review(scope.row.mapping_id,'rejected')">驳回</el-button></template></el-table-column></el-table>
    <el-empty v-if="!mappings.length" description="请先运行一个包含候选关联锚点的场景" />
  </section>
</template>
