<template>
  <div class="page">
    <div class="page-head">
      <div class="page-head__main">
        <h2 class="page-title">我的课程</h2>
        <p class="page-sub">集中查看已选课程，按课程进入资料、任务与学情</p>
      </div>
      <div class="page-head__actions">
        <el-button :loading="loading" @click="load"><el-icon><Refresh /></el-icon> 刷新</el-button>
      </div>
    </div>

    <div class="filter-bar course-filters">
      <el-input
        v-model="filters.keyword"
        clearable
        placeholder="搜索课程名称 / 代码"
        style="max-width: 280px"
        @keyup.enter="load"
        @clear="load"
      >
        <template #prefix><el-icon><Search /></el-icon></template>
      </el-input>
      <el-select v-model="filters.semester" clearable placeholder="全部学期" style="width: 160px" @change="load">
        <el-option v-for="item in semesterOptions" :key="item" :label="item" :value="item" />
      </el-select>
      <el-select v-model="filters.classId" clearable filterable placeholder="全部班级" style="width: 190px" @change="load">
        <el-option v-for="item in classOptions" :key="item.id" :label="item.name" :value="item.id" />
      </el-select>
      <el-button type="primary" @click="load">查询</el-button>
      <el-button v-if="hasFilters" @click="resetFilters">重置</el-button>
      <div class="filter-bar__spacer"></div>
      <span class="filter-bar__count">{{ courses.length }} 门课程</span>
    </div>

    <div v-if="loading && !courses.length" class="course-grid">
      <SkeletonCard v-for="n in 6" :key="n" :rows="3" />
    </div>
    <div v-else-if="error" class="panel">
      <StateBlock state="error" title="课程加载失败" action-label="重新加载" @retry="load" />
    </div>
    <div v-else-if="courses.length" class="course-grid" v-loading="loading">
      <article
        v-for="course in courses"
        :key="course.id"
        class="course-card"
        role="button"
        tabindex="0"
        :aria-label="`进入课程 ${course.name}`"
        @click="openCourse(course)"
        @keyup.enter="openCourse(course)"
        @keyup.space.prevent="openCourse(course)"
      >
        <header class="course-card__head">
          <span class="course-card__seal"><el-icon><Reading /></el-icon></span>
          <div class="course-card__heading">
            <h3>{{ course.name }}</h3>
            <span>{{ course.code || '暂无课程代码' }}</span>
          </div>
          <el-tag size="small" effect="light">{{ course.semester || '未设置学期' }}</el-tag>
        </header>

        <p class="course-card__syllabus">{{ course.syllabus || '进入课程查看教学大纲、知识点与资料' }}</p>

        <div class="course-card__classes">
          <template v-if="course.classes?.length">
            <el-tag v-for="item in course.classes.slice(0, 2)" :key="item.id" size="small" type="info" effect="plain">
              {{ item.name }}
            </el-tag>
            <span v-if="course.classes.length > 2">等 {{ course.classes.length }} 个班级</span>
          </template>
          <span v-else>已选课程</span>
        </div>

        <div v-if="course.overall_progress !== undefined" class="course-card__progress">
          <span>学习进度</span>
          <el-progress
            :percentage="progressOf(course)"
            :stroke-width="8"
          />
        </div>
        <footer class="course-card__foot">
          <span>查看课程学习空间</span>
          <el-icon><ArrowRight /></el-icon>
        </footer>
      </article>
    </div>
    <div v-else class="panel">
      <StateBlock
        state="empty"
        :title="hasFilters ? '没有符合条件的课程' : '还没有已选课程'"
        :hint="hasFilters ? '可调整关键词、学期或班级筛选' : '先加入班级，班级关联课程后会出现在这里'"
        :action-label="hasFilters ? '清除筛选' : '重新加载'"
        @retry="handleEmptyAction"
      />
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { studentApi } from '../../api/student'
import SkeletonCard from '../../components/SkeletonCard.vue'
import StateBlock from '../../components/StateBlock.vue'

