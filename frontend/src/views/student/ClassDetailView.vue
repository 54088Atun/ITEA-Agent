<template>
  <div class="page">
    <div class="page-head">
      <div class="page-head__main">
        <el-button link class="back-link" @click="router.push({ name: 'student-classes' })">
          <el-icon><ArrowLeft /></el-icon> 返回我的班级
        </el-button>
        <h2 class="page-title">{{ classroom?.name || '班级详情' }}</h2>
        <p class="page-sub">
          {{ classroom?.teacher_name || '班级学习枢纽' }} · {{ classroom?.semester || '未设置学期' }}
        </p>
      </div>
      <div v-if="classroom" class="page-head__actions">
        <el-tag size="small" effect="light">{{ roleLabel(classroom.my_role) }}</el-tag>
        <el-tag v-if="classroom.status" :type="classroom.status === 'active' ? 'success' : 'info'" size="small" effect="light">
          {{ classroom.status === 'active' ? '进行中' : '已归档' }}
        </el-tag>
      </div>
    </div>

    <div v-if="loading" class="panel">
      <SkeletonTable :rows="6" :cols="4" />
    </div>
    <StateBlock
      v-else-if="loadError"
      state="error"
      :title="errorTitle"
      :hint="errorHint"
      action-label="重新加载"
      @retry="load"
    />

    <div v-else class="hub">
      <section class="panel">
        <div class="panel__head">
          <span class="panel__title">我的学习统计</span>
          <el-button link type="primary" :loading="statsLoading" @click="loadStats">刷新</el-button>
        </div>
        <div class="panel__body">
          <SkeletonCard v-if="statsLoading && !stats" :rows="2" />
          <StateBlock
            v-else-if="statsError"
            state="error"
            title="学习统计加载失败"
            action-label="重试"
            @retry="loadStats"
          />
          <div v-else class="kpi-grid">
            <div class="kpi">
              <div class="kpi__label">覆盖课程</div>
              <div class="kpi__value">{{ displayMetric(courseCount) }}</div>
              <div class="kpi__hint">当前班级课程</div>
            </div>
            <div class="kpi">
              <div class="kpi__label">作业完成率</div>
              <div class="kpi__value">{{ displayMetric(assignmentCompletion, '%') }}</div>
              <div class="kpi__hint">已提交 {{ displayMetric(assignmentSubmitted) }} / {{ displayMetric(assignmentTotal) }}</div>
            </div>
            <div class="kpi">
              <div class="kpi__label">考试完成率</div>
              <div class="kpi__value">{{ displayMetric(examCompletion, '%') }}</div>
              <div class="kpi__hint">平均分 {{ displayMetric(examAverageScore) }}</div>
            </div>
            <div class="kpi">
              <div class="kpi__label">错题 / 到期复习</div>
              <div class="kpi__value">{{ displayMetric(wrongTotal) }}<span class="kpi__unit"> / {{ displayMetric(reviewDue) }}</span></div>
              <div class="kpi__hint">已完成复习 {{ displayMetric(reviewCompleted) }} 项</div>
            </div>
            <div class="kpi">
              <div class="kpi__label">面试记录</div>
              <div class="kpi__value">{{ displayMetric(interviewTotal) }}</div>
              <div class="kpi__hint">平均得分 {{ displayMetric(interviewAverageScore) }}</div>
            </div>
            <div class="kpi">
              <div class="kpi__label">平均掌握度</div>
              <div class="kpi__value">{{ displayMetric(masteryAverage, '%') }}</div>
              <div class="kpi__hint">基于知识点掌握记录</div>
            </div>
          </div>
        </div>
      </section>

      <section class="panel">
        <div class="panel__head">
          <span class="panel__title">班级课程</span>
          <span class="panel__meta">共 {{ courses.length }} 门，点击进入课程学习</span>
        </div>
        <div class="panel__body">
          <div v-if="courses.length" class="course-grid">
            <article
              v-for="course in courses"
              :key="course.id"
              class="course-card"
              role="button"
              tabindex="0"
              @click="openCourse(course)"
              @keyup.enter="openCourse(course)"
              @keyup.space.prevent="openCourse(course)"
            >
              <div class="course-card__head">
                <span class="course-card__icon"><el-icon><Reading /></el-icon></span>
                <div class="course-card__title">
                  <h3>{{ course.name }}</h3>
                  <span>{{ course.code || '暂无课程代码' }} · {{ course.semester || classroom?.semester || '未设置学期' }}</span>
                </div>
                <el-icon class="course-card__arrow"><ArrowRight /></el-icon>
              </div>
              <p>{{ course.syllabus || '查看课程大纲、知识点与学习资料' }}</p>
              <el-progress
                v-if="course.overall_progress !== undefined"
                :percentage="Math.max(0, Math.min(100, Number(course.overall_progress) || 0))"
                :stroke-width="8"
              />
              <span v-else class="course-card__teacher">授课教师：{{ course.teacher_name || '—' }}</span>
            </article>
          </div>
          <StateBlock v-else state="empty" title="班级暂未关联课程" hint="教师关联课程后会显示在这里" />
        </div>
      </section>

      <section class="panel">
        <div class="panel__head">
          <span class="panel__title">我的待办</span>
          <span class="panel__meta">待交 {{ ownSummary.pending_assignments }} · 待考 {{ ownSummary.pending_exams }} · 到期复习 {{ ownSummary.due_reviews }}</span>
        </div>
        <div class="panel__body">
          <SkeletonCard v-if="overviewLoading && !overview" :rows="3" />
          <StateBlock
            v-else-if="overviewError"
            state="error"
            title="待办加载失败"
            action-label="重试"
            @retry="loadOverview"
          />
          <div v-else-if="todoItems.length" class="todo-list">
            <article v-for="item in todoItems" :key="item.key" class="todo-item">
              <el-tag :type="todoTag(item.type)" size="small" effect="light">{{ todoLabel(item.type) }}</el-tag>
              <div class="todo-item__main">
                <strong>{{ item.title }}</strong>
                <span>{{ item.course_name }} · {{ item.due_at ? `截止 ${formatTime(item.due_at)}` : '请按计划完成' }}</span>
              </div>
              <el-tag v-if="item.overdue" type="danger" size="small" effect="plain">已逾期</el-tag>
              <el-button size="small" plain type="primary" @click="openTodo(item)">去处理</el-button>
            </article>
          </div>
          <StateBlock v-else state="empty" title="当前没有待办" hint="班级课程任务完成后会在这里更新" />
        </div>
      </section>

      <div class="info-grid">
        <section class="panel">
          <div class="panel__head"><span class="panel__title">班级信息</span></div>
          <div class="panel__body">
            <el-descriptions :column="1" border size="small">
              <el-descriptions-item label="班级名称">{{ classroom?.name || '—' }}</el-descriptions-item>
              <el-descriptions-item label="班主任">{{ classroom?.teacher_name || '—' }}</el-descriptions-item>
              <el-descriptions-item label="我的角色">{{ roleLabel(classroom?.my_role) }}</el-descriptions-item>
              <el-descriptions-item label="班级人数">
                {{ classroom?.member_count ?? '—' }}<template v-if="classroom?.max_students != null"> / {{ classroom.max_students }}</template>
              </el-descriptions-item>
              <el-descriptions-item label="班级说明">{{ classroom?.description || '暂无说明' }}</el-descriptions-item>
            </el-descriptions>
          </div>
        </section>

        <section class="panel">
          <div class="panel__head">
            <span class="panel__title">班级公告</span>
            <span class="panel__meta">{{ announcements.length }} 条</span>
          </div>
          <div class="panel__body">
            <div v-if="announcements.length" class="announcement-list">
              <article v-for="item in announcements" :key="item.id" class="announcement">
                <div class="announcement__head">
                  <strong>{{ item.author_name || '班级教师' }}</strong>
                  <span>{{ formatTime(item.created_at) }}</span>
                </div>
                <p>{{ item.content }}</p>
              </article>
            </div>
            <StateBlock v-else state="empty" title="暂无班级公告" />
          </div>
        </section>
      </div>

      <section class="panel">
        <div class="panel__head">
          <span class="panel__title">班级同学</span>
          <span class="panel__meta">按姓名或邮箱查找</span>
        </div>
        <div class="panel__body">
          <div class="member-search">
            <el-input
              v-model="memberKeyword"
              clearable
              placeholder="输入同学姓名 / 邮箱"
              style="max-width: 360px"
              @keyup.enter="searchClassmates"
            >
              <template #prefix><el-icon><Search /></el-icon></template>
            </el-input>
            <el-button type="primary" :loading="memberSearching" @click="searchClassmates">查找同学</el-button>
          </div>
          <StateBlock
            v-if="memberSearchError"
            state="error"
            title="同学搜索失败"
            action-label="重试"
            @retry="searchClassmates"
          />
          <el-table v-else-if="memberResults.length" :data="memberResults" size="small" class="member-table">
            <el-table-column prop="name" label="姓名" min-width="110" />
            <el-table-column prop="email" label="邮箱" min-width="180" show-overflow-tooltip />
            <el-table-column label="角色" width="110">
              <template #default="{ row }">{{ roleLabel(row.role) }}</template>
            </el-table-column>
            <el-table-column label="头衔" min-width="110">
              <template #default="{ row }">{{ row.title || '—' }}</template>
            </el-table-column>
          </el-table>
          <StateBlock v-else-if="memberSearched" state="empty" title="未找到匹配的同学" hint="请尝试更换姓名或邮箱关键词" />
          <p v-else class="member-hint">可查找本班公开成员信息，不展示他人学情。</p>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { classroomApi } from '../../api/classroom'
