<template>
  <div class="page work-page">
    <div class="page-head">
      <div class="page-head__main">
        <el-button link type="primary" class="back-link" @click="goBack">← 返回作业列表</el-button>
        <h2 class="page-title">{{ detail?.title || '作业作答' }}</h2>
        <p class="page-sub">查看作业要求，保存私有草稿或正式提交</p>
      </div>
    </div>

    <StateBlock v-if="error" state="error" @retry="load" />
    <div v-else class="panel work-panel" v-loading="loading">
      <template v-if="detail">
        <div class="work-meta">
          <el-tag :type="detail.kind === 'exam' ? 'danger' : ''" size="small" effect="light">
            {{ detail.kind === 'exam' ? '考试' : '作业' }}
          </el-tag>
          <el-tag :type="stateTag(detail.state)" size="small" effect="light">
            {{ stateLabel(detail.state) }}
          </el-tag>
          <span class="dim">截止：{{ formatTime(detail.due_at) }}</span>
          <el-tag v-if="detail.due_passed && detail.allow_late" type="warning" size="small">
            允许补交
          </el-tag>
        </div>

        <section class="work-section">
          <h3>作业要求</h3>
          <div class="text-block">{{ detail.description || '教师未填写额外说明' }}</div>
        </section>

        <el-alert
          v-if="detail.state === 'draft'"
          type="info"
          :closable="false"
          show-icon
          title="当前为私有草稿，尚未进入教师待批列表"
        />
        <el-alert
          v-else-if="detail.my_submission && !detail.my_submission.confirmed"
          type="warning"
          :closable="false"
          show-icon
          title="已正式提交，待教师确认评分"
          description="AI 仅提供批改建议，正式成绩以教师确认为准。"
        />
        <el-alert
          v-if="detail.due_passed && detail.allow_late && !isGraded"
          type="warning"
          :closable="false"
          show-icon
          title="已过截止时间，教师允许补交；截止后不能保存草稿"
        />
        <el-alert
          v-else-if="detail.due_passed && !isGraded"
          type="error"
          :closable="false"
          show-icon
          title="已过截止时间，无法继续提交"
        />

        <section v-if="detail.questions.length" class="work-section">
          <h3>题目作答</h3>
          <div v-for="(q, index) in detail.questions" :key="q.id" class="question-card">
            <div class="question-head">
              <span>第 {{ index + 1 }} 题 · {{ typeLabel(q.type) }}</span>
              <span class="dim">{{ q.score }} 分</span>
            </div>
            <div class="question-stem">{{ q.stem }}</div>
            <div v-if="q.options?.length" class="question-options">
              <el-radio-group
                v-if="q.type === 'single' || q.type === 'judge'"
                :model-value="answers[q.id] || ''"
                :disabled="!canEdit"
                @update:model-value="(value) => (answers[q.id] = value)"
              >
                <el-radio v-for="op in q.options" :key="op.key" :value="op.key">
                  {{ op.key === 'TRUE' || op.key === 'FALSE' ? op.text : `${op.key}. ${op.text}` }}
                </el-radio>
              </el-radio-group>
              <el-checkbox-group
                v-else-if="q.type === 'multiple'"
                :model-value="answerArray(q.id)"
                :disabled="!canEdit"
                @update:model-value="(value) => setAnswerArray(q.id, value)"
              >
                <el-checkbox v-for="op in q.options" :key="op.key" :value="op.key">
                  {{ op.key }}. {{ op.text }}
                </el-checkbox>
              </el-checkbox-group>
            </div>
            <el-input
              v-else
              :model-value="answers[q.id] || ''"
              type="textarea"
              :rows="3"
              :disabled="!canEdit"
              placeholder="请输入本题作答"
              @update:model-value="(value) => (answers[q.id] = value)"
            />
            <div v-if="detail.my_submission?.confirmed" class="question-result">
              <el-tag
                :type="resultOf(q.id).is_correct ? 'success' : 'danger'"
                size="small" effect="light"
              >
                {{ resultOf(q.id).is_correct ? '正确' : '错误' }}
                · {{ resultOf(q.id).awarded_score ?? 0 }} 分
              </el-tag>
              <span v-if="q.answer" class="dim">正确答案：{{ q.answer }}</span>
            </div>
          </div>
        </section>

        <section class="work-section">
          <div class="section-title-row">
            <h3>{{ detail.questions.length ? '文字作答 / 补充说明（可选）' : '我的作答' }}</h3>
            <span v-if="detail.my_submission?.submitted_at" class="dim">
              最近提交：{{ formatTime(detail.my_submission.submitted_at) }}
            </span>
          </div>
          <el-input
            v-model="answer"
            type="textarea"
            :rows="detail.questions.length ? 5 : 12"
            resize="vertical"
            :disabled="!canEdit"
            :placeholder="detail.questions.length ? '可补充解题过程或说明，选择题可留空' : '请输入你的作答内容'"
          />
          <p class="hint">草稿仅自己可见；正式提交后不能回退为草稿，已批改后不能修改。</p>
        </section>

        <section v-if="detail.my_submission?.confirmed" class="work-section feedback">
          <h3>教师评分</h3>
          <div class="score-row">
            <span class="score">{{ detail.my_submission.score }}</span>
            <span class="dim">分</span>
          </div>
          <div class="text-block">{{ detail.my_submission.feedback || '教师未填写评语' }}</div>
        </section>

        <section v-if="detail.reference_answer" class="work-section">
          <h3>参考答案（已截止）</h3>
          <div class="text-block">{{ detail.reference_answer }}</div>
        </section>

        <div class="work-actions">
          <el-button @click="goBack">返回列表</el-button>
          <el-button
            v-if="canSaveDraft"
            :loading="pendingAction === 'draft'"
            :disabled="!!pendingAction"
            @click="save(true)"
          >保存草稿</el-button>
          <el-button
            type="primary"
            :disabled="!canSubmit || !!pendingAction"
            :loading="pendingAction === 'submit'"
            @click="save(false)"
          >{{ detail.my_submission?.status === 'submitted' ? '重新提交' : '正式提交' }}</el-button>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { studentApi } from '../../api/student'
