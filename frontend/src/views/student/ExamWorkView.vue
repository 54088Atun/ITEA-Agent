<template>
  <div class="page work-page">
    <div class="page-head">
      <div class="page-head__main">
        <el-button link type="primary" class="back-link" @click="goBack">← 返回考试列表</el-button>
        <h2 class="page-title">{{ detail?.title || '在线考试' }}</h2>
        <p class="page-sub">{{ phaseText }}</p>
      </div>
    </div>

    <StateBlock v-if="error" state="error" @retry="load" />
    <div v-else class="panel work-panel" v-loading="loading">
      <template v-if="detail">
        <section v-if="phase === 'ready'" class="exam-intro">
          <div class="work-meta">
            <el-tag size="small" effect="light">总分 {{ detail.total_score }}</el-tag>
            <el-tag size="small" effect="light">时长 {{ detail.duration_minutes }} 分钟</el-tag>
            <el-tag v-if="hasSession" type="warning" size="small" effect="light">存在续考会话</el-tag>
          </div>

          <div class="intro-block">
            <h3>考试说明</h3>
            <p>{{ detail.description || '教师未填写额外说明，请按要求独立作答。' }}</p>
          </div>

          <dl class="exam-schedule">
            <div><dt>开始时间</dt><dd>{{ formatStart(detail.start_at) }}</dd></div>
            <div><dt>截止时间</dt><dd>{{ formatTime(detail.due_at) }}</dd></div>
            <div><dt>考试时长</dt><dd>{{ detail.duration_minutes }} 分钟</dd></div>
            <div><dt>试卷总分</dt><dd>{{ detail.total_score }} 分</dd></div>
          </dl>

          <el-alert
            v-if="hasSession"
            type="warning"
            :closable="false"
            show-icon
            title="检测到未提交的考试会话"
            description="继续考试将恢复服务端倒计时；原考试客户端已绑定，其他浏览器或设备不能接管。"
          />
          <el-alert
            v-else
            type="info"
            :closable="false"
            show-icon
            title="点击开始后才显示试题并启动服务端计时"
            description="考试期间请勿切屏；复制、粘贴和切屏次数会通过心跳上报，时间耗尽后自动交卷。"
          />

          <el-checkbox v-model="confirmed" :disabled="!canStart" class="confirm-check">
            我已阅读考试说明，并确认由本人独立作答
          </el-checkbox>
          <div class="intro-actions">
            <el-button @click="goBack">暂不参加</el-button>
            <el-button type="primary" :disabled="!canStart" :loading="starting" @click="beginSession">
              {{ hasSession ? '继续考试' : '开始考试' }}
            </el-button>
          </div>
          <p v-if="detail.due_passed" class="hint">已过截止时间，无法开始或继续考试。</p>
          <p v-else-if="detail.status !== 'published'" class="hint">考试已关闭，无法开始作答。</p>
          <p v-else-if="detail.can_start === false" class="hint">考试尚未到开始时间，请稍后再来。</p>
        </section>

        <template v-else>
          <div class="work-meta">
            <el-tag size="small" effect="light">总分 {{ detail.total_score }}</el-tag>
            <el-tag size="small" effect="light">时长 {{ detail.duration_minutes }} 分钟</el-tag>
            <el-tag
              v-if="!submitted && remaining > 0"
              type="warning"
              size="small"
              effect="dark"
              class="countdown"
            >剩余 {{ countdownText }}</el-tag>
            <template v-if="!submitted">
              <el-tag v-if="violations" type="danger" size="small" effect="light">切屏 {{ violations }} 次</el-tag>
              <el-tag v-if="copyCount" type="warning" size="small" effect="light">复制 {{ copyCount }} 次</el-tag>
              <el-tag v-if="pasteCount" type="warning" size="small" effect="light">粘贴 {{ pasteCount }} 次</el-tag>
            </template>
            <template v-else>
              <el-tag type="success" size="small" effect="light">得分 {{ detail.my_record.score }}</el-tag>
              <el-tag v-if="detail.my_record.pending_manual" type="warning" size="small" effect="light">
                待批改 {{ detail.my_record.pending_manual }} 题
              </el-tag>
              <el-tag v-if="detail.my_record.violations" type="danger" size="small" effect="light">
                切屏 {{ detail.my_record.violations }} 次
              </el-tag>
              <el-tag v-if="detail.my_record.copy_count" type="warning" size="small" effect="light">
                复制 {{ detail.my_record.copy_count }} 次
              </el-tag>
              <el-tag v-if="detail.my_record.paste_count" type="warning" size="small" effect="light">
                粘贴 {{ detail.my_record.paste_count }} 次
              </el-tag>
              <el-tag v-if="detail.my_record.timed_out" type="warning" size="small" effect="plain">超时提交</el-tag>
            </template>
          </div>

          <div v-if="submitted" class="result-summary">
            <div>
              <span class="result-score">{{ detail.my_record.score }}</span>
              <span class="result-total"> / {{ detail.total_score }} 分</span>
            </div>
            <p>
              提交时间：{{ formatTime(detail.my_record.submitted_at) }}；
              客观题 {{ detail.my_record.objective_score }} 分，简答题 {{ detail.my_record.short_score }} 分
              <template v-if="detail.my_record.pending_manual">
                ；{{ detail.my_record.pending_manual }} 道简答待教师批改
              </template>
            </p>
          </div>
          <div v-else class="answer-progress">
            <span>第 {{ currentIndex + 1 }} / {{ detail.questions.length }} 题</span>
            <span>已作答 {{ answeredCount }} 题</span>
          </div>

          <div
            v-for="(q, i) in detail.questions"
            v-show="submitted || i === currentIndex"
            :key="q.id"
            class="question"
          >
            <div class="question__head">
              <span class="question__no">{{ i + 1 }}.</span>
              <el-tag :type="typeTag(q.type)" size="small" effect="plain">{{ typeLabel(q.type) }}</el-tag>
              <span class="question__stem">{{ q.stem }}</span>
              <span class="question__score">{{ q.score }} 分</span>
            </div>

            <el-radio-group
              v-if="q.type === 'single'"
              v-model="answers[q.id]"
              class="question__options"
              :disabled="submitted"
            >
              <el-radio v-for="op in q.options" :key="op.key" :value="op.key">
                {{ op.key }}. {{ op.text }}
              </el-radio>
            </el-radio-group>
            <el-checkbox-group
              v-else-if="q.type === 'multiple'"
              v-model="answers[q.id]"
              class="question__options"
              :disabled="submitted"
            >
              <el-checkbox v-for="op in q.options" :key="op.key" :value="op.key">
                {{ op.key }}. {{ op.text }}
              </el-checkbox>
            </el-checkbox-group>
            <el-radio-group
              v-else-if="q.type === 'judge'"
              v-model="answers[q.id]"
              class="question__options"
              :disabled="submitted"
            >
              <el-radio value="true">正确</el-radio>
              <el-radio value="false">错误</el-radio>
            </el-radio-group>
            <el-input
              v-else-if="q.type === 'short'"
              v-model="answers[q.id]"
              type="textarea"
              :rows="6"
              :disabled="submitted"
              placeholder="请输入简答内容"
              class="question__textarea"
            />

            <div v-if="submitted" class="question__result">
              <template v-if="q.type === 'short'">
                <el-tag
                  :type="resultOf(q.id)?.awarded == null ? 'warning' : 'success'"
                  size="small"
                  effect="light"
                >{{ resultOf(q.id)?.awarded == null ? '待教师批改' : '已批改' }}</el-tag>
                <span class="dim">你的答案：{{ displayAnswer(q, resultOf(q.id)?.my_answer) || '未作答' }}</span>
                <span v-if="resultOf(q.id)?.awarded != null" class="dim">
                  得分：{{ resultOf(q.id).awarded }} / {{ q.score }}
                </span>
              </template>
              <template v-else>
                <el-tag
                  :type="resultTag(q.id)"
                  size="small"
                  effect="light"
                >{{ resultLabel(q) }}</el-tag>
                <span class="dim">你的答案：{{ displayAnswer(q, resultOf(q.id)?.my_answer) || '未作答' }}</span>
                <span class="dim">得分：{{ resultOf(q.id)?.awarded || 0 }} / {{ q.score }}</span>
              </template>
            </div>

            <div v-if="detail.reveal_answers" class="question__answer">
              <div>正确答案：{{ displayAnswer(q, q.answer) }}</div>
              <div v-if="q.analysis" class="question__analysis">解析：{{ q.analysis }}</div>
            </div>
          </div>

          <div v-if="!submitted" class="question-nav">
            <el-button :disabled="currentIndex === 0" @click="currentIndex -= 1">上一题</el-button>
            <el-button
              v-if="currentIndex < detail.questions.length - 1"
              type="primary"
              plain
              @click="currentIndex += 1"
            >下一题</el-button>
          </div>

          <div class="exam-actions">
            <template v-if="!submitted">
              <span v-if="remaining > 0" class="dim countdown">剩余 {{ countdownText }}，超时将自动提交</span>
              <el-button type="primary" :loading="submitting" @click="submit(false)">提交答卷</el-button>
            </template>
            <template v-else>
              <p v-if="!detail.reveal_answers" class="hint">答案与解析将在考试截止或教师关闭后展示。</p>
              <el-button @click="goBack">返回考试列表</el-button>
            </template>
          </div>
        </template>
      </template>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { examApi } from '../../api/exams'
