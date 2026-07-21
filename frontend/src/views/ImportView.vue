<script setup lang="ts">
import { ref } from 'vue'
import { ElMessage, type UploadFile, type UploadFiles } from 'element-plus'
import { api } from '../api/client'

const job = ref<Record<string, any> | null>(null)
const loading = ref(false)
const selectedFile = ref<File | null>(null)

function selectFile(file: UploadFile, _files: UploadFiles) {
  selectedFile.value = file.raw || null
}

function removeFile() {
  selectedFile.value = null
}

async function waitForImport(jobId: string) {
  for (let attempt = 0; attempt < 180; attempt += 1) {
    const current = await api.getImport(jobId) as Record<string, any>
    job.value = current
    if (['completed', 'failed'].includes(current.status)) return current
    await new Promise((resolve) => window.setTimeout(resolve, 1000))
  }
  throw new Error('导入任务在 180 秒内未结束，请使用任务 ID 继续查询')
}

async function importSnapshot() {
  loading.value = true
  try {
    const created = await api.createImport() as Record<string, any>
    job.value = await api.getImport(created.job_id) as Record<string, any>
    ElMessage.success('已登记当前真实解析快照')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : String(error))
  } finally { loading.value = false }
}

async function uploadAndRebuild() {
  if (!selectedFile.value) return ElMessage.warning('请先选择资料文件或 ZIP 包')
  loading.value = true
  try {
    const created = await api.createImport(selectedFile.value, true) as Record<string, any>
    const completed = await waitForImport(created.job_id)
    if (completed.status === 'failed') throw new Error(completed.error_message || '导入失败')
    ElMessage.success('文件已安全导入并完成真实资料重建')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : String(error))
  } finally { loading.value = false }
}
</script>

<template>
  <section class="page-header"><div><small>DATA INGESTION</small><h1>数据导入管理</h1><p>安全导入 Excel、Word、PDF 或 ZIP，展示真实统计和 SHACL 结果；不存在的压缩包不会被伪称已解析。</p></div><el-button type="primary" :loading="loading" @click="importSnapshot">登记当前解析快照</el-button></section>
  <section class="panel import-uploader">
    <div><h2>上传资料并重建</h2><p>ZIP 会执行路径穿越和解压总量检查；写操作要求 admin 角色。</p></div>
    <el-upload :auto-upload="false" :limit="1" accept=".xls,.xlsx,.doc,.docx,.pdf,.zip" :on-change="selectFile" :on-remove="removeFile">
      <el-button>选择资料</el-button>
      <template #tip><div class="el-upload__tip">支持 XLS/XLSX/DOC/DOCX/PDF/ZIP，默认最大 100 MiB</div></template>
    </el-upload>
    <el-button type="success" :loading="loading" :disabled="!selectedFile" @click="uploadAndRebuild">上传并重建</el-button>
  </section>
  <section class="panel">
    <el-descriptions v-if="job" :column="2" border data-testid="import-job"><el-descriptions-item label="任务 ID">{{ job.job_id }}</el-descriptions-item><el-descriptions-item label="状态"><el-tag :type="job.status==='failed'?'danger':job.status==='completed'?'success':'warning'">{{ job.status }}</el-tag></el-descriptions-item><el-descriptions-item label="源文件">{{ job.summary?.source_files }}</el-descriptions-item><el-descriptions-item label="业务事项">{{ job.summary?.business_matters }}</el-descriptions-item><el-descriptions-item label="信息资源">{{ job.summary?.data_resources }}</el-descriptions-item><el-descriptions-item label="字段">{{ job.summary?.data_resource_fields }}</el-descriptions-item><el-descriptions-item label="RDF 三元组">{{ job.summary?.rdf?.triples }}</el-descriptions-item><el-descriptions-item label="SHACL">{{ job.summary?.rdf?.conforms ? '通过' : '未通过' }}</el-descriptions-item><el-descriptions-item label="Fixture">{{ job.summary?.fixture_records }}</el-descriptions-item><el-descriptions-item label="目标压缩包">{{ job.summary?.missing_expected_archive ? '未发现，已如实记录' : '已发现' }}</el-descriptions-item><el-descriptions-item v-if="job.summary?.uploaded_file" label="上传文件">{{ job.summary.uploaded_file }}（{{ job.summary.uploaded_bytes }} bytes）</el-descriptions-item><el-descriptions-item v-if="job.error_message" label="错误">{{ job.error_message }}</el-descriptions-item></el-descriptions>
    <el-empty v-else description="点击右上角登记当前工作区真实解析结果" />
  </section>
</template>