import StateBlock from '../../components/StateBlock.vue'

const route = useRoute()
const router = useRouter()
const detail = ref(null)
const answer = ref('')
const answers = ref({})
const loading = ref(false)
const error = ref(false)
const pendingAction = ref('')

const isGraded = computed(() => detail.value?.state === 'graded')
const canEdit = computed(() => (
  !!detail.value
  && !isGraded.value
  && detail.value.status === 'published'
  && (!detail.value.due_passed || detail.value.allow_late)
))
const canSubmit = computed(() => canEdit.value)
const canSaveDraft = computed(() => (
  canEdit.value
  && !detail.value?.due_passed
  && detail.value?.my_submission?.status !== 'submitted'
))

onMounted(load)

async function load() {
  loading.value = true
  error.value = false
  try {
    const data = await studentApi.assignment(route.params.id)
    detail.value = data
    answer.value = data.my_submission?.content || ''
    const saved = {}
    for (const [questionId, item] of Object.entries(data.my_submission?.answers || {})) {
      saved[questionId] = item?.answer || ''
    }
    answers.value = saved
  } catch {
    detail.value = null
    error.value = true
  } finally {
    loading.value = false
  }
}

async function save(draft) {
  const content = answer.value.trim()
  const questionAnswers = {}
  for (const [questionId, value] of Object.entries(answers.value || {})) {
    if (String(value || '').trim()) questionAnswers[questionId] = String(value).trim()
  }
  const hasQuestions = !!detail.value.questions?.length
  if (hasQuestions && !Object.keys(questionAnswers).length && !content) {
    return ElMessage.warning('请至少作答一道题或填写文字说明')
  }
  if (!hasQuestions && !content) return ElMessage.warning('请输入作答内容')
  if (pendingAction.value) return

  pendingAction.value = draft ? 'draft' : 'submit'
  try {
    const payload = { content, answers: questionAnswers, draft }
    if (draft) {
      await studentApi.saveAssignmentDraft(detail.value.id, payload)
      ElMessage.success('草稿已保存，仅自己可见')
    } else {
      await studentApi.submitAssignment(detail.value.id, { ...payload, draft: false })
      ElMessage.success(
        hasQuestions ? '提交成功，客观题已自动判分，等待教师确认' : '提交成功，等待教师确认评分',
      )
    }
    await load()
  } catch {
    // 请求拦截器已提示，保留当前作答内容
  } finally {
    pendingAction.value = ''
  }
}

