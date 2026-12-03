import { createRouter, createWebHistory } from 'vue-router'
import { useUserStore } from '../stores/user'

const routes = [
  {
    path: '/',
    name: 'home',
    component: () => import('../views/home/HomeView.vue'),
    meta: { public: true, redirectIfLoggedIn: true },
  },
  {
    path: '/contact',
    name: 'contact',
    component: () => import('../views/contact/ContactView.vue'),
    meta: { public: true },
  },
  {
    path: '/login',
    name: 'login',
    component: () => import('../views/auth/LoginView.vue'),
    meta: { public: true, guestOnly: true },
  },
  // ===== 教师端 =====
  {
    path: '/teacher',
    component: () => import('../layouts/TeacherLayout.vue'),
    meta: { role: 'teacher' },
    children: [
      { path: '', redirect: '/teacher/courses' },
      { path: 'courses', name: 'teacher-courses', component: () => import('../views/teacher/CourseListView.vue') },
      { path: 'classes', name: 'teacher-classes', component: () => import('../views/teacher/ClassesView.vue') },
      { path: 'assignments', name: 'teacher-assignments', component: () => import('../views/teacher/AssignmentsView.vue') },
      { path: 'questions', name: 'teacher-questions', component: () => import('../views/teacher/QuestionBankView.vue') },
      { path: 'course/:id', name: 'teacher-course-detail', component: () => import('../views/teacher/CourseDetailView.vue') },
      { path: 'classes/:id', name: 'teacher-class-detail', component: () => import('../views/teacher/ClassDetailView.vue') },
      { path: 'classes/:id/members/:memberId', name: 'teacher-class-member-detail', component: () => import('../views/teacher/ClassMemberDetailView.vue') },
      { path: 'assignments/:id', name: 'teacher-assignment-detail', component: () => import('../views/teacher/AssignmentDetailView.vue') },
      { path: 'questions/:id', name: 'teacher-question-detail', component: () => import('../views/teacher/QuestionDetailView.vue') },
      { path: 'exams/:id', name: 'teacher-exam-detail', component: () => import('../views/teacher/ExamDetailView.vue') },
      { path: 'exam-records/:id', name: 'teacher-exam-record-detail', component: () => import('../views/teacher/ExamRecordDetailView.vue') },
      { path: 'chat', name: 'teacher-chat', component: () => import('../views/teacher/ChatView.vue') },
      { path: 'report', name: 'teacher-report', component: () => import('../views/teacher/ReportView.vue') },
    ],
  },
  // ===== 学生端 =====
  {
    path: '/student',
    component: () => import('../layouts/StudentLayout.vue'),
    meta: { role: 'student' },
    children: [
      { path: '', redirect: '/student/tutor' },
      { path: 'tutor', name: 'student-tutor', component: () => import('../views/student/TutorView.vue') },
      { path: 'classes', name: 'student-classes', component: () => import('../views/student/ClassesView.vue') },
      { path: 'classes/:id', name: 'student-class-detail', component: () => import('../views/student/ClassDetailView.vue') },
      { path: 'courses', name: 'student-courses', component: () => import('../views/student/StudentCoursesView.vue') },
      { path: 'courses/:id', name: 'student-course-detail', component: () => import('../views/student/StudentCourseDetailView.vue') },
      { path: 'courseware', name: 'student-courseware', component: () => import('../views/student/CoursewareView.vue') },
      { path: 'assignments', name: 'student-assignments', component: () => import('../views/student/AssignmentsView.vue') },
      { path: 'assignments/:id', name: 'student-assignment-work', component: () => import('../views/student/AssignmentWorkView.vue') },
      { path: 'exams', name: 'student-exams', component: () => import('../views/student/ExamsView.vue') },
      { path: 'exams/:id', name: 'student-exam-work', component: () => import('../views/student/ExamWorkView.vue') },
      { path: 'wrong', name: 'student-wrong', component: () => import('../views/student/WrongView.vue') },
      { path: 'review', name: 'student-review', component: () => import('../views/student/ReviewView.vue') },
      { path: 'interview', name: 'student-interview', component: () => import('../views/student/InterviewView.vue') },
      { path: 'progress', name: 'student-progress', component: () => import('../views/student/ProgressView.vue') },
    ],
  },
  // ===== 管理端 =====
  {
    path: '/admin',
    component: () => import('../layouts/AdminLayout.vue'),
    meta: { role: 'admin' },
    children: [
      { path: '', redirect: '/admin/stats' },
      { path: 'stats', name: 'admin-stats', component: () => import('../views/admin/PlatformStats.vue') },
      { path: 'assistant', name: 'admin-assistant', component: () => import('../views/admin/AssistantView.vue') },
      { path: 'users', name: 'admin-users', component: () => import('../views/admin/UserManage.vue') },
      { path: 'courses', name: 'admin-courses', component: () => import('../views/admin/CourseAudit.vue') },
      { path: 'risk', name: 'admin-risk', component: () => import('../views/admin/RiskAudit.vue') },
      { path: 'logs', name: 'admin-logs', component: () => import('../views/admin/LogAudit.vue') },
      { path: 'agent-runs', name: 'admin-agent-runs', component: () => import('../views/admin/AgentRunsView.vue') },
      { path: 'config', name: 'admin-config', component: () => import('../views/admin/SystemConfig.vue') },
      { path: 'site-content', name: 'admin-site-content', component: () => import('../views/admin/SiteContent.vue') },
    ],
  },
  // 个人中心:所有已登录角色共用
  {
    path: '/profile',
    name: 'profile',
    component: () => import('../views/common/ProfileView.vue'),
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('../views/common/NotFoundView.vue'),
    meta: { public: true },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

// 导航守卫:登录校验 + 角色隔离(admin 为超集角色)
router.beforeEach((to) => {
  const store = useUserStore()

  if (to.meta.public) {
    // 已登录访问登录页 → 跳转对应首页；公开内容页（如联系我们）仍可浏览
    if ((to.meta.guestOnly || to.meta.redirectIfLoggedIn) && store.isLoggedIn) {
      return store.homePath
    }
    return true
  }

  if (!store.isLoggedIn) return '/login'

  // 角色隔离:admin 可访问教师/学生端,其余角色只能进自己的入口
  const needRole = to.meta.role
  if (needRole && store.role !== needRole && !store.isAdmin) {
    return store.homePath
  }
  return true
})

export default router