import { studentApi } from '../../api/student'
import SkeletonCard from '../../components/SkeletonCard.vue'
import SkeletonTable from '../../components/SkeletonTable.vue'
import StateBlock from '../../components/StateBlock.vue'

const route = useRoute()
const router = useRouter()
const classId = computed(() => Number(route.params.id))
const loading = ref(true)
const loadError = ref(null)
const classroom = ref(null)
const courses = ref([])
const announcements = ref([])
const stats = ref(null)
const statsLoading = ref(false)
const statsError = ref(false)
const overview = ref(null)
const overviewLoading = ref(false)
const overviewError = ref(false)
const memberKeyword = ref('')
const memberResults = ref([])
const memberSearching = ref(false)
const memberSearched = ref(false)
const memberSearchError = ref(false)

const ROLE_LABELS = {
  head_teacher: '班主任', teacher: '任课教师', monitor: '班长',
  representative: '课代表', student: '普通学生', custom: '自定义',
}

const errorStatus = computed(() => loadError.value?.response?.status)
const errorTitle = computed(() => {
  if (errorStatus.value === 403) return '暂无权限查看该班级'
  if (errorStatus.value === 404) return '班级不存在或已不可用'
  return '班级详情加载失败'
})
const errorHint = computed(() => errorStatus.value === 403
  ? '你可能尚未加入该班级，或班级访问权限已调整'
  : '请检查网络连接后重试')