function typeLabel(type) {
  return { single: '单选', multiple: '多选', judge: '判断', short: '简答' }[type] || type
}

function answerArray(questionId) {
  return String(answers.value[questionId] || '').split(',').filter(Boolean)
}

function setAnswerArray(questionId, value) {
  answers.value[questionId] = (value || []).join(',')
}

function resultOf(questionId) {
  return detail.value?.my_submission?.answers?.[String(questionId)] || {}
}

function goBack() {
  router.push({ name: 'student-assignments' })
}

function formatTime(t) {
  if (!t) return '不限'
  return String(t).replace('T', ' ').slice(0, 16)
}

function stateLabel(s) {
  return {
    not_submitted: '未提交', draft: '草稿', pending_review: '待教师确认',
    graded: '已批改', overdue: '已逾期',
  }[s] || s
}

function stateTag(s) {
  return {
    not_submitted: 'info', draft: 'info', pending_review: 'warning',
    graded: 'success', overdue: 'danger',
  }[s] || 'info'
}
</script>

<style scoped>
.work-page { max-width: 960px; margin: 0 auto; }
.back-link { padding: 0; margin-bottom: var(--sp-2); }
.work-panel { display: flex; flex-direction: column; gap: var(--sp-5); min-height: 240px; }
.work-meta { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-3); font-size: var(--fs-xs); }
.work-section { display: flex; flex-direction: column; gap: var(--sp-3); }
.work-section h3 { margin: 0; font-size: var(--fs-base); color: var(--text-primary); }
.section-title-row { display: flex; align-items: center; justify-content: space-between; gap: var(--sp-3); }
.text-block { padding: var(--sp-4); background: var(--bg-subtle); border-radius: var(--r-sm); color: var(--text-primary); line-height: var(--lh-base); white-space: pre-wrap; overflow-wrap: anywhere; }
.dim { color: var(--text-placeholder); font-size: var(--fs-xs); }
.hint { margin: 0; color: var(--text-secondary); font-size: var(--fs-xs); }
.score-row { display: flex; align-items: baseline; gap: var(--sp-1); }
.score { font-size: 32px; font-weight: 700; color: var(--color-primary); }
.work-actions { display: flex; justify-content: flex-end; gap: var(--sp-3); padding-top: var(--sp-2); }
.question-card { display: flex; flex-direction: column; gap: var(--sp-2); padding: var(--sp-3); border: 1px solid var(--border); border-radius: var(--r-sm); }
.question-head { display: flex; align-items: center; justify-content: space-between; font-size: var(--fs-xs); color: var(--text-secondary); }
.question-stem { color: var(--text-primary); line-height: var(--lh-base); white-space: pre-wrap; }
.question-options { display: flex; flex-direction: column; gap: var(--sp-1); }
.question-options :deep(.el-radio), .question-options :deep(.el-checkbox) { margin-right: 0; white-space: normal; height: auto; }
.question-result { display: flex; align-items: center; gap: var(--sp-2); flex-wrap: wrap; }
@media (max-width: 640px) {
  .section-title-row { align-items: flex-start; flex-direction: column; }
  .work-actions { flex-wrap: wrap; }
}
</style>
