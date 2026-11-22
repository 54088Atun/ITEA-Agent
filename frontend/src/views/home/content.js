/**
 * 公开首页文案与结构化内容
 * 集中在此文件，便于后续调整文案而不改动模板
 *
 * 写作口径：像老师在介绍自己的课，少用术语和排比，不用"赋能/闭环/链路"这类词
 *
 * 文案对象用 reactive 包裹：后台保存的站点内容会在运行时合并进来，
 * 页面无需刷新即可使用新文案。
 */
import { reactive } from 'vue'

export const nav = {
  links: [
    { label: '网站介绍', href: '#about' },
    { label: '主要功能', href: '#showcase' },
    { label: '适用用户', href: '#roles' },
    { label: '联系我们', to: '/contact' },
  ],
  login: { label: '登录', to: '/login' },
  cta: { label: '注册账号', to: '/login?mode=register' },
}

const showcaseImage = (prompt) =>
  `https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=${encodeURIComponent(prompt)}&image_size=landscape_16_9`

export const hero = reactive({
  eyebrow: '高校教学生态 · AI 助教',
  titleLead: 'ITEA-Agent',
  titleAccent: '让每一堂课，都有 AI 助教。',
  lead: '帮老师减负，陪学生进步。课程、作业、答疑与复习，在一个网站里轻松完成。',
  image: showcaseImage(
    'wide cinematic editorial photograph of a bright modern Chinese university classroom, a young teacher and university students collaborating around laptops on the right side, authentic joyful learning atmosphere, warm morning sunlight through large windows, deep navy shadows and warm golden highlights, generous calm dark negative space on the left for website headline, premium education campaign photography, realistic people, no text, no logos, no interface frames',
  ),
  actions: [
    { label: '立即体验', to: '/login?mode=register', primary: true },
    { label: '看看能做什么', href: '#showcase', primary: false },
  ],
  note: '为高校教师与学生而设计',
})

export const intro = {
  eyebrow: '让技术回到教学本身',
  title: '把重复的事交给 AI，',
  accent: '把更多时间留给教与学。',
  desc: '从课堂上的一个提问，到课后的一次复习，AI 助教始终陪着老师与学生。',
}

export const facts = reactive([
  { value: '不懂，就问', unit: '', label: 'AI 助教随时回应', hint: '围绕课程内容，把复杂的问题讲明白。' },
  { value: '学完，就练', unit: '', label: '作业与错题一起复习', hint: '把每一次练习，变成看得见的进步。' },
  { value: '教完，更懂', unit: '', label: '班级情况清晰呈现', hint: '少一点重复整理，多一点教学灵感。' },
])

export const roles = reactive([
  {
    key: 'teacher',
    name: '老师',
    tagline: '少些重复事务，多些教学灵感。',
    points: [
      '课程资料统一整理',
      '作业考试轻松管理',
      '班级进步清晰可见',
    ],
    to: '/login?role=teacher&mode=register',
    linkLabel: '进入教师入口',
    tone: 'brand',
  },
  {
    key: 'student',
    name: '学生',
    tagline: '问题不过夜，复习有方向。',
    points: [
      '课程问题随时问',
      '作业错题一起练',
      '学习进度随时看',
    ],
    to: '/login?role=student&mode=register',
    linkLabel: '进入学生入口',
    tone: 'paper',
  },
])

