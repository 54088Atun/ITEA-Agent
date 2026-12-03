<template>
  <div class="page">
    <div class="page-head">
      <div class="page-head__main">
        <h2 class="page-title">在线考试</h2>
        <p class="page-sub">教师发布后可在线作答，客观题提交即自动判分</p>
      </div>
    </div>

    <div class="panel">
      <SkeletonTable v-if="loading && !exams.length" :rows="6" :cols="6" />
      <StateBlock v-else-if="error" state="error" @retry="load" />
      <el-table v-else :data="exams">
        <el-table-column prop="title" label="试卷" min-width="220" />
        <el-table-column label="课程" width="160">
          <template #default="{ row }">{{ row.course_name || '—' }}</template>
        </el-table-column>
        <el-table-column label="题数" width="80">
          <template #default="{ row }">{{ row.question_count }}</template>
        </el-table-column>
        <el-table-column label="总分" width="80">
          <template #default="{ row }">{{ row.total_score }}</template>
        </el-table-column>
        <el-table-column label="开始时间" width="170">
          <template #default="{ row }">{{ formatTime(row.start_at) }}</template>
        </el-table-column>
        <el-table-column label="截止" width="170">
          <template #default="{ row }">{{ formatTime(row.due_at) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag :type="stateTag(row.state)" size="small" effect="light">
              {{ stateLabel(row.state) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="得分" width="90">
          <template #default="{ row }">
            <span v-if="row.score != null">{{ row.score }}</span>
            <span v-else class="dim">—</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="110" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openExam(row)">查看 / 作答</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <StateBlock state="empty" title="暂无考试" hint="教师发布试卷后会出现在这里" />
        </template>
      </el-table>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { examApi } from '../../api/exams'
import SkeletonTable from '../../components/SkeletonTable.vue'
import StateBlock from '../../components/StateBlock.vue'

const router = useRouter()
const exams = ref([])
const loading = ref(false)
const error = ref(false)

onMounted(load)

async function load() {
  loading.value = true
  error.value = false
  try {
    const rows = await examApi.myExams()
    exams.value = Array.isArray(rows) ? rows : []
  } catch {
    error.value = true
  } finally {
    loading.value = false
  }
}

function openExam(row) {
  router.push({ name: 'student-exam-work', params: { id: row.id } })
}

function formatTime(t) {
  if (!t) return '不限'
  return String(t).replace('T', ' ').slice(0, 16)
}

function stateLabel(s) {
  return {
    not_started: '待作答', submitted: '已提交',
    overdue: '已逾期', closed: '已结束',
  }[s] || s
}

function stateTag(s) {
  return {
    not_started: 'warning', submitted: 'success',
    overdue: 'danger', closed: 'info',
  }[s] || 'info'
}
</script>

<style scoped>
.dim { color: var(--text-placeholder); }
</style>