import { countUnanswered } from '../../utils/exam'
import StateBlock from '../../components/StateBlock.vue'

const TYPE_LABELS = { single: '单选', multiple: '多选', judge: '判断', short: '简答' }
const route = useRoute()
const router = useRouter()
const detail = ref(null)
const answers = ref({})
const phase = ref('ready')
const currentIndex = ref(0)
const confirmed = ref(false)
const loading = ref(false)
const error = ref(false)
const starting = ref(false)
const submitting = ref(false)
const remaining = ref(0)
const violations = ref(0)
const copyCount = ref(0)
const pasteCount = ref(0)
const activeExamId = ref(null)
let activeClientId = ''
let timer = null
let heartbeatTimer = null
let autoSubmitted = false

const submitted = computed(() => !!detail.value?.my_record)
const hasSession = computed(() => !submitted.value && (detail.value?.questions?.length || 0) > 0)
const canStart = computed(() => (
  !!detail.value
  && !submitted.value
  && detail.value.status === 'published'
  && detail.value.can_start !== false
  && !detail.value.due_passed
))
const answeredCount = computed(() => {
  const questions = detail.value?.questions || []
  return questions.length - countUnanswered(questions, answers.value)
})
const countdownText = computed(() => {
  const total = Math.max(0, remaining.value)
  const hours = Math.floor(total / 3600)
  const minutes = String(Math.floor((total % 3600) / 60)).padStart(2, '0')
  const seconds = String(total % 60).padStart(2, '0')
  return hours ? `${hours}:${minutes}:${seconds}` : `${minutes}:${seconds}`
})
const phaseText = computed(() => {
  if (phase.value === 'ready') return '确认考试说明后显式开始，开始前不会显示试题'
  return submitted.value ? '答卷已提交，当前为只读结果' : '逐题作答，倒计时以服务端为准'
})

