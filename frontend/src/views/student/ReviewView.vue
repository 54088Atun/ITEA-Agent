<template>
  <div class="page">
    <div class="page-head">
      <div class="page-head__main">
        <h2 class="page-title">复习计划</h2>
        <p class="page-sub">按遗忘曲线为每道错题安排 6 轮复习，完成后自动推下一轮</p>
      </div>
      <div class="page-head__actions">
        <el-select v-model="courseId" placeholder="选择课程" filterable style="width: 220px" @change="load">
          <el-option v-for="c in courses" :key="c.id" :label="c.name" :value="c.id" />
        </el-select>
        <el-radio-group v-model="statusFilter" @change="load" :disabled="!courseId">
          <el-radio-button value="pending">待复习</el-radio-button>
          <el-radio-button value="done">已完成</el-radio-button>
          <el-radio-button value="all">全部</el-radio-button>
        </el-radio-group>
        <el-button @click="load" :disabled="!courseId">
          <el-icon><Refresh /></el-icon> 刷新
        </el-button>
      </div>
    </div>

    <div v-if="!courseId" class="panel">
      <div class="empty-state">请先在右上角选择一门课程</div>
    </div>

    <div v-else class="page__body">
      <div v-if="stats" class="kpi-grid review-stats">
        <div class="kpi">
          <div class="kpi__label">待复习</div>
          <div class="kpi__value">{{ stats.due_review_count }}<span class="kpi__unit">项</span></div>
          <div class="kpi__hint">已到复习时间的计划</div>
        </div>
        <div class="kpi">
          <div class="kpi__label">累计复习</div>
          <div class="kpi__value">{{ stats.completed_review_count }}<span class="kpi__unit">项</span></div>
          <div class="kpi__hint">已完成全部轮次的计划</div>
        </div>
        <div class="kpi">
          <div class="kpi__label">错题记录</div>
          <div class="kpi__value">{{ stats.wrong_question_count }}<span class="kpi__unit">道</span></div>
          <div class="kpi__hint">本课程累计收录</div>
        </div>
      </div>

      <div v-if="error" class="panel">
        <StateBlock state="error" @retry="load" />
      </div>

      <div v-else-if="loading && !plans.length" class="plan-grid">
        <SkeletonCard v-for="n in 4" :key="n" :rows="3" />
      </div>

      <div v-else-if="!plans.length" class="panel">
        <StateBlock
          state="empty"
          :title="statusFilter === 'done' ? '还没有已完成的复习计划' : '暂无复习计划'"
          hint="做错题目后会自动排程"
        />
      </div>

      <div v-else class="plan-grid">
        <article
          v-for="p in plans"
          :key="p.id"
          :ref="(el) => setPlanRef(el, p)"
          :class="['plan', {
            'plan--done': p.status === 'done',
            'plan--target': p.wrong_question_id === targetWrongId,
          }]"
        >
          <header class="plan__head">
            <div class="plan__title">
              错题 #{{ p.wrong_question_id }}
              <span v-if="p.wrong_question_id === targetWrongId" class="plan__target">已定位</span>
              <span v-else class="plan__sub">复习计划</span>
            </div>
            <el-tag :type="p.status === 'done' ? 'success' : 'warning'" size="small" effect="light">
              {{ p.status === 'done' ? '已完成' : '待复习' }}
            </el-tag>
          </header>

          <section class="review-section">
            <div class="review-label">题目内容</div>
            <div
              v-if="p.question_content"
              class="review-content md-body"
              v-html="renderMarkdown(p.question_content)"
            ></div>
            <div v-else class="review-content review-content--empty">未获取到对应题文</div>
          </section>
          <section v-if="hasValue(p.my_answer)" class="review-section">
            <div class="review-label">我的作答</div>
            <div class="review-content review-answer">{{ p.my_answer }}</div>
          </section>
          <section v-if="hasValue(p.correct_answer)" class="review-section">
            <div class="review-label">参考答案</div>
            <div class="review-content review-answer">{{ p.correct_answer }}</div>
          </section>
          <section v-if="hasValue(p.analysis)" class="review-section">
            <div class="review-label">答案解析</div>
            <div class="review-content md-body" v-html="renderMarkdown(p.analysis)"></div>
          </section>

          <div class="plan__meta">
            <span class="plan__meta-item">
              <el-icon><Clock /></el-icon>
              下次复习 {{ formatTime(p.next_review_at) }}
            </span>
            <span class="plan__meta-item">
              <el-icon><DataLine /></el-icon>
              已复习 {{ p.review_count }} 轮 · 间隔 {{ p.interval_days }} 天
            </span>
          </div>

          <div class="plan__progress">
            <el-progress
              :percentage="Math.min((p.review_count / 6) * 100, 100)"
              :status="p.status === 'done' ? 'success' : ''"
              :stroke-width="8"
            />
            <span class="plan__round">第 {{ p.review_count || 0 }} / 6 轮</span>
          </div>

          <footer class="plan__foot">
            <span class="plan__hint">遗忘曲线 6 轮复习</span>
            <el-button
              v-if="p.status !== 'done'"
              type="success"
              size="small"
              :loading="completingId === p.id"
              @click="complete(p)"
            >
              <el-icon><Check /></el-icon> 完成本轮复习
            </el-button>
          </footer>
        </article>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, nextTick, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { studentApi } from '../../api/student'
