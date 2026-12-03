<template>
  <div class="page">
    <div class="page-head">
      <div class="page-head__main">
        <h2 class="page-title">作业与考试</h2>
        <p class="page-sub">发布作业或考试后目标学生可见；AI 只给建议，成绩需你确认后才生效</p>
      </div>
      <div class="page-head__actions">
        <el-button type="primary" @click="openCreate">
          <el-icon><Plus /></el-icon> 发布作业 / 考试
        </el-button>
      </div>
    </div>

    <el-alert
      type="info"
      :closable="false"
      show-icon
      title="截止前学生无法查看参考答案；AI 建议分数不会写入正式成绩，必须由你确认。"
      class="tip"
    />

    <transition name="fade">
      <div v-if="selectedIds.length" class="batch-bar">
        <span class="batch-bar__text">已选 {{ selectedIds.length }} 项</span>
        <el-button size="small" @click="clearSelection">取消选择</el-button>
        <el-button size="small" type="success" plain :loading="batchPublishing" @click="batchPublish">
          批量发布
        </el-button>
      </div>
    </transition>

    <div class="panel">
      <SkeletonTable v-if="loading && !items.length" :rows="6" :cols="6" />
      <StateBlock v-else-if="error" state="error" @retry="load" />
      <el-table
        v-else
        ref="tableRef"
        :data="items"
        row-key="id"
        @selection-change="onSelectionChange"
      >
        <el-table-column type="selection" width="46" :selectable="(row) => row.status === 'draft'" />
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column label="标题" min-width="200">
          <template #default="{ row }">
            <div class="cell-title">
              <el-tag :type="row.kind === 'exam' ? 'danger' : ''" size="small" effect="light">
                {{ row.kind === 'exam' ? '考试' : '作业' }}
              </el-tag>
              <span>
                <el-button link type="primary" @click="openDetail(row)">{{ row.title }}</el-button>
              </span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="面向对象" min-width="160">
          <template #default="{ row }">
            <span v-if="row.class_id">{{ className(row.class_id) }}（班级）</span>
            <span v-else-if="row.course_id">{{ courseName(row.course_id) }}（课程）</span>
            <span v-else class="dim">—</span>
          </template>
        </el-table-column>
        <el-table-column label="截止时间" width="170">
          <template #default="{ row }">{{ formatTime(row.due_at) }}</template>
        </el-table-column>
        <el-table-column label="允许补交" width="110">
          <template #default="{ row }">
            <el-switch
              :model-value="row.allow_late"
              :loading="allowLateId === row.id"
              @change="setAllowLate(row, $event)"
            />
          </template>
        </el-table-column>
        <el-table-column label="提交 / 待确认" width="130">
          <template #default="{ row }">
            <span class="count">{{ row.submission_count }}</span>
            <span v-if="row.pending_count" class="pending">（{{ row.pending_count }} 待确认）</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="statusTag(row.status)" size="small" effect="light">
              {{ statusLabel(row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="240" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openDetail(row)">查看详情</el-button>
            <el-button v-if="row.status === 'draft'" link type="success" @click="publish(row)">发布</el-button>
            <el-button
              v-if="row.status === 'published'"
              link
              type="primary"
              :loading="remindId === row.id"
              @click="remind(row)"
            >催交</el-button>
            <el-button v-if="row.status !== 'closed'" link type="warning" @click="close(row)">关闭</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <StateBlock
            state="empty"
            title="还没有作业"
            hint="点击右上角发布第一份作业或考试"
          />
        </template>
      </el-table>
    </div>

    <!-- 发布 -->
    <el-dialog v-model="createVisible" title="发布作业 / 考试" width="560px">
      <el-form ref="formRef" :model="form" :rules="rules" label-width="96px">
        <el-form-item label="类型">
          <el-radio-group v-model="form.kind">
            <el-radio-button value="homework">作业</el-radio-button>
            <el-radio-button value="exam">考试</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="标题" prop="title">
          <el-input v-model="form.title" placeholder="如：第三章 等价类划分练习" />
        </el-form-item>
        <el-form-item label="面向班级">
          <el-select v-model="form.class_id" clearable filterable placeholder="可选，仅限所选课程下的班级" style="width: 100%">
            <el-option v-for="c in classes" :key="c.id" :label="`${c.name}（${c.member_count} 人）`" :value="c.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="所属课程" prop="course_id">
          <el-select v-model="form.course_id" filterable placeholder="必选，作业必须绑定课程" style="width: 100%" @change="onCourseChange">
            <el-option v-for="c in courses" :key="c.id" :label="c.name" :value="c.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="题库组题">
          <div class="pick">
            <div class="pick__head">
              <el-button size="small" :disabled="!form.course_id" @click="openPicker">
                从题库选题
              </el-button>
              <span class="hint">
                已选 {{ selectedQuestions.length }} 道；不选题则为文本作业
              </span>
            </div>
            <el-table v-if="selectedQuestions.length" :data="selectedQuestions" size="small">
              <el-table-column label="题型" width="70">
                <template #default="{ row }">{{ typeLabel(row.type) }}</template>
              </el-table-column>
              <el-table-column prop="stem" label="题干" min-width="240" show-overflow-tooltip />
              <el-table-column label="分值" width="80">
                <template #default="{ row }">{{ row.score }} 分</template>
              </el-table-column>
              <el-table-column label="操作" width="70">
                <template #default="{ row }">
                  <el-button link type="danger" @click="removeSelectedQuestion(row.id)">移除</el-button>
                </template>
              </el-table-column>
            </el-table>
          </div>
        </el-form-item>
        <el-form-item label="作业要求">
          <el-input v-model="form.description" type="textarea" :rows="3" placeholder="学生可见的题干与要求" />
        </el-form-item>
        <el-form-item label="参考答案">
          <el-input
            v-model="form.reference_answer"
            type="textarea"
            :rows="3"
            placeholder="用于 AI 批改参考；截止前不会下发给学生"
          />
        </el-form-item>
        <el-form-item label="截止天数">
          <el-input-number v-model="form.due_days" :min="1" :max="365" />
          <span class="unit">天（不填则长期有效）</span>
        </el-form-item>
        <el-form-item label="允许补交">
          <el-switch v-model="form.allow_late" active-text="截止后允许正式补交" />
        </el-form-item>
        <el-form-item label="发布状态">
          <el-switch v-model="form.publish" active-text="立即发布" inactive-text="存为草稿" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitCreate">确定</el-button>
      </template>
    </el-dialog>

    <!-- 从题库选题 -->
    <el-dialog v-model="pickerVisible" title="从题库选择题目" width="820px">
      <div class="picker-bar">
        <span>每题分值</span>
        <el-input-number v-model="questionScore" :min="1" :max="100" size="small" />
        <span class="hint">已选 {{ pickerSelection.length }} 道</span>
      </div>
      <el-table
        ref="pickerTableRef"
        v-loading="pickerLoading"
        :data="courseQuestions"
        size="small"
        row-key="id"
        max-height="420"
        @selection-change="onPickerSelection"
      >
        <el-table-column type="selection" width="46" />
        <el-table-column label="题型" width="70">
          <template #default="{ row }">{{ typeLabel(row.type) }}</template>
        </el-table-column>
        <el-table-column prop="stem" label="题干" min-width="360" show-overflow-tooltip />
        <el-table-column prop="difficulty" label="难度" width="70" />
      </el-table>
      <template #footer>
        <el-button @click="pickerVisible = false">取消</el-button>
        <el-button type="primary" @click="confirmPicker">确定选择</el-button>
      </template>
    </el-dialog>

    <!-- 提交情况 -->
    <el-drawer v-model="drawerVisible" :title="`提交情况 · ${current?.title || ''}`" size="760px">
      <div v-loading="detailLoading" class="drawer-body">
        <div v-if="detail" class="detail-meta">
          <span>截止：{{ formatTime(detail.due_at) }}</span>
          <span>提交 {{ detail.submission_count }} 份 / 待确认 {{ detail.pending_count }} 份</span>
        </div>
        <div v-if="detail?.questions?.length" class="detail-questions">
          <h4>题库题目（共 {{ detail.questions.length }} 道）</h4>
          <div v-for="(q, index) in detail.questions" :key="q.id" class="detail-question">
            <div class="detail-question__stem">
              {{ index + 1 }}. [{{ typeLabel(q.type) }}] {{ q.stem }}（{{ q.score }} 分）
            </div>
            <div v-if="q.options?.length" class="detail-question__options">
              <span v-for="op in q.options" :key="op.key">{{ op.key }}. {{ op.text }}</span>
            </div>
            <div class="detail-question__answer">答案：{{ q.answer }}</div>
          </div>
        </div>
        <el-table :data="detail?.submissions || []" size="small">
          <el-table-column prop="student_name" label="学生" width="110" />
          <el-table-column label="提交内容" min-width="180">
            <template #default="{ row }">
              <div v-if="Object.keys(row.answers || {}).length" class="answer">
                <div v-for="(ans, qid) in row.answers" :key="qid">
                  第 {{ questionNo(qid) }} 题：{{ ans.answer || '未作答' }}
                  <span v-if="row.confirmed" class="dim">（{{ ans.awarded_score }} 分）</span>
                </div>
                <div v-if="row.content" class="dim">{{ row.content }}</div>
              </div>
              <div v-else class="answer">{{ row.content || '—' }}</div>
            </template>
          </el-table-column>
          <el-table-column label="AI 建议" width="150">
            <template #default="{ row }">
              <div v-if="row.ai_score != null">
                <el-tag type="warning" size="small" effect="light">{{ row.ai_score }} 分 · 建议</el-tag>
                <div class="ai-note">待教师确认</div>
              </div>
              <span v-else class="dim">未生成</span>
            </template>
          </el-table-column>
          <el-table-column label="正式成绩" width="110">
            <template #default="{ row }">
              <el-tag v-if="row.confirmed" type="success" size="small" effect="light">{{ row.score }} 分</el-tag>
              <el-tag v-else type="info" size="small" effect="plain">未生效</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="170" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" :loading="gradingId === row.id" @click="aiGrade(row)">
                AI 批改
              </el-button>
              <el-button link type="success" @click="openConfirm(row)">确认评分</el-button>
            </template>
          </el-table-column>
          <template #empty>
            <div class="empty-state">暂无学生提交</div>
          </template>
        </el-table>
      </div>
    </el-drawer>

    <!-- 确认评分 -->
    <el-dialog v-model="confirmVisible" title="确认评分（确认后学生可见）" width="520px">
      <el-form label-width="88px">
        <el-form-item label="正式分数">
          <el-input-number v-model="confirmForm.score" :min="0" :max="100" />
        </el-form-item>
        <el-form-item label="评语">
          <el-input v-model="confirmForm.feedback" type="textarea" :rows="4" placeholder="可沿用 AI 建议后修改" />
        </el-form-item>
      </el-form>
      <p class="confirm-hint">未确认前学生学习端只显示「待教师确认」，不会看到 AI 建议分数。</p>
      <template #footer>
        <el-button @click="confirmVisible = false">取消</el-button>
        <el-button type="primary" :loading="confirming" @click="submitConfirm">确认并发布成绩</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { teacherApi } from '../../api/teacher'
import { examApi } from '../../api/exams'
import { classroomApi } from '../../api/classroom'
import SkeletonTable from '../../components/SkeletonTable.vue'
import StateBlock from '../../components/StateBlock.vue'

const items = ref([])
const courses = ref([])
const classes = ref([])
const loading = ref(false)
const error = ref(false)
const router = useRouter()

const createVisible = ref(false)
const saving = ref(false)
const formRef = ref()
const form = reactive({
  kind: 'homework',
  title: '',
  course_id: null,
  class_id: null,
  description: '',
  reference_answer: '',
  due_days: 7,
  allow_late: false,
  publish: true,
})
const rules = {
  title: [{ required: true, message: '请输入标题', trigger: 'blur' }],
  course_id: [{ required: true, message: '请选择课程', trigger: 'change' }],
}

// 题库组题
const selectedQuestions = ref([])
const pickerVisible = ref(false)
const pickerLoading = ref(false)
const courseQuestions = ref([])
const pickerSelection = ref([])
const pickerTableRef = ref()
const questionScore = ref(5)

const drawerVisible = ref(false)
const detailLoading = ref(false)
const detail = ref(null)
const current = ref(null)
const gradingId = ref(null)
const allowLateId = ref(null)

const confirmVisible = ref(false)
const confirming = ref(false)
const confirmForm = reactive({ submissionId: null, score: 60, feedback: '' })

const tableRef = ref()
const selectedIds = ref([])
const batchPublishing = ref(false)
const remindId = ref(null)

onMounted(load)

async function load() {
  loading.value = true
  error.value = false
  try {
    const [rows, cs, cls] = await Promise.all([
      teacherApi.assignments(),
      teacherApi.courses(),
      classroomApi.list(),
    ])
    items.value = Array.isArray(rows) ? rows : []
    courses.value = Array.isArray(cs) ? cs : []
    classes.value = Array.isArray(cls) ? cls : []
  } catch {
    error.value = true
  } finally {
    loading.value = false
  }
}

function courseName(id) {
  return courses.value.find((c) => c.id === id)?.name || `课程 #${id}`
}

function className(id) {
  return classes.value.find((c) => c.id === id)?.name || `班级 #${id}`
}

function formatTime(t) {
  if (!t) return '不限'
  return String(t).replace('T', ' ').slice(0, 16)
}

function statusLabel(s) {
  return { draft: '草稿', published: '已发布', closed: '已关闭' }[s] || s
}

function statusTag(s) {
  return { draft: 'info', published: 'success', closed: 'warning' }[s] || 'info'
}

function openCreate() {
  Object.assign(form, {
    kind: 'homework', title: '', course_id: null, class_id: null,
    description: '', reference_answer: '', due_days: 7, allow_late: false, publish: true,
  })
  selectedQuestions.value = []
  questionScore.value = 5
  createVisible.value = true
}

async function onCourseChange(courseId) {
  form.class_id = null
  selectedQuestions.value = []
  if (!courseId) return
  await loadCourseQuestions(courseId)
}

async function loadCourseQuestions(courseId) {
  pickerLoading.value = true
  try {
    const rows = await examApi.questions(courseId, { limit: 200 })
    courseQuestions.value = Array.isArray(rows) ? rows : []
  } catch {
    courseQuestions.value = []
  } finally {
    pickerLoading.value = false
  }
}

async function openPicker() {
  if (!form.course_id) return ElMessage.warning('请先选择课程')
  pickerSelection.value = []
  if (!courseQuestions.value.length) await loadCourseQuestions(form.course_id)
  pickerVisible.value = true
  await nextTick()
  const selectedIds = new Set(selectedQuestions.value.map((q) => q.id))
  courseQuestions.value.forEach((row) => {
    pickerTableRef.value?.toggleRowSelection(row, selectedIds.has(row.id))
  })
}

function onPickerSelection(rows) {
  pickerSelection.value = rows
}

function confirmPicker() {
  selectedQuestions.value = pickerSelection.value.map((row) => ({
    id: row.id,
    type: row.type,
    stem: row.stem,
    score: questionScore.value,
  }))
  pickerVisible.value = false
}

function removeSelectedQuestion(id) {
  selectedQuestions.value = selectedQuestions.value.filter((q) => q.id !== id)
}

function typeLabel(type) {
  return { single: '单选', multiple: '多选', judge: '判断', short: '简答' }[type] || type
}

function questionNo(questionId) {
  const index = (detail.value?.questions || []).findIndex(
    (q) => String(q.id) === String(questionId),
  )
  return index >= 0 ? index + 1 : '—'
}

async function submitCreate() {
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return
  if (!form.course_id) {
    return ElMessage.warning('作业必须绑定课程，请先选择课程')
  }
  saving.value = true
  try {
    await teacherApi.createAssignment({
      title: form.title,
      kind: form.kind,
      course_id: form.course_id || null,
      class_id: form.class_id || null,
      description: form.description || null,
      reference_answer: form.reference_answer || null,
      due_days: form.due_days || null,
      allow_late: form.allow_late,
      publish: form.publish,
      questions: selectedQuestions.value.map((q) => ({
        question_id: q.id,
        score: q.score,
      })),
    })
    ElMessage.success(form.publish ? '已发布' : '已存为草稿')
    createVisible.value = false
    load()
  } catch { /* 拦截器已提示 */ } finally {
    saving.value = false
  }
}

async function publish(row) {
  try {
    await ElMessageBox.confirm('发布后学生将收到通知并可提交，确定发布？', '发布作业', { type: 'warning' })
  } catch { return }
  try {
    await teacherApi.publishAssignment(row.id, true)
    ElMessage.success('已发布')
    load()
  } catch { /* 拦截器已提示 */ }
}

function onSelectionChange(rows) {
  selectedIds.value = rows.map((row) => row.id)
}

function clearSelection() {
  tableRef.value?.clearSelection()
  selectedIds.value = []
}

/** 批量发布：先预演影响范围，确认后统一发布 */
async function batchPublish() {
  const ids = [...selectedIds.value]
  if (!ids.length) return

  let preview
  try {
    preview = await teacherApi.batchPublishAssignments(ids, true)
  } catch { return }

  const affected = preview.affected || []
  const skipped = preview.skipped || []
  if (!affected.length) {
    ElMessage.warning(`没有可发布的作业（跳过 ${skipped.length} 项）`)
    clearSelection()
    load()
    return
  }
  const lines = [`将发布 ${affected.length} 项作业`]
  if (skipped.length) lines.push(`跳过 ${skipped.length} 项：${skipped[0].reason}`)
  try {
    await ElMessageBox.confirm(`${lines.join('；')}，发布后学生立即可见。`, '批量发布预演', { type: 'warning' })
  } catch { return }

  batchPublishing.value = true
  try {
    const result = await teacherApi.batchPublishAssignments(ids, false)
    ElMessage.success(`已发布 ${(result.affected || []).length} 项`)
    clearSelection()
    load()
  } catch { /* 拦截器已提示 */ } finally {
    batchPublishing.value = false
  }
}

/** 催交：预演未提交人数，允许修改提醒文案后发送 */
async function remind(row) {
  remindId.value = row.id
  try {
    const preview = await teacherApi.remindAssignment(row.id, { dryRun: true })
    const targets = preview.affected || []
    if (!targets.length) {
      ElMessage.info('没有需要提醒的学生（均已提交或未加入该课程/班级）')
      return
    }
    let message
    try {
      const { value } = await ElMessageBox.prompt(
        `将为 ${targets.length} 名未提交学生发送站内提醒，可修改提醒内容：`,
        '催交提醒',
        {
          inputValue: `作业“${row.title}”尚未提交，请尽快完成。`,
          confirmButtonText: '发送提醒',
        },
      )
      message = value
    } catch { return }

    const result = await teacherApi.remindAssignment(row.id, { dryRun: false, message })
    const ok = (result.affected || []).length
    const skip = (result.skipped || []).length
    ElMessage.success(`已提醒 ${ok} 人${skip ? `，${skip} 人已关闭作业通知` : ''}`)
  } catch { /* 拦截器已提示 */ } finally {
    remindId.value = null
  }
}

async function close(row) {
  try {
    await ElMessageBox.confirm('关闭后学生将无法再提交，确定关闭？', '关闭作业', { type: 'warning' })
  } catch { return }
  try {
    await teacherApi.closeAssignment(row.id, true)
    ElMessage.success('已关闭')
    load()
  } catch { /* 拦截器已提示 */ }
}

async function setAllowLate(row, enabled) {
  allowLateId.value = row.id
  try {
    await teacherApi.setAssignmentAllowLate(row.id, enabled)
    row.allow_late = enabled
    ElMessage.success(enabled ? '已开放正式补交' : '已关闭补交')
  } catch { /* 拦截器已提示 */ } finally {
    allowLateId.value = null
  }
}

async function openSubmissions(row) {
  current.value = row
  drawerVisible.value = true
  detail.value = null
  detailLoading.value = true
  try {
    detail.value = await teacherApi.assignment(row.id)
  } catch { /* 拦截器已提示 */ } finally {
    detailLoading.value = false
  }
}

function openDetail(row) {
  router.push(`/teacher/assignments/${row.id}`)
}

async function aiGrade(row) {
  gradingId.value = row.id
  try {
    const res = await teacherApi.aiGradeSubmission(row.id)
    row.ai_score = res.ai_score
    row.ai_feedback = res.ai_feedback
    ElMessage.success(res.source === 'llm' ? 'AI 建议已生成' : 'AI 不可用，已生成规则初评')
  } catch { /* 拦截器已提示 */ } finally {
    gradingId.value = null
  }
}

function openConfirm(row) {
  confirmForm.submissionId = row.id
  confirmForm.score = row.ai_score ?? 60
  confirmForm.feedback = row.ai_feedback || ''
  confirmVisible.value = true
}

async function submitConfirm() {
  confirming.value = true
  try {
    const res = await teacherApi.confirmSubmission(confirmForm.submissionId, {
      score: confirmForm.score,
      feedback: confirmForm.feedback || null,
    })
    const row = (detail.value?.submissions || []).find((s) => s.id === confirmForm.submissionId)
    if (row) {
      row.score = res.score
      row.feedback = res.feedback
      row.confirmed = true
    }
    ElMessage.success('成绩已确认，学生端可见')
    confirmVisible.value = false
    load()
  } catch { /* 拦截器已提示 */ } finally {
    confirming.value = false
  }
}
</script>

<style scoped>
.tip { margin-bottom: var(--sp-3); }
.batch-bar {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  padding: var(--sp-2) var(--sp-4);
  margin-bottom: var(--sp-3);
  background: var(--color-primary-wash);
  border: 1px solid var(--brand-100);
  border-radius: var(--r-md);
}
.batch-bar__text {
  font-size: var(--fs-sm);
  color: var(--color-primary);
  font-weight: 600;
  margin-right: var(--sp-2);
}
.cell-title { display: flex; align-items: center; gap: var(--sp-2); }
.count { color: var(--text-primary); }
.pending { color: var(--color-warning, #b26a00); font-size: var(--fs-xs); }
.dim { color: var(--text-placeholder); }
.drawer-body { display: flex; flex-direction: column; gap: var(--sp-3); }
.detail-meta { display: flex; gap: var(--sp-4); font-size: var(--fs-xs); color: var(--text-secondary); }
.answer {
  max-height: 96px;
  overflow: auto;
  white-space: pre-wrap;
  font-size: var(--fs-xs);
  color: var(--text-primary);
}
.ai-note { font-size: var(--fs-xs); color: var(--text-secondary); margin-top: 2px; }
.confirm-hint { margin-top: var(--sp-2); font-size: var(--fs-xs); color: var(--text-secondary); }
.unit { margin-left: var(--sp-2); font-size: var(--fs-xs); color: var(--text-secondary); }
.pick { width: 100%; }
.pick__head { display: flex; align-items: center; gap: var(--sp-3); margin-bottom: var(--sp-2); }
.picker-bar { display: flex; align-items: center; gap: var(--sp-2); margin-bottom: var(--sp-3); }
.detail-questions { border: 1px solid var(--border); border-radius: var(--radius-md, 6px); padding: var(--sp-3); }
.detail-questions h4 { margin: 0 0 var(--sp-2); font-size: var(--fs-sm); }
.detail-question { padding: var(--sp-2) 0; border-top: 1px dashed var(--border); font-size: var(--fs-xs); }
.detail-question:first-of-type { border-top: none; }
.detail-question__stem { color: var(--text-primary); }
.detail-question__options { display: flex; flex-wrap: wrap; gap: var(--sp-3); color: var(--text-secondary); margin-top: 2px; }
.detail-question__answer { color: var(--text-secondary); margin-top: 2px; }
</style>