onMounted(load)
onBeforeUnmount(stopTimers)

async function load() {
  stopTimers()
  loading.value = true
  error.value = false
  try {
    const data = await examApi.myExam(route.params.id)
    detail.value = data
    currentIndex.value = 0
    confirmed.value = false
    initAnswers(data)
    phase.value = data.my_record ? 'result' : 'ready'
  } catch {
    detail.value = null
    error.value = true
  } finally {
    loading.value = false
  }
}

async function beginSession() {
  if (!confirmed.value) return ElMessage.warning('请先阅读并确认考试说明')
  if (!canStart.value || starting.value) return

  starting.value = true
  stopTimers()
  try {
    activeClientId = examClientId(detail.value.id)
    const session = await examApi.startExam(detail.value.id, activeClientId)
    activeExamId.value = detail.value.id
    remaining.value = session.remaining_seconds || 0
    violations.value = session.violations || 0
    copyCount.value = session.copy_count || 0
    pasteCount.value = session.paste_count || 0

    const data = await examApi.myExam(detail.value.id)
    detail.value = data
    initAnswers(data)
    currentIndex.value = 0
    autoSubmitted = false
    if (data.my_record) {
      phase.value = 'result'
      stopTimers()
    } else {
      phase.value = 'answering'
      startTimers()
    }
  } catch {
    stopTimers()
  } finally {
    starting.value = false
  }
}