import { courseApi } from '../../api/course'
import { renderMarkdown } from '../../utils/markdown'
import SkeletonCard from '../../components/SkeletonCard.vue'
import StateBlock from '../../components/StateBlock.vue'

const route = useRoute()
const courses = ref([])
const courseId = ref(null)
const plans = ref([])
const stats = ref(null)
const statusFilter = ref('pending')
const loading = ref(false)
const error = ref(false)
const completingId = ref(null)
const planElements = new Map()

const targetWrongId = computed(() => {
  const id = Number(route.query.wrong_question_id)
  return Number.isInteger(id) && id > 0 ? id : null
})

onMounted(async () => {
  try {
    const data = await courseApi.list()
    courses.value = Array.isArray(data) ? data : []
    if (courses.value.length) {
      const requestedId = Number(route.query.course_id)
      const requestedCourse = courses.value.find((course) => course.id === requestedId)
      if (requestedCourse) {
        courseId.value = requestedCourse.id
      } else {
        // 默认选中已有复习计划的课程,避免首屏空白
        let chosen = courses.value[0]
        for (const course of courses.value) {
          try {
            const rows = await studentApi.reviewPlans(course.id)
            if (rows.length) { chosen = course; break }
          } catch { /* ignore */ }
        }
        courseId.value = chosen.id
      }
      if (targetWrongId.value) statusFilter.value = 'all'
      await load()
    }
  } catch { /* 拦截器已提示 */ }
})

watch(() => route.query.course_id, (value) => {
  const requestedId = Number(value)
  if (!requestedId || requestedId === courseId.value) return
  if (!courses.value.some((course) => course.id === requestedId)) return
  courseId.value = requestedId
  plans.value = []
  load()
})

watch(targetWrongId, (value) => {
  if (!value) return
  if (!plans.value.some((plan) => plan.wrong_question_id === value)) {
    statusFilter.value = 'all'
    load()
  } else {
    locateTarget()
  }
})

async function load() {
  if (!courseId.value) return
  loading.value = true
  error.value = false
  try {
    const [planResult, wrongResult, statsResult] = await Promise.allSettled([
      studentApi.reviewPlans(courseId.value, statusFilter.value),
      studentApi.wrongQuestions(courseId.value, 200),
      studentApi.learningStats({ courseId: courseId.value }),
    ])
    if (planResult.status === 'fulfilled' && wrongResult.status === 'fulfilled') {
      const wrongMap = new Map(
        (Array.isArray(wrongResult.value) ? wrongResult.value : []).map((item) => [item.id, item]),
      )
      plans.value = (Array.isArray(planResult.value) ? planResult.value : []).map((plan) => {
        const wrong = wrongMap.get(plan.wrong_question_id)
        return {
          ...plan,
          question_content: wrong?.question_content || '',
          error_type: wrong?.error_type,
        }
      })
    } else {
      plans.value = []
      error.value = true
    }
    stats.value = statsResult.status === 'fulfilled' ? statsResult.value : null
    await locateTarget()
  } finally {
    loading.value = false
  }
}

