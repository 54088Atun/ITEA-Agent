<template>
  <div class="page">
    <div class="page-head">
      <div class="page-head__main">
        <h2 class="page-title">我的班级</h2>
        <p class="page-sub">进入班级查看课程、公告与本人学习待办</p>
      </div>
      <div class="page-head__actions">
        <el-button type="primary" @click="joinVisible = true">
          <el-icon><UserFilled /></el-icon> 加入班级
        </el-button>
      </div>
    </div>

    <div v-if="loading && !classes.length" class="class-grid">
      <SkeletonCard v-for="n in 3" :key="n" :rows="3" />
    </div>
    <StateBlock
      v-else-if="error"
      state="error"
      title="班级加载失败"
      action-label="重新加载"
      @retry="load"
    />
    <div v-else-if="classes.length" class="class-grid" v-loading="loading">
      <article
        v-for="item in classes"
        :key="item.id"
        class="class-card"
        role="button"
        tabindex="0"
        :aria-label="`进入班级 ${item.name}`"
        @click="openClass(item)"
        @keyup.enter="openClass(item)"
        @keyup.space.prevent="openClass(item)"
      >
        <header class="class-card__head">
          <span class="class-card__seal"><el-icon><Notebook /></el-icon></span>
          <div class="class-card__title-wrap">
            <h3 class="class-card__title">{{ item.name }}</h3>
            <span class="class-card__sub">
              {{ item.course_name || '班级课程' }} · {{ item.semester || '未设置学期' }}
            </span>
          </div>
          <el-tag size="small" effect="light">{{ roleLabel(item.my_role) }}</el-tag>
        </header>

        <p class="class-card__description">{{ item.description || '查看班级课程、公告与学习安排' }}</p>
        <footer class="class-card__foot">
          <span>班级人数 {{ item.member_count ?? '—' }} / {{ item.max_students ?? '—' }}</span>
          <span class="class-card__entry">进入班级 <el-icon><ArrowRight /></el-icon></span>
        </footer>
      </article>
    </div>
    <div v-else class="panel">
      <StateBlock state="empty" title="还没有加入班级" hint="向老师索取课程码后加入班级" />
    </div>

    <el-dialog v-model="joinVisible" title="使用课程码加入" width="min(420px, 92vw)">
      <el-input v-model="inviteCode" placeholder="输入教师提供的课程码" @keyup.enter="join" />
      <p class="join-hint">学生使用班级课程码加入班级；教师课程码仅教师可用。</p>
      <template #footer>
        <el-button @click="joinVisible = false">取消</el-button>
        <el-button type="primary" :loading="joining" @click="join">加入</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { classroomApi } from '../../api/classroom'
import SkeletonCard from '../../components/SkeletonCard.vue'
import StateBlock from '../../components/StateBlock.vue'

const ROLE_LABELS = {
  head_teacher: '班主任',
  teacher: '任课教师',
  monitor: '班长',
  representative: '课代表',
  student: '普通学生',
  custom: '自定义',
}

const router = useRouter()
const loading = ref(true)
const error = ref(false)
const classes = ref([])
const joinVisible = ref(false)
const joining = ref(false)
const inviteCode = ref('')

onMounted(load)

async function load() {
  loading.value = true
  error.value = false
  try {
    const data = await classroomApi.mine()
    classes.value = Array.isArray(data) ? data : (data.items || [])
  } catch {
    error.value = true
  } finally {
    loading.value = false
  }
}

function roleLabel(role) {
  return ROLE_LABELS[role] || role || '学生'
}

function openClass(item) {
  router.push({ name: 'student-class-detail', params: { id: item.id } })
}

async function join() {
  const code = inviteCode.value.trim()
  if (!code) return ElMessage.warning('请输入课程码')
  joining.value = true
  try {
    const data = await classroomApi.join(code)
    ElMessage.success(data.class_name ? `已加入班级：${data.class_name}` : '已成功加入班级')
    joinVisible.value = false
    inviteCode.value = ''
    await load()
  } catch { /* 拦截器已提示 */ } finally {
    joining.value = false
  }
}
</script>

<style scoped>
.class-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: var(--sp-4);
}
.class-card {
  display: flex;
  flex-direction: column;
  gap: var(--sp-4);
  min-height: 190px;
  padding: var(--sp-5);
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--r-md);
  box-shadow: var(--shadow-xs);
  cursor: pointer;
  transition: border-color var(--dur) var(--ease), box-shadow var(--dur) var(--ease), transform var(--dur) var(--ease);
}
.class-card:hover {
  border-color: var(--brand-300);
  box-shadow: var(--shadow-sm);
  transform: translateY(-2px);
}
.class-card:focus-visible { outline: 2px solid var(--color-primary); outline-offset: 3px; }
.class-card__head { display: flex; align-items: flex-start; gap: var(--sp-3); }
.class-card__seal {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 38px;
  height: 38px;
  flex-shrink: 0;
  border: 1px solid var(--brand-300);
  border-radius: var(--r-sm);
  color: var(--color-primary);
  background: var(--color-primary-wash);
}
.class-card__title-wrap { display: flex; flex-direction: column; gap: 3px; min-width: 0; flex: 1; }
.class-card__title {
  margin: 0;
  font-family: var(--font-serif);
  font-size: var(--fs-md);
  font-weight: 600;
  color: var(--text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.class-card__sub { font-size: var(--fs-xs); color: var(--text-secondary); }
.class-card__description {
  flex: 1;
  margin: 0;
  color: var(--text-secondary);
  font-size: var(--fs-sm);
  line-height: var(--lh-base);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.class-card__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
  padding-top: var(--sp-3);
  border-top: 1px solid var(--border);
  color: var(--text-secondary);
  font-size: var(--fs-xs);
}
.class-card__entry { display: inline-flex; align-items: center; gap: var(--sp-1); color: var(--color-primary); }
.join-hint { margin-top: var(--sp-2); font-size: var(--fs-xs); color: var(--text-secondary); }
</style>