function examClientId(examId) {
  const key = `itea_exam_client_${examId}`
  let value = localStorage.getItem(key)
  if (!value) {
    value = globalThis.crypto?.randomUUID?.()
      || `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`
    localStorage.setItem(key, value)
  }
  return value
}

function monitoringPayload() {
  return {
    client_id: activeClientId,
    violations: violations.value,
    copy_count: copyCount.value,
    paste_count: pasteCount.value,
  }
}

function startTimers() {
  clearTimers()
  document.removeEventListener('visibilitychange', onVisibility)
  document.removeEventListener('copy', onCopy)
  document.removeEventListener('paste', onPaste)
  timer = setInterval(() => {
    remaining.value = Math.max(0, remaining.value - 1)
    if (remaining.value === 0 && !autoSubmitted) {
      autoSubmitted = true
      ElMessage.warning('考试时间已到，正在自动提交')
      submit(true)
    }
  }, 1000)
  heartbeatTimer = setInterval(reportHeartbeat, 30000)
  document.addEventListener('visibilitychange', onVisibility)
  document.addEventListener('copy', onCopy)
  document.addEventListener('paste', onPaste)
}

function clearTimers() {
  if (timer) { clearInterval(timer); timer = null }
  if (heartbeatTimer) { clearInterval(heartbeatTimer); heartbeatTimer = null }
}

function stopTimers() {
  clearTimers()
  document.removeEventListener('visibilitychange', onVisibility)
  document.removeEventListener('copy', onCopy)
  document.removeEventListener('paste', onPaste)
  activeExamId.value = null
  activeClientId = ''
  autoSubmitted = false
  remaining.value = 0
  violations.value = 0
  copyCount.value = 0
  pasteCount.value = 0
}

function monitoringActive() {
  return phase.value === 'answering' && !submitted.value && activeExamId.value
}

function onVisibility() {
  if (document.hidden && monitoringActive()) {
    violations.value += 1
    reportHeartbeat()
  }
}

function onCopy() {
  if (!monitoringActive()) return
  copyCount.value += 1
  reportHeartbeat()
}

function onPaste() {
  if (!monitoringActive()) return
  pasteCount.value += 1
  reportHeartbeat()
}

async function reportHeartbeat() {
  if (!monitoringActive()) return
  try {
    const res = await examApi.heartbeat(activeExamId.value, monitoringPayload())
    remaining.value = res.remaining_seconds ?? remaining.value
  } catch {
    // 心跳失败不打断作答，下次心跳继续同步
  }
}

function initAnswers(data) {
  const init = {}
  const givenMap = {}
  ;(data.results || []).forEach((r) => { givenMap[r.question_id] = r.my_answer })
  for (const q of data.questions || []) {
    const given = givenMap[q.id] || ''
    init[q.id] = q.type === 'multiple' ? (given ? given.split(',') : []) : given
  }
  answers.value = init
}

function resultOf(questionId) {
  return (detail.value?.results || []).find((r) => r.question_id === questionId)
}

function resultLabel(q) {
  const result = resultOf(q.id)
  if (result?.correct) return '正确'
  if (q.type === 'multiple' && result?.awarded > 0) return '部分正确'
  return '错误'
}

function resultTag(questionId) {
  const result = resultOf(questionId)
  if (result?.correct) return 'success'
  return result?.awarded > 0 ? 'warning' : 'danger'
}

function displayAnswer(q, value) {
  if (!value) return ''
  if (q.type === 'judge') return value === 'true' ? '正确' : '错误'
  return value
}

async function submit(auto = false) {
  if (submitting.value || phase.value !== 'answering') return
  if (!auto) {
    const unanswered = countUnanswered(detail.value.questions, answers.value)
    const message = unanswered > 0
      ? `还有 ${unanswered} 道题未作答，提交后不可修改，确定提交答卷？`
      : '提交后不可修改，确定提交答卷？'
    try {
      await ElMessageBox.confirm(message, '提交确认', { type: 'warning' })
    } catch { return }
  }

  const payload = {}
  for (const q of detail.value.questions) {
    const value = answers.value[q.id]
    payload[q.id] = Array.isArray(value) ? value.join(',') : (value || '')
  }
  submitting.value = true
  try {
    const res = await examApi.submitExam(detail.value.id, payload, monitoringPayload())
    stopTimers()
    const extra = res.pending_manual ? `，${res.pending_manual} 道简答待教师批改` : ''
    ElMessage.success(`提交成功，客观题得分 ${res.score} / ${res.total_score}${extra}`)
    await load()
  } catch {
    // 请求拦截器已提示，保留答卷供手动重试
  } finally {
    submitting.value = false
  }
}