onMounted(load)
watch(() => route.params.id, (value, oldValue) => {
  if (value !== oldValue && route.name === 'student-class-detail') load()
})

async function load() {
  loading.value = true
  loadError.value = null
  classroom.value = null
  stats.value = null
  overview.value = null
  memberKeyword.value = ''
  memberResults.value = []
  memberSearched.value = false
  memberSearchError.value = false
  try {
    const data = await classroomApi.studentDetail(classId.value)
    classroom.value = data.classroom || data.class || data.class_info || data
    courses.value = asArray(data.courses)
    announcements.value = asArray(data.announcements)
    await Promise.all([loadStats(), loadOverview()])
  } catch (err) {
    loadError.value = err
  } finally {
    loading.value = false
  }
}

async function loadStats() {
  statsLoading.value = true
  statsError.value = false
  try {
    stats.value = await studentApi.learningStats({ classId: classId.value })
  } catch {
    statsError.value = true
  } finally {
    statsLoading.value = false
  }
}

async function loadOverview() {
  overviewLoading.value = true
  overviewError.value = false
  try {
    overview.value = await studentApi.learningOverview()
  } catch {
    overviewError.value = true
  } finally {
    overviewLoading.value = false
  }
}

function asArray(value) {
  if (Array.isArray(value)) return value
  return Array.isArray(value?.items) ? value.items : []
}

