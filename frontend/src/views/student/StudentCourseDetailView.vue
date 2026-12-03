<template>
  <div class="page">
    <div class="page-head">
      <div class="page-head__main">
        <el-button link class="back-link" @click="router.push({ name: 'student-courses' })">
          <el-icon><ArrowLeft /></el-icon> 返回我的课程
        </el-button>
        <h2 class="page-title">{{ course?.name || '课程详情' }}</h2>
        <p class="page-sub">{{ course?.code || '课程学习空间' }} · {{ course?.semester || '未设置学期' }}</p>
      </div>
      <div v-if="course" class="page-head__actions">
        <el-button type="primary" plain @click="openEntry(ENTRIES[0])">
          <el-icon><FolderOpened /></el-icon> 查看课程资料
        </el-button>
      </div>
    </div>

    <div v-if="courseLoading" class="panel"><SkeletonTable :rows="6" :cols="4" /></div>
    <StateBlock
      v-else-if="courseError"
      state="error"
      :title="courseErrorStatus === 403 ? '暂无权限查看该课程' : (courseErrorStatus === 404 ? '课程不存在或已不可用' : '课程详情加载失败')"
      :hint="courseErrorStatus === 403 ? '请确认已加入关联班级，或联系教师确认课程权限' : '请检查网络连接后重试'"
      action-label="重新加载"
      @retry="loadCourse"
    />

    <div v-else class="course-space">
      <section class="panel">
        <div class="panel__head">
          <span class="panel__title">继续学习</span>
          <span class="panel__meta">入口已携带当前课程 ID</span>
        </div>
        <div class="panel__body">
          <div class="entry-grid">
            <button
              v-for="(item, index) in ENTRIES"
              :key="item.path"
              type="button"
              class="entry"
              @click="openEntry(item)"
            >
              <span class="entry__index">{{ String(index + 1).padStart(2, '0') }}</span>
              <span class="entry__main"><strong>{{ item.label }}</strong><small>{{ item.description }}</small></span>
              <el-icon><ArrowRight /></el-icon>
            </button>
          </div>
        </div>
      </section>

      <div class="overview-grid">
        <section class="panel">
          <div class="panel__head"><span class="panel__title">课程简介 / 教学大纲</span></div>
          <div class="panel__body">
            <p class="syllabus">{{ course?.syllabus || '教师暂未填写课程大纲' }}</p>
            <div v-if="course?.classes?.length" class="class-list">
              <span>关联班级</span>
              <el-tag v-for="item in course.classes" :key="item.id" size="small" effect="plain">{{ item.name }}</el-tag>
            </div>
          </div>
        </section>

        <section class="panel">
          <div class="panel__head">
            <span class="panel__title">知识点体系</span>
            <span class="panel__meta">{{ knowledgePoints.length }} 个知识点</span>
          </div>
          <div class="panel__body kp-body">
            <SkeletonCard v-if="kpLoading" :rows="4" />
            <StateBlock v-else-if="kpError" state="error" title="知识点加载失败" action-label="重试" @retry="loadKnowledgePoints" />
            <el-tree
              v-else-if="kpTree.length"
              :data="kpTree"
              node-key="id"
              :props="{ label: 'name', children: 'children' }"
              :default-expanded-keys="kpRootKeys"
            >
              <template #default="{ data }">
                <div class="kp-node">
                  <span>{{ data.name }}</span>
                  <small v-if="data.description">{{ data.description }}</small>
                </div>
              </template>
            </el-tree>
            <StateBlock v-else state="empty" title="暂无知识点" hint="教师维护知识点后会显示在这里" />
          </div>
        </section>
      </div>

      <section class="panel">
        <div class="panel__head">
          <span class="panel__title">课程资料</span>
          <span class="panel__meta">共 {{ materials.length }} 份</span>
          <el-button link type="primary" @click="openEntry(ENTRIES[0])">进入完整资料页</el-button>
        </div>
        <div class="panel__body material-body">
          <SkeletonTable v-if="materialsLoading" :rows="5" :cols="4" />
          <StateBlock v-else-if="materialsError" state="error" title="资料加载失败" action-label="重试" @retry="loadMaterials" />
          <el-table v-else :data="materials">
            <el-table-column label="资料标题" min-width="220">
              <template #default="{ row }">
                <el-button link type="primary" @click="openPreview(row)">{{ row.title }}</el-button>
              </template>
            </el-table-column>
            <el-table-column label="类型" width="120">
              <template #default="{ row }">
                <el-tag :type="typeTag(row.type)" size="small" effect="light">{{ typeLabel(row.type) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="上传时间" width="170">
              <template #default="{ row }">{{ formatTime(row.uploaded_at) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="150" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" @click="openPreview(row)">预览</el-button>
                <el-button link type="success" :loading="downloadingId === row.id" @click="download(row)">下载</el-button>
              </template>
            </el-table-column>
            <template #empty><StateBlock state="empty" title="该课程暂无资料" /></template>
          </el-table>
        </div>
      </section>
    </div>

    <MaterialPreviewDialog
      v-model="previewVisible"
      :course-id="courseId"
      :material="previewMaterial"
    />
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { courseApi } from '../../api/course'
import SkeletonCard from '../../components/SkeletonCard.vue'
import SkeletonTable from '../../components/SkeletonTable.vue'
import StateBlock from '../../components/StateBlock.vue'
import MaterialPreviewDialog from '../../components/MaterialPreviewDialog.vue'

const ENTRIES = [
  { label: '课程资料', description: '课件、大纲与练习资源', path: '/student/courseware' },
  { label: '课程作业', description: '查看待交与已交任务', path: '/student/assignments' },
  { label: '课程考试', description: '进入在线考试与成绩', path: '/student/exams' },
  { label: '课程错题', description: '定位本课程错题记录', path: '/student/wrong' },
  { label: '复习计划', description: '按遗忘曲线巩固错题', path: '/student/review' },
  { label: '面试实训', description: '围绕本课程模拟面试', path: '/student/interview' },
  { label: '课程学情', description: '查看进度与知识掌握度', path: '/student/progress' },
]
const TYPE_LABELS = { courseware: '课件', syllabus: '教学大纲', exercise: '练习题', interview: '面试资料' }

const route = useRoute()
const router = useRouter()
const courseId = computed(() => Number(route.params.id))
const course = ref(null)
const courseLoading = ref(true)
const courseError = ref(null)
const knowledgePoints = ref([])
const kpLoading = ref(false)
const kpError = ref(false)
const materials = ref([])
const materialsLoading = ref(false)
const materialsError = ref(false)
const previewVisible = ref(false)
const previewMaterial = ref(null)
const downloadingId = ref(null)

const courseErrorStatus = computed(() => courseError.value?.response?.status)
const kpTree = computed(() => {
  const nodes = new Map(knowledgePoints.value.map((item) => [item.id, { ...item, children: [] }]))
  const roots = []
  for (const node of nodes.values()) {
    if (node.parent_id && nodes.has(node.parent_id)) nodes.get(node.parent_id).children.push(node)
    else roots.push(node)
  }
  return roots
})
const kpRootKeys = computed(() => kpTree.value.map((item) => item.id))

onMounted(load)
watch(() => route.params.id, (value, oldValue) => {
  if (value !== oldValue && route.name === 'student-course-detail') load()
})

function load() {
  course.value = null
  knowledgePoints.value = []
  materials.value = []
  previewVisible.value = false
  previewMaterial.value = null
  return Promise.all([loadCourse(), loadKnowledgePoints(), loadMaterials()])
}

async function loadCourse() {
  courseLoading.value = true
  courseError.value = null
  try {
    course.value = await courseApi.detail(courseId.value)
  } catch (err) {
    courseError.value = err
  } finally {
    courseLoading.value = false
  }
}

async function loadKnowledgePoints() {
  kpLoading.value = true
  kpError.value = false
  try {
    const data = await courseApi.knowledgePoints(courseId.value)
    knowledgePoints.value = Array.isArray(data) ? data : (data.items || [])
  } catch {
    kpError.value = true
  } finally {
    kpLoading.value = false
  }
}

async function loadMaterials() {
  materialsLoading.value = true
  materialsError.value = false
  try {
    const data = await courseApi.materials(courseId.value)
    materials.value = Array.isArray(data) ? data : (data.items || [])
  } catch {
    materialsError.value = true
  } finally {
    materialsLoading.value = false
  }
}

function openEntry(item) {
  router.push({ path: item.path, query: { course_id: courseId.value } })
}
function openPreview(row) {
  previewMaterial.value = row
  previewVisible.value = true
}
function typeLabel(type) { return TYPE_LABELS[type] || type || '资料' }
function typeTag(type) { return { courseware: '', syllabus: 'success', exercise: 'warning', interview: 'danger' }[type] || 'info' }
function formatTime(value) { return value ? String(value).replace('T', ' ').slice(0, 16) : '—' }

async function download(row) {
  downloadingId.value = row.id
  try {
    const blob = await courseApi.materialDownloadBlob(courseId.value, row.id)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = (row.file_path || '').split(/[\\/]/).pop() || row.title || 'courseware'
    document.body.appendChild(link)
    link.click()
    link.remove()
    setTimeout(() => URL.revokeObjectURL(url), 10000)
    ElMessage.success('已开始下载')
  } catch { /* 拦截器已提示 */ } finally {
    downloadingId.value = null
  }
}
</script>

<style scoped>
.back-link { padding: 0; margin-bottom: var(--sp-1); color: var(--text-secondary); }
.course-space { display: flex; flex-direction: column; gap: var(--sp-4); }
.panel__meta { margin-left: auto; margin-right: var(--sp-3); color: var(--text-secondary); font-size: var(--fs-xs); }
.entry-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: var(--sp-3); }
.entry {
  display: flex; align-items: center; gap: var(--sp-3); min-height: 76px; padding: var(--sp-3);
  border: 1px solid var(--border); border-radius: var(--r-sm); background: var(--bg-card);
  color: var(--text-secondary); font: inherit; text-align: left; cursor: pointer;
  transition: border-color var(--dur) var(--ease), background var(--dur) var(--ease);
}
.entry:hover { border-color: var(--brand-300); background: var(--color-primary-wash); }
.entry:focus-visible { outline: 2px solid var(--color-primary); outline-offset: 2px; }
.entry__index { color: var(--brand-300); font-family: var(--font-serif); font-size: var(--fs-lg); }
.entry__main { flex: 1; display: flex; flex-direction: column; gap: 4px; }
.entry__main strong { color: var(--text-primary); font-size: var(--fs-sm); }
.entry__main small { color: var(--text-secondary); font-size: var(--fs-xs); }
.overview-grid { display: grid; grid-template-columns: minmax(300px, .9fr) minmax(360px, 1.1fr); gap: var(--sp-4); align-items: start; }
.syllabus { margin: 0; color: var(--text-primary); font-size: var(--fs-sm); line-height: 1.9; white-space: pre-wrap; }
.class-list { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); margin-top: var(--sp-4); padding-top: var(--sp-3); border-top: 1px solid var(--border); color: var(--text-secondary); font-size: var(--fs-xs); }
.kp-body { max-height: 430px; overflow: auto; }
.kp-node { display: flex; align-items: baseline; gap: var(--sp-2); min-width: 0; }
.kp-node small { overflow: hidden; color: var(--text-placeholder); text-overflow: ellipsis; white-space: nowrap; }
.material-body { padding: 0; }
@media (max-width: 900px) { .overview-grid { grid-template-columns: 1fr; } }
@media (max-width: 640px) { .entry-grid { grid-template-columns: 1fr 1fr; } .panel__meta { display: none; } }
</style>