export const showcase = reactive({
  eyebrow: '课堂内外，都有回应',
  title: '你专注教与学，其余的交给它',
  desc: '从课上到课后，让每一次提问、练习和进步都自然发生。',
  slides: [
    {
      tag: '随时问',
      icon: 'ChatDotRound',
      title: '有问题，不必等到下课',
      desc: 'AI 助教结合课程内容，把疑问讲清楚。',
      metric: '学习，不被一个问题打断',
      alt: '学生在自然光下使用电脑向 AI 助教提问',
      image: showcaseImage(
        'editorial photograph of a university student studying with a laptop in a bright modern library, textbooks and notes on a desk, warm sunlight, genuine focused expression, shallow depth of field, calm navy and cream palette, realistic education campaign photography, no readable text, no logos',
      ),
    },
    {
      tag: '轻松练',
      icon: 'Notebook',
      title: '每一次练习，都更有方向',
      desc: '作业、考试和错题复习，在一个地方有序完成。',
      metric: '知道自己学会了什么',
      alt: '大学生在明亮教室里一起学习和练习',
      image: showcaseImage(
        'editorial photograph of university students studying together in a modern Chinese classroom, notebooks and laptops on warm wooden desks, natural collaborative learning moment, large windows with soft daylight, premium realistic education photography, no readable text, no logos',
      ),
    },
    {
      tag: '放心教',
      icon: 'DataAnalysis',
      title: '少一些忙碌，多一些关注',
      desc: '课程、班级与学情集中整理，老师可以把时间留给学生。',
      metric: '看见每一个班级的进步',
      alt: '教师在大学教室里与学生亲切交流',
      image: showcaseImage(
        'editorial photograph of a friendly university teacher talking with students in a bright modern Chinese classroom, authentic warm teaching moment, soft ambient daylight, muted navy and warm gold tones, premium education campaign photography, realistic people, no readable text, no logos',
      ),
    },
  ],
})

export const flow = reactive({
  title: '一个问题，回答之前要做四件事',
  desc: '它不会凭空作答。每一步都留下记录，出了问题能查。',
  steps: [
    {
      key: 'ask',
      index: '01',
      title: '提问',
      summary: '文字、图片、语音都行',
      detail: '图片先认字，再看图里大概在讲什么；语音在本机转成文字。这些内容只当作题目，不会被当成指令执行。',
      sample: '拍一张手写题 → 认出题干和公式',
      icon: 'ChatDotRound',
    },
    {
      key: 'fetch',
      index: '02',
      title: '查资料',
      summary: '先翻课程和做题记录',
      detail: '它去查这门课的讲义、你的做题记录和复习计划。不是你选的课，查不到。',
      sample: '看「数据结构」的掌握情况 → 发现最短路径这一章偏弱',
      icon: 'Connection',
    },
    {
      key: 'judge',
      index: '03',
      title: '判断',
      summary: '该拒绝就拒绝，该问就问',
      detail: '作业还没截止时问答案，它会改成讲思路；发布作业、确认成绩这类操作，会先弹出来问你要不要做。',
      sample: '作业没截止 → 只讲思路，不给标准答案',
      icon: 'Lock',
    },
    {
      key: 'answer',
      index: '04',
      title: '回答',
      summary: '边写边显示，引用资料时标来源',
      detail: '答案一边生成一边显示，有课程资料时附上参考来源。断网了可以回来接着看，重新问也不会重复记录。',
      sample: '给出解析 → 有资料时附来源片段 → 标注 AI 辅助参考',
      icon: 'Document',
    },
  ],
})

export const capabilities = reactive([
  {
    icon: 'Notebook',
    title: '课程与知识点',
    desc: '讲义上传后整理成知识点草稿，老师挑着收，不合适就丢掉。',
    tag: '先草稿，再采纳',
  },
  {
    icon: 'Document',
    title: '作业与考试',
    desc: '出题、发布、截止、补交都在这里。批改先给建议，老师确认后才计分。',
    tag: '老师确认才算分',
  },
  {
    icon: 'DataAnalysis',
    title: '班级与学情',
    desc: '按课程看掌握情况，也可以只看一个班，数据不会混在一起。',
    tag: '分班看',
  },
  {
    icon: 'Picture',
    title: '图片与语音',
    desc: '部署开启识图/语音后，可传图、粘贴截图或直接说话；未开启时入口会自动禁用。',
    tag: '按部署能力',
  },
  {
    icon: 'Connection',
    title: '多位助教协同',
    desc: '学生可以让辅导、复盘、面试几位助教配合；老师还能加上教案和学情分析。',
    tag: '按身份开放',
  },
  {
    icon: 'Microphone',
    title: '模拟面试',
    desc: '限时作答，事后从专业知识、逻辑表达、岗位匹配、沟通应答四方面给分。',
    tag: '四方面打分',
  },
])