function setPlanRef(element, plan) {
  if (element) planElements.set(plan.wrong_question_id, element)
  else planElements.delete(plan.wrong_question_id)
}

async function locateTarget() {
  if (!targetWrongId.value) return
  await nextTick()
  const element = planElements.get(targetWrongId.value)
  element?.scrollIntoView?.({ behavior: 'smooth', block: 'center' })
}

async function complete(plan) {
  completingId.value = plan.id
  try {
    const res = await studentApi.completeReviewPlan(plan.id)
    if (res.status === 'done') {
      ElMessage.success('恭喜！该错题已完成全部复习轮次')
    } else {
      ElMessage.success(`已记录！下一轮复习时间：${formatTime(res.next_review_at)}`)
    }
    await load()
  } catch { /* 拦截器已提示 */ } finally {
    completingId.value = null
  }
}

function hasValue(value) {
  return value !== null && value !== undefined
}

function formatTime(t) {
  if (!t) return '-'
  return new Date(t).toLocaleString('zh-CN', { hour12: false })
}
</script>

<style scoped>
.page__body { display: flex; flex-direction: column; gap: var(--sp-4); min-height: 200px; }
.review-stats { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.plan-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(360px, 1fr));
  gap: var(--sp-4);
  align-items: start;
}
.plan {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  padding: var(--sp-5);
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--r-md);
  box-shadow: var(--shadow-xs);
  transition: box-shadow var(--dur) var(--ease), border-color var(--dur) var(--ease);
}
.plan:hover { box-shadow: var(--shadow-sm); }
.plan--done { opacity: 0.78; }
.plan--target { border-color: var(--color-primary); box-shadow: 0 0 0 2px var(--color-primary-soft); }
.plan__head { display: flex; align-items: center; justify-content: space-between; gap: var(--sp-3); }
.plan__title {
  font-family: var(--font-serif);
  font-size: var(--fs-md);
  font-weight: 600;
  color: var(--text-primary);
}
.plan__sub, .plan__target {
  font-family: var(--font-sans);
  font-size: var(--fs-xs);
  font-weight: 400;
  margin-left: var(--sp-2);
}
.plan__sub { color: var(--text-secondary); }
.plan__target { color: var(--color-primary); }
.review-section { min-width: 0; }
.review-label { margin-bottom: var(--sp-1); color: var(--text-secondary); font-size: var(--fs-xs); font-weight: 600; }
.review-content {
  padding: var(--sp-2) var(--sp-3);
  overflow-wrap: anywhere;
  color: var(--text-primary);
  background: var(--bg-subtle);
  border-radius: var(--r-sm);
  font-size: var(--fs-sm);
  line-height: 1.7;
}
.review-answer { white-space: pre-wrap; }
.review-content--empty { color: var(--text-placeholder); }
.plan__meta { display: flex; flex-direction: column; gap: var(--sp-1); }
.plan__meta-item { display: flex; align-items: center; gap: var(--sp-2); font-size: var(--fs-sm); color: var(--text-secondary); }
.plan__progress { display: flex; align-items: center; gap: var(--sp-3); }
.plan__progress :deep(.el-progress) { flex: 1; }
.plan__round { flex-shrink: 0; font-size: var(--fs-xs); color: var(--text-placeholder); }
.plan__foot { display: flex; align-items: center; justify-content: space-between; gap: var(--sp-3); padding-top: var(--sp-3); border-top: 1px solid var(--border); }
.plan__hint { font-size: var(--fs-xs); color: var(--text-placeholder); }
@media (max-width: 600px) {
  .plan-grid, .review-stats { grid-template-columns: 1fr; }
}
</style>