function statNumber(key) {
  const value = stats.value?.[key]
  return value !== null && value !== '' && Number.isFinite(Number(value)) ? Number(value) : null
}

const courseCount = computed(() => statNumber('course_count'))
const assignmentTotal = computed(() => statNumber('assignment_total'))
const assignmentSubmitted = computed(() => statNumber('assignment_submitted'))
const assignmentCompletion = computed(() => statNumber('assignment_completion_rate'))
const examCompletion = computed(() => statNumber('exam_completion_rate'))
const examAverageScore = computed(() => statNumber('exam_average_score'))
const wrongTotal = computed(() => statNumber('wrong_question_count'))
const reviewDue = computed(() => statNumber('due_review_count'))
const reviewCompleted = computed(() => statNumber('completed_review_count'))
const interviewTotal = computed(() => statNumber('interview_count'))
const interviewAverageScore = computed(() => statNumber('interview_average_score'))
const masteryAverage = computed(() => statNumber('average_mastery'))

const ownSnapshots = computed(() => {
  const ids = new Set(courses.value.map((course) => Number(course.id)))
  return (overview.value?.courses || []).filter((item) => ids.has(Number(item.course?.id)))
})
const ownSummary = computed(() => ownSnapshots.value.reduce((sum, item) => ({
  pending_assignments: sum.pending_assignments + (item.pending_assignments?.count || 0),
  pending_exams: sum.pending_exams + (item.pending_exams?.count || 0),
  due_reviews: sum.due_reviews + (item.due_reviews?.count || 0),
}), { pending_assignments: 0, pending_exams: 0, due_reviews: 0 }))
const todoItems = computed(() => {
  const items = []
  for (const snapshot of ownSnapshots.value) {
    const course = snapshot.course || {}
    for (const [type, group] of [['assignment', snapshot.pending_assignments], ['exam', snapshot.pending_exams]]) {
      for (const task of group?.items || []) {
        items.push({
          ...task, type, key: `${type}-${course.id}-${task.id}`,
          course_id: course.id, course_name: course.name || '课程',
        })
      }
    }
    if (snapshot.due_reviews?.count) {
      items.push({
        id: 'review', type: 'review', key: `review-${course.id}`,
        title: `完成到期错题复习（${snapshot.due_reviews.count} 项）`,
        due_at: snapshot.due_reviews.next_at, course_id: course.id, course_name: course.name || '课程',
      })
    }
  }
  return items.sort((a, b) => Number(b.overdue) - Number(a.overdue)
    || new Date(a.due_at || '2999-12-31') - new Date(b.due_at || '2999-12-31'))
})

async function searchClassmates() {
  const keyword = memberKeyword.value.trim()
  if (!keyword) return ElMessage.warning('请输入同学姓名或邮箱')
  memberSearching.value = true
  memberSearchError.value = false
  try {
    const data = await classroomApi.searchMembers(classId.value, keyword)
    memberResults.value = asArray(data)
    memberSearched.value = true
  } catch {
    memberResults.value = []
    memberSearched.value = true
    memberSearchError.value = true
  } finally {
    memberSearching.value = false
  }
}