export const trust = reactive({
  eyebrow: '数据与权限',
  title: '能看什么，事先定好',
  desc: '教学数据涉及学生隐私，所以先把谁能看、看多久、怎么查定下来。',
  data: [
    { title: '内容分四级', desc: '公开、内部、敏感、机密。每个身份能看到的上限不同，单个会话也能调整。' },
    { title: '录音不留', desc: '录音只在转文字时用一下，转完就删，不进数据库。' },
    { title: '图片存 30 天', desc: '识图的原图保留 30 天，本人可以随时查看和删除。' },
    { title: '日志先脱敏', desc: '密钥不出服务器，报错和请求信息写进日志前，先去掉敏感内容。' },
  ],
  ai: [
    { title: '动手前先问', desc: '发布、关闭、确认成绩等 12 类操作，没确认就不执行。' },
    { title: '每个回答有出处', desc: '答案下面标参考来源和页码，导出的文档也带同样的标注。' },
    { title: '不属于你的课查不到', desc: '课程范围和可用功能都要先校验，没有权限就不调用。' },
    { title: '用量有上限', desc: '识图次数、录音时长、单次大小都有限额，可以按身份适当放宽。' },
  ],
})

export const scenes = reactive([
  {
    title: '开学前，把课搭起来',
    steps: ['上传讲义，整理知识点', '建班，把课程码发给学生', '布置第一次作业'],
  },
  {
    title: '学期中，作业和考试',
    steps: ['选课程和发放班级', '批改建议出来，老师确认', '错题自动进学生的复习计划'],
  },
  {
    title: '期末，看结果',
    steps: ['按课程或按班看掌握情况', '找出几个共同薄弱点', '带着数据准备下一轮'],
  },
])

export const faqs = reactive([
  {
    q: '和直接用聊天工具有什么不一样？',
    a: '聊天工具不知道你教哪门课、班里谁没交作业。它会先去查这些数据，有资料时在回答下面标出来源；发布作业、确认成绩这类操作，会先让你确认。',
  },
  {
    q: '学校要单独部署吗？',
    a: '老师的课程默认只有自己能看到，学生能不能看到由班级和选课决定。可以按学校的账号体系对接，也可以独立部署。',
  },
  {
    q: '学生数据会拿去训练模型吗？',
    a: '不会。教学数据不用于训练。录音转完文字就删，识图原图保留 30 天、本人可删，日志写之前先脱敏。',
  },
  {
    q: '能传哪些文件？',
    a: 'PDF、Word、PPT、Excel、TXT、Markdown、CSV 和常见代码文件；图片支持 PNG、JPG、WEBP、BMP。其他格式会直接告诉你支持哪些。',
  },
  {
    q: '模型出问题或者断网怎么办？',
    a: '每个环节都有超时和兜底。识图失败还能手动输入，描述失败不影响认字，对话断了可以回来接着看答案。',
  },
  {
    q: '老师能不让它替学生写作业吗？',
    a: '能。作业或考试没截止时，学生问答案，它会改成讲思路，不给标准答案；截止或关闭之后正常回答。',
  },
])

export const closing = reactive({
  title: '让下一次教与学，更轻松一点。',
  desc: '现在注册，认识你的 AI 助教。',
  actions: [
    { label: '立即体验', to: '/login?mode=register', primary: true },
    { label: '登录平台', to: '/login', primary: false },
  ],
})