const router = useRouter()
const courses = ref([])
const loading = ref(true)
const error = ref(false)
const filters = reactive({ keyword: '', semester: '', classId: null })
const semesterOptions = ref([])
const classOptions = ref([])
const semesters = new Set()
const classMap = new Map()

const hasFilters = computed(() => Boolean(filters.keyword.trim() || filters.semester || filters.classId))

onMounted(load)

async function load() {
  loading.value = true
  error.value = false
  try {
    const data = await studentApi.courses({ ...filters })
    const rows = Array.isArray(data) ? data : (data.items || data.courses || [])
    courses.value = rows
    rememberOptions(rows, Array.isArray(data) ? [] : (data.classes || []))
  } catch {
    error.value = true
  } finally {
    loading.value = false
  }
}

function rememberOptions(rows, extraClasses) {
  for (const course of rows) {
    if (course.semester) semesters.add(course.semester)
    for (const item of course.classes || []) classMap.set(item.id, item)
  }
  for (const item of extraClasses) classMap.set(item.id, item)
  semesterOptions.value = [...semesters].sort().reverse()
  classOptions.value = [...classMap.values()].sort((a, b) => String(a.name).localeCompare(String(b.name), 'zh-CN'))
}

function progressOf(course) {
  return Math.max(0, Math.min(100, Number(course.overall_progress) || 0))
}

function openCourse(course) {
  router.push({ name: 'student-course-detail', params: { id: course.id } })
}

async function resetFilters() {
  Object.assign(filters, { keyword: '', semester: '', classId: null })
  await load()
}

function handleEmptyAction() {
  return hasFilters.value ? resetFilters() : load()
}
</script>

<style scoped>
.course-filters { margin-bottom: var(--sp-4); }
.course-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(310px, 1fr)); gap: var(--sp-4); }
.course-card {
  display: flex;
  flex-direction: column;
  gap: var(--sp-4);
  min-height: 250px;
  padding: var(--sp-5);
  border: 1px solid var(--border);
  border-radius: var(--r-md);
  background: var(--bg-card);
  box-shadow: var(--shadow-xs);
  cursor: pointer;
  transition: border-color var(--dur) var(--ease), box-shadow var(--dur) var(--ease), transform var(--dur) var(--ease);
}
.course-card:hover { border-color: var(--brand-300); box-shadow: var(--shadow-sm); transform: translateY(-2px); }
.course-card:focus-visible { outline: 2px solid var(--color-primary); outline-offset: 3px; }
.course-card__head { display: flex; align-items: flex-start; gap: var(--sp-3); }
.course-card__seal {
  display: inline-flex; align-items: center; justify-content: center;
  width: 40px; height: 40px; flex: none; border: 1px solid var(--brand-300);
  border-radius: var(--r-sm); color: var(--color-primary); background: var(--color-primary-wash);
}
.course-card__heading { flex: 1; min-width: 0; }
.course-card__heading h3 {
  margin: 0 0 3px; color: var(--text-primary); font-family: var(--font-serif); font-size: var(--fs-md);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.course-card__heading span { color: var(--text-secondary); font-size: var(--fs-xs); }
.course-card__syllabus {
  flex: 1; margin: 0; color: var(--text-secondary); font-size: var(--fs-sm); line-height: 1.75;
  display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden;
}
.course-card__classes { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); color: var(--text-secondary); font-size: var(--fs-xs); }
.course-card__progress { display: grid; grid-template-columns: auto 1fr; align-items: center; gap: var(--sp-3); color: var(--text-secondary); font-size: var(--fs-xs); }
.course-card__foot {
  display: flex; align-items: center; justify-content: space-between; padding-top: var(--sp-3);
  border-top: 1px solid var(--border); color: var(--color-primary); font-size: var(--fs-xs);
}
@media (max-width: 720px) {
  .course-filters :deep(.el-input), .course-filters :deep(.el-select) { max-width: 100%; width: 100% !important; }
  .course-filters .filter-bar__count { display: none; }
}
</style>