function displayMetric(value, suffix = '') {
  return value === null || value === undefined ? '—' : `${value}${suffix}`
}
function roleLabel(role) { return ROLE_LABELS[role] || role || '学生' }
function formatTime(value) { return value ? String(value).replace('T', ' ').slice(0, 16) : '—' }
function todoLabel(type) { return { assignment: '作业', exam: '考试', review: '复习' }[type] }
function todoTag(type) { return { assignment: 'warning', exam: 'danger', review: 'success' }[type] }
function openCourse(course) { router.push({ name: 'student-course-detail', params: { id: course.id } }) }
function openTodo(item) {
  const path = { assignment: '/student/assignments', exam: '/student/exams', review: '/student/review' }[item.type]
  router.push({ path, query: { course_id: item.course_id } })
}
</script>

<style scoped>
.back-link { padding: 0; margin-bottom: var(--sp-1); color: var(--text-secondary); }
.hub { display: flex; flex-direction: column; gap: var(--sp-4); }
.panel__meta { margin-left: auto; color: var(--text-secondary); font-size: var(--fs-xs); }
.course-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(270px, 1fr)); gap: var(--sp-3); }
.course-card {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  padding: var(--sp-4);
  border: 1px solid var(--border);
  border-radius: var(--r-md);
  background: var(--bg-card);
  cursor: pointer;
  transition: border-color var(--dur) var(--ease), transform var(--dur) var(--ease);
}
.course-card:hover { border-color: var(--brand-300); transform: translateY(-2px); }
.course-card:focus-visible { outline: 2px solid var(--color-primary); outline-offset: 2px; }
.course-card__head { display: flex; align-items: flex-start; gap: var(--sp-3); }
.course-card__icon {
  display: inline-flex; align-items: center; justify-content: center;
  width: 34px; height: 34px; flex: none; border-radius: var(--r-sm);
  color: var(--color-primary); background: var(--color-primary-wash);
}
.course-card__title { flex: 1; min-width: 0; }
.course-card__title h3 { margin: 0 0 3px; color: var(--text-primary); font-size: var(--fs-base); }
.course-card__title span { color: var(--text-secondary); font-size: var(--fs-xs); }
.course-card__arrow { color: var(--text-placeholder); }
.course-card p {
  min-height: 42px; margin: 0; color: var(--text-secondary); font-size: var(--fs-xs); line-height: 1.7;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
}
.course-card__teacher { color: var(--text-secondary); font-size: var(--fs-xs); }
.todo-list { display: flex; flex-direction: column; }
.todo-item { display: flex; align-items: center; gap: var(--sp-3); padding: var(--sp-3) 0; border-bottom: 1px solid var(--border); }
.todo-item:last-child { border-bottom: 0; }
.todo-item__main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
.todo-item__main strong { color: var(--text-primary); font-size: var(--fs-sm); }
.todo-item__main span { color: var(--text-secondary); font-size: var(--fs-xs); }
.info-grid { display: grid; grid-template-columns: minmax(280px, .85fr) minmax(340px, 1.15fr); gap: var(--sp-4); align-items: start; }
.announcement-list { display: flex; flex-direction: column; gap: var(--sp-3); }
.announcement { padding: var(--sp-3); border: 1px solid var(--border); border-radius: var(--r-sm); background: var(--bg-subtle); }
.announcement__head { display: flex; justify-content: space-between; gap: var(--sp-3); color: var(--text-secondary); font-size: var(--fs-xs); }
.announcement p { margin: var(--sp-2) 0 0; color: var(--text-primary); font-size: var(--fs-sm); line-height: 1.7; white-space: pre-wrap; }
.member-search { display: flex; align-items: center; gap: var(--sp-2); }
.member-table { margin-top: var(--sp-4); }
.member-hint { margin: var(--sp-3) 0 0; color: var(--text-secondary); font-size: var(--fs-xs); }
@media (max-width: 900px) { .info-grid { grid-template-columns: 1fr; } }
@media (max-width: 640px) {
  .todo-item { align-items: flex-start; flex-wrap: wrap; }
  .todo-item__main { flex-basis: calc(100% - 70px); }
  .panel__meta { display: none; }
}
</style>