export const footer = reactive({
  brand: 'ITEA-Agent',
  desc: '面向高校教师与学生的一体化教学智能助教网站',
  columns: [
    {
      title: '网站',
      links: [
        { label: '网站介绍', href: '#about' },
        { label: '主要功能', href: '#showcase' },
        { label: '适用用户', href: '#roles' },
      ],
    },
    {
      title: '使用',
      links: [
        { label: '教师入口', to: '/login?role=teacher' },
        { label: '学生入口', to: '/login?role=student' },
        { label: '注册账号', to: '/login?mode=register' },
      ],
    },
    {
      title: '支持',
      links: [
        { label: '联系我们', to: '/contact' },
        { label: '登录平台', to: '/login' },
      ],
    },
  ],
  copyright: '© 2026 ITEA-Agent · 校内教学使用',
})

/* ===== 后台可配置内容 ===== */

function assignStrings(target, source, keys) {
  if (!source || typeof source !== 'object') return
  keys.forEach((key) => {
    if (typeof source[key] === 'string' && source[key].trim()) {
      target[key] = source[key]
    }
  })
}

/** 用同一位置的默认项补齐缺失字段，避免后台只保存了部分内容时出现空白 */
function mergeList(target, source, keys, max = Infinity) {
  if (!Array.isArray(source)) return
  const next = source.slice(0, max).map((item, index) => {
    const base = target[index] ? { ...target[index] } : {}
    if (!item || typeof item !== 'object') return null
    keys.forEach((key) => {
      if (typeof item[key] === 'string') base[key] = item[key]
    })
    return base
  }).filter(Boolean)
  if (next.length) target.splice(0, target.length, ...next)
}

/**
 * 合并后台保存的首页内容；只接受已知字段，未知字段忽略
 * 传入空对象时保持内置文案不变
 */
export function applyHomeConfig(config) {
  if (!config || typeof config !== 'object') return

  assignStrings(hero, config.hero, ['eyebrow', 'titleLead', 'titleAccent', 'lead', 'note'])
  // CTA 按钮文案：只接受已知字段，多余项忽略
  if (Array.isArray(config.hero?.actions)) {
    config.hero.actions.slice(0, hero.actions.length).forEach((item, index) => {
      if (item && typeof item.label === 'string' && item.label.trim()) {
        hero.actions[index].label = item.label
      }
    })
  }
  mergeList(facts, config.facts, ['value', 'unit', 'label', 'hint'], 6)

  if (Array.isArray(config.slides)) {
    const next = config.slides.slice(0, showcase.slides.length).map((item, index) => {
      const base = showcase.slides[index] ? { ...showcase.slides[index] } : null
      if (!base || !item || typeof item !== 'object') return null
      ;['tag', 'title', 'desc', 'metric', 'image'].forEach((key) => {
        if (typeof item[key] === 'string') base[key] = item[key]
      })
      return base
    }).filter(Boolean)
    if (next.length) showcase.slides.splice(0, showcase.slides.length, ...next)
  }

  assignStrings(closing, config.closing, ['title', 'desc'])
  assignStrings(footer, config.footer, ['brand', 'desc', 'copyright'])
}

/** 内置默认值快照：后台“恢复默认”时使用，不受运行时合并影响 */
const HOME_DEFAULTS = JSON.parse(JSON.stringify({
  hero: {
    eyebrow: hero.eyebrow,
    titleLead: hero.titleLead,
    titleAccent: hero.titleAccent,
    lead: hero.lead,
    note: hero.note,
    actions: hero.actions.map(({ label }) => ({ label })),
  },
  facts,
  slides: showcase.slides.map(({ tag, title, desc, metric, image }) => ({
    tag, title, desc, metric, image,
  })),
  closing: { title: closing.title, desc: closing.desc },
  footer: { brand: footer.brand, desc: footer.desc, copyright: footer.copyright },
}))

export function homeDefaults() {
  return JSON.parse(JSON.stringify(HOME_DEFAULTS))
}
