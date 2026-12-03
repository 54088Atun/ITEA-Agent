import test from 'node:test'
import assert from 'node:assert/strict'

import http from '../src/api/http.js'
import { classroomApi } from '../src/api/classroom.js'
import { studentApi } from '../src/api/student.js'

async function captureGet(run) {
  const original = http.get
  const calls = []
  http.get = async (...args) => {
    calls.push(args)
    return []
  }
  try {
    await run()
  } finally {
    http.get = original
  }
  return calls
}

test('学生课程列表转发关键词、学期和班级筛选', async () => {
  const calls = await captureGet(() => studentApi.courses({
    keyword: '  数据结构  ',
    semester: '2026秋',
    classId: 7,
  }))
  assert.deepEqual(calls, [[
    '/student/courses',
    { params: { keyword: '数据结构', semester: '2026秋', class_id: 7 } },
  ]])
})

test('学习统计支持按课程和班级过滤', async () => {
  assert.equal(typeof studentApi.learningStats, 'function')
  const calls = await captureGet(() => studentApi.learningStats({ courseId: 3, classId: 7 }))
  assert.deepEqual(calls, [[
    '/student/learning-stats',
    { params: { course_id: 3, class_id: 7 } },
  ]])
})

test('学生班级详情使用独立学习枢纽接口', async () => {
  assert.equal(typeof classroomApi.studentDetail, 'function')
  const calls = await captureGet(() => classroomApi.studentDetail(9))
  assert.deepEqual(calls, [['/classes/9/student-detail']])
})
