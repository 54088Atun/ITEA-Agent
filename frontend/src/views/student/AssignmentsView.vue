<template>
  <div class="page">
    <div class="page-head">
      <div class="page-head__main">
        <h2 class="page-title">我的作业</h2>
        <p class="page-sub">教师发布的作业与考试；提交后待教师确认评分才显示成绩</p>
      </div>
    </div>

    <div class="panel">
      <SkeletonTable v-if="loading && !items.length" :rows="6" :cols="6" />
      <StateBlock v-else-if="error" state="error" @retry="load" />
      <el-table v-else :data="items">
        <el-table-column label="标题" min-width="220">
          <template #default="{ row }">
            <div class="cell-title">
              <el-tag :type="row.kind === 'exam' ? 'danger' : ''" size="small" effect="light">
                {{ row.kind === 'exam' ? '考试' : '作业' }}
              </el-tag>
              <span>{{ row.title }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="course_name" label="课程" width="160">
          <template #default="{ row }">{{ row.course_name || '—' }}</template>
        </el-table-column>
        <el-table-column prop="teacher_name" label="发布教师" width="120" />
        <el-table-column label="截止时间" width="170">
          <template #default="{ row }">{{ formatTime(row.due_at) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="stateTag(row.state)" size="small" effect="light">
              {{ stateLabel(row.state) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="成绩" width="100">
          <template #default="{ row }">
            <span v-if="row.state === 'graded'">{{ row.score }} 分</span>
            <span v-else class="dim">—</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="120" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openWork(row)">查看 / 做作业</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <StateBlock
            state="empty"
            title="暂无作业"
            hint="加入班级或选课后即可看到教师发布的作业"
          />
        </template>
      </el-table>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { studentApi } from '../../api/student'
import SkeletonTable from '../../components/SkeletonTable.vue'
import StateBlock from '../../components/StateBlock.vue'

const router = useRouter()
const items = ref([])
const loading = ref(false)
const error = ref(false)

onMounted(load)

async function load() {
  loading.value = true
  error.value = false
  try {
    const rows = await studentApi.assignments()
    items.value = Array.isArray(rows) ? rows : []
  } catch {
    error.value = true
  } finally {
    loading.value = false
  }
}

function openWork(row) {
  router.push({ name: 'student-assignment-work', params: { id: row.id } })
}

function formatTime(t) {
  if (!t) return '不限'
  return String(t).replace('T', ' ').slice(0, 16)
}

function stateLabel(s) {
  return {
    not_submitted: '未提交',
    draft: '草稿',
    pending_review: '待教师确认',
    graded: '已批改',
    overdue: '已逾期',
  }[s] || s
}

function stateTag(s) {
  return {
    not_submitted: 'info',
    draft: 'info',
    pending_review: 'warning',
    graded: 'success',
    overdue: 'danger',
  }[s] || 'info'
}
</script>

<style scoped>
.cell-title { display: flex; align-items: center; gap: var(--sp-2); }
.dim { color: var(--text-placeholder); }
</style>