function goBack() {
  stopTimers()
  router.push({ name: 'student-exams' })
}

function typeLabel(t) {
  return TYPE_LABELS[t] || t
}

function typeTag(t) {
  return { single: '', multiple: 'success', judge: 'warning' }[t] || 'info'
}

function formatStart(t) {
  return t ? formatTime(t) : '发布后即可开始'
}

function formatTime(t) {
  if (!t) return '不限'
  return String(t).replace('T', ' ').slice(0, 16)
}
</script>

<style scoped>
.work-page { max-width: 960px; margin: 0 auto; }
.back-link { padding: 0; margin-bottom: var(--sp-2); }
.work-panel { min-height: 280px; }
.exam-intro { display: flex; flex-direction: column; gap: var(--sp-5); }
.work-meta { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); font-size: var(--fs-xs); }
.intro-block h3 { margin: 0 0 var(--sp-2); font-size: var(--fs-base); }
.intro-block p { margin: 0; padding: var(--sp-4); background: var(--bg-subtle); border-radius: var(--r-sm); line-height: var(--lh-base); white-space: pre-wrap; }
.exam-schedule { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--sp-3); margin: 0; }
.exam-schedule div { padding: var(--sp-3); border: 1px solid var(--border); border-radius: var(--r-sm); }
.exam-schedule dt { color: var(--text-secondary); font-size: var(--fs-xs); }
.exam-schedule dd { margin: var(--sp-1) 0 0; color: var(--text-primary); }
.confirm-check { align-self: flex-start; }
.intro-actions { display: flex; justify-content: flex-end; gap: var(--sp-3); }
.countdown { font-variant-numeric: tabular-nums; }
.result-summary { margin: var(--sp-4) 0; padding: var(--sp-4); background: var(--bg-subtle); border-radius: var(--r-sm); }
.result-score { font-size: 36px; font-weight: 700; color: var(--color-primary); }
.result-total { color: var(--text-secondary); }
.result-summary p { margin: var(--sp-2) 0 0; color: var(--text-secondary); font-size: var(--fs-sm); }
.answer-progress { display: flex; justify-content: space-between; margin: var(--sp-4) 0; color: var(--text-secondary); font-size: var(--fs-sm); }
.question { padding: var(--sp-4) 0; }
.question__head { display: flex; align-items: baseline; gap: var(--sp-2); }
.question__no { color: var(--text-secondary); font-size: var(--fs-sm); }
.question__stem { flex: 1; color: var(--text-primary); font-size: var(--fs-base); line-height: var(--lh-base); overflow-wrap: anywhere; }
.question__score { flex-shrink: 0; color: var(--text-secondary); font-size: var(--fs-xs); }
.question__options { display: flex; flex-direction: column; align-items: flex-start; gap: 8px; margin: var(--sp-4) 0 0 24px; }
.question__textarea { margin: var(--sp-4) 0 0 24px; width: calc(100% - 24px); }
.question__result { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); margin: var(--sp-3) 0 0 24px; font-size: var(--fs-xs); }
.question__answer { margin: var(--sp-3) 0 0 24px; padding: var(--sp-3); color: var(--text-primary); background: var(--bg-subtle); border-radius: var(--r-sm); font-size: var(--fs-xs); }
.question__analysis { margin-top: var(--sp-1); color: var(--text-secondary); }
.question-nav { display: flex; justify-content: space-between; margin-top: var(--sp-3); }
.exam-actions { display: flex; align-items: center; justify-content: flex-end; flex-wrap: wrap; gap: var(--sp-3); padding-top: var(--sp-4); border-top: 1px solid var(--border); }
.dim { color: var(--text-placeholder); }
.hint { margin: 0; color: var(--text-secondary); font-size: var(--fs-xs); }
@media (max-width: 640px) {
  .exam-schedule { grid-template-columns: 1fr; }
  .question__head { flex-wrap: wrap; }
  .question__stem { flex-basis: calc(100% - 48px); }
}
</style>
