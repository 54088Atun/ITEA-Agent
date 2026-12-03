"""tool_executor:工具执行节点

职责:
- 读取 state.tool_calls 中的工具调用请求(LLM Function Calling 产出)
- 按名称查 TOOL_REGISTRY 执行对应工具
- 结果写入 state.tool_results 供业务节点注入 prompt
"""
import json
import logging
import time

from app.agent.state import AgentState
from app.agent.tools import TOOL_REGISTRY
from app.services.prompt_guard import sanitize_payload

logger = logging.getLogger(__name__)

# 工具 Schema 描述(供 LLM bind_tools 使用)
TOOL_SCHEMAS = [
    {
        "name": "rag_search",
        "description": (
            "知识库检索:仅在已构建课程索引时可用,未配置时返回明确不可用;"
            "课程事实题优先使用 course_evidence"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "检索问题或关键词"},
                "course_id": {"type": "integer", "description": "课程 ID"},
                "scope": {
                    "type": "string",
                    "enum": ["courseware", "syllabus", "exercise", "interview"],
                    "description": "检索范围,默认不限",
                },
                "top_k": {"type": "integer", "description": "返回条数,默认 5"},
            },
            "required": ["query", "course_id"],
        },
    },
    {
        "name": "doc_generator",
        "description": "文档生成:教师教案/预习单/学情报表,返回下载链接",
        "parameters": {
            "type": "object",
            "properties": {
                "doc_type": {
                    "type": "string",
                    "enum": ["lesson_plan", "preview_sheet", "report"],
                    "description": "文档类型",
                },
                "data": {"type": "object", "description": "文档内容数据"},
            },
            "required": ["doc_type", "data"],
        },
    },
    {
        "name": "stats_analyzer",
        "description": "学情统计:班级薄弱知识点 TOP-N、进度趋势、掌握度分布",
        "parameters": {
            "type": "object",
            "properties": {
                "course_id": {"type": "integer", "description": "课程 ID"},
                "metric": {
                    "type": "string",
                    "enum": ["weakness", "progress", "distribution"],
                    "description": "统计维度",
                },
                "top_n": {"type": "integer", "description": "TOP-N 条数,默认 10"},
            },
            "required": ["course_id", "metric"],
        },
    },
    {
        "name": "reminder_scheduler",
        "description": "定时提醒:错题复习提醒、面试实训提醒",
        "parameters": {
            "type": "object",
            "properties": {
                "user_id": {"type": "integer", "description": "用户 ID"},
                "task_type": {
                    "type": "string",
                    "enum": ["review", "interview"],
                    "description": "任务类型",
                },
                "trigger_at": {"type": "string", "description": "触发时间(ISO 格式)"},
            },
            "required": ["user_id", "task_type"],
        },
    },
    {
        "name": "sql_query",
        "description": "只读 SQL 分析:在白名单视图上执行聚合查询,返回结果表",
        "parameters": {
            "type": "object",
            "properties": {
                "sql": {"type": "string", "description": "单条 SELECT 语句,只能引用白名单视图"},
                "course_id": {"type": "integer", "description": "课程范围"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "project.search_code",
        "description": "项目自检:按关键词搜索代码与文档,返回文件、行号与片段",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "字面量关键词"},
                "path": {"type": "string", "description": "相对项目根目录的子目录"},
                "limit": {"type": "integer", "description": "返回条数,默认 20"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "project.read_file",
        "description": "项目自检:读取项目内文本文件,限制文件大小与单次行数",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "相对项目根目录的文件路径"},
                "start_line": {"type": "integer", "description": "起始行,默认 1"},
                "end_line": {"type": "integer", "description": "结束行,默认按上限"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "project.git_diff",
        "description": "项目自检:查看当前工作区 diff,只执行固定 git 命令",
        "parameters": {
            "type": "object",
            "properties": {
                "stat_only": {"type": "boolean", "description": "只返回统计信息"},
            },
        },
    },
    {
        "name": "project.search_logs",
        "description": "项目自检:检索项目日志,按关键词与级别过滤",
        "parameters": {
            "type": "object",
            "properties": {
                "keyword": {"type": "string", "description": "关键词"},
                "level": {"type": "string", "description": "级别,如 error"},
                "limit": {"type": "integer", "description": "返回条数,默认 100"},
            },
        },
    },
    {
        "name": "project.run_tests",
        "description": "项目自检:执行预置测试集,不接受任意 shell 参数",
        "parameters": {
            "type": "object",
            "properties": {
                "suite": {
                    "type": "string",
                    "enum": ["all", "agent", "api", "security"],
                    "description": "预置测试集",
                },
            },
        },
    },
    {
        "name": "project.db_schema",
        "description": "项目自检:查看数据库表与字段结构,不返回业务数据",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "web.search",
        "description": "受控联网搜索:需要配置服务商,结果带来源链接",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索问题"},
                "top_k": {"type": "integer", "description": "返回条数,默认 5"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "web.fetch",
        "description": "受控抓取:只允许白名单域名的 HTML/文本页面",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "http/https 链接"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "course_evidence",
        "description": "课程资料检索:回答课程事实题、备课、出题前调用,返回带来源的片段",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "检索问题或关键词"},
                "course_id": {"type": "integer", "description": "课程 ID"},
                "top_k": {"type": "integer", "description": "返回条数,默认 5"},
            },
            "required": ["query", "course_id"],
        },
    },
    {
        "name": "profile_query",
        "description": (
            "学情读取:需要个性化辅导、定位薄弱点时调用,返回压缩后的学情摘要;"
            "教师查看指定学生时需同时提供 student_id"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "course_id": {"type": "integer", "description": "课程 ID"},
                "student_id": {
                    "type": "integer",
                    "description": "教师/管理员查看的学生 ID,学生本人无需填写",
                },
            },
        },
    },
    {
        "name": "workspace_overview",
        "description": (
            "读取当前用户的全部工作区数据:课程、班级、作业、考试及数量统计;"
            "用户没有指定课程时,先调用它了解全貌"
        ),
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "workspace_action",
        "description": (
            "执行当前用户有权限的写操作(课程/班级/成员/作业/题目/试卷);"
            "必须先用一句话向用户说明将要修改什么,再调用本工具,系统会要求用户确认"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "course.create", "course.update",
                        "class.create", "class.announce",
                        "class.member_role", "class.member_remove",
                        "assignment.create", "assignment.confirm_score",
                        "assignment.submit", "question.create",
                        "exam.create", "exam.publish", "exam.close",
                    ],
                    "description": "要执行的写操作",
                },
                "params": {
                    "type": "object",
                    "description": (
                        "操作参数,如课程名/班级ID/作业标题/分数等。"
                        "exam.create 需要 course_id、title,可选 class_id、duration_minutes、"
                        "due_days、publish、per_score、question_ids 或 questions"
                        "(每项含 type/stem/options/answer/analysis/difficulty/score)"
                    ),
                },
                "summary": {
                    "type": "string",
                    "description": "给用户确认卡片展示的操作摘要,一句话说明影响",
                },
            },
            "required": ["action", "params", "summary"],
        },
    },
    {
        "name": "admin.course_list",
        "description": "管理端课程查询:按审核状态/关键词列出课程,带素材数与知识点数",
        "parameters": {
            "type": "object",
            "properties": {
                "audit_status": {
                    "type": "string",
                    "enum": ["pending", "approved", "rejected"],
                },
                "keyword": {"type": "string", "description": "课程名或课程代码关键词"},
                "limit": {"type": "integer", "description": "返回条数,默认 10"},
            },
        },
    },
    {
        "name": "admin.material_stats",
        "description": "管理端素材统计:按课程统计素材与知识点数量,素材少的排在前面",
        "parameters": {
            "type": "object",
            "properties": {
                "course_ids": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "限定课程 ID,缺省表示全部",
                },
                "limit": {"type": "integer", "description": "返回条数,默认 20"},
            },
        },
    },
    {
        "name": "admin.user_lookup",
        "description": "管理端账号查询:按角色/状态/姓名筛选,不返回邮箱与密码",
        "parameters": {
            "type": "object",
            "properties": {
                "keyword": {"type": "string", "description": "姓名关键词"},
                "role": {
                    "type": "string",
                    "enum": ["teacher", "student", "admin"],
                },
                "status": {"type": "string", "enum": ["active", "disabled"]},
                "limit": {"type": "integer", "description": "返回条数,默认 10"},
            },
        },
    },
    {
        "name": "admin.risk_summary",
        "description": "管理端风控总览:近 N 天命中总数、类型分布与最近记录",
        "parameters": {
            "type": "object",
            "properties": {
                "days": {"type": "integer", "description": "统计天数,默认 7"},
            },
        },
    },
    {
        "name": "admin.config_get",
        "description": "管理端配置读取:按 key 查询系统配置,敏感项返回掩码",
        "parameters": {
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "配置键,缺省表示全部"},
            },
        },
    },
]


def tool_schemas_for_role(role: str) -> list[dict]:
    """按角色能力矩阵过滤工具 Schema,避免把越权/不可用工具暴露给模型"""
    from app.services.capabilities import ROLE_CAPABILITIES
    from app.services.web_access import web_search_enabled

    allowed = set((ROLE_CAPABILITIES.get(role) or {}).get("tools") or [])
    schemas = [schema for schema in TOOL_SCHEMAS if schema["name"] in allowed]
    if not web_search_enabled():
        schemas = [schema for schema in schemas if schema["name"] != "web.search"]
    return schemas


def _apply_scope_defaults(name: str, args: dict, state: AgentState,
                          tool, spec) -> None:
    """最小权限:课程与用户范围以会话上下文为准,不接受模型自行切换

    模型给出的 course_id/user_id 若与上下文不一致,直接按上下文收口并留痕,
    防止提示注入诱导读取其他课程或其他用户的数据。
    """
    signature = set(tool.__code__.co_varnames[:tool.__code__.co_argcount])
    properties = (spec.parameters.get("properties") or {}) if spec else {}

    def _force(key: str, state_value) -> bool:
        """有上下文值时覆盖模型入参并留痕;返回是否已处理"""
        if state_value in (None, ""):
            return False
        requested = args.get(key)
        if requested not in (None, "", state_value):
            logger.warning(
                "工具 %s 请求 %s=%s 超出上下文 %s,已按上下文收口",
                name, key, requested, state_value,
            )
        args[key] = state_value
        return True

    # 显式声明参数的走签名;仅用 **kwargs 接收的工具,按 schema 属性收口
    state_course = state.get("course_id")
    if "course_id" in signature:
        _force("course_id", state_course)
    elif state_course and "course_id" in properties:
        _force("course_id", state_course)

    # 身份只认登录态:模型无权指定 user_id
    state_user = state.get("user_id")
    if "user_id" in signature:
        if not _force("user_id", state_user):
            args.pop("user_id", None)
    elif "user_id" in properties:
        if not _force("user_id", state_user):
            args.pop("user_id", None)

    # 角色同样只认登录态:模型在 arguments 里塞 user_role 不能提权
    state_role = state.get("user_role")
    if "user_role" in signature:
        if not _force("user_role", state_role):
            args.pop("user_role", None)
    elif "user_role" in properties:
        if not _force("user_role", state_role):
            args.pop("user_role", None)


def _execute_single(call: dict, state: AgentState, approval=None,
                    quota=None) -> dict:
    """执行单个工具调用:权限、确认、参数、配额统一在本边界收口

    - `approval` 只能是服务端构造的可信审批上下文;调用参数里的 `confirmed`
      既不生效也不会传给工具。
    - `quota` 为空时不计数,由节点/工具循环按单轮语义传入同一个实例。
    """
    from app.agent.tools.gateway import (
        UNTRUSTED_TOOLS,
        audit_tool_decision,
        coerce_tool_approval,
        get_tool_spec,
        tool_result,
        validate_tool_arguments,
    )

    started = time.perf_counter()
    name = str(call.get("name") or "")
    args = dict(call.get("arguments") or {})
    # 模型可伪造 arguments.confirmed,这里先行剔除,只认可信审批上下文
    args.pop("confirmed", None)
    role = state.get("user_role") or "student"
    request_id = state.get("request_id")
    approved = coerce_tool_approval(approval)

    def _elapsed() -> float:
        return (time.perf_counter() - started) * 1000

    def _deny(code: str, message: str, **extra) -> dict:
        audit_tool_decision(
            request_id=request_id, role=role, tool=name,
            decision="deny", reason=code,
        )
        payload = tool_result(False, None, error=message, latency_ms=_elapsed())
        # 保留顶层附加字段(available / requires_confirmation),兼容既有消费方
        payload.update(extra)
        return payload

    tool = TOOL_REGISTRY.get(name)
    if not tool:
        return _deny(
            "unknown_tool", f"未知工具: {name}",
            available=list(TOOL_REGISTRY.keys()),
        )

    from app.services.capabilities import ROLE_CAPABILITIES, tool_denied_reason

    denial = tool_denied_reason(role, name)
    if denial:
        logger.warning("工具越权被拒绝: role=%s tool=%s", role, name)
        available = ROLE_CAPABILITIES.get(role, {}).get("tools", [])
        return _deny("role_denied", denial, available=available)

    spec = get_tool_spec(name)

    if quota is not None:
        reason = quota.consume_batch()
        if reason:
            return _deny("batch_limit", reason)

    if spec is not None and spec.requires_confirmation:
        if approved is None or not approved.allows(name):
            return _deny(
                "confirmation_required",
                f"高危工具 {name} 需用户确认后执行",
                requires_confirmation=True,
            )

    # 注入默认参数:course_id / user_id 从 state 补全并强制收口
    _apply_scope_defaults(name, args, state, tool, spec)

    if spec is not None:
        allowed_extra = set(tool.__code__.co_varnames[:tool.__code__.co_argcount])
        reason = validate_tool_arguments(spec, args, allowed_extra)
        if reason:
            logger.warning("工具参数被拒绝: %s", reason)
            return _deny("invalid_arguments", reason)

    if quota is not None:
        limit = spec.max_calls_per_turn if spec is not None else 3
        reason = quota.consume_tool(name, limit)
        if reason:
            return _deny("quota_exceeded", reason)

    try:
        result = tool(**args)
    except TypeError as e:
        logger.warning("工具参数错误(%s): %s", name, e)
        return _deny("execution_error", f"工具 {name} 参数错误: {e}")
    except Exception as e:
        logger.error("工具执行失败(%s): %s", name, e)
        return _deny("execution_error", f"工具 {name} 执行失败: {e}")

    logger.info("工具执行成功: %s(args=%s)", name, list(args.keys()))
    audit_tool_decision(
        request_id=request_id, role=role, tool=name, decision="allow",
    )
    if not isinstance(result, dict):
        result = {"result": result}
    return tool_result(
        True,
        result,
        sources=result.get("sources"),
        latency_ms=_elapsed(),
        untrusted=name in UNTRUSTED_TOOLS,
    )


async def tool_executor_node(state: AgentState) -> dict:
    """工具执行节点:批量执行 tool_calls,结果合并写入 tool_results

    安全策略(P1-6):确认、角色/课程、参数白名单与单轮配额全部复用
    `_execute_single` 共享边界,节点自身不复制另一套规则。
    """
    calls = state.get("tool_calls") or []
    if not calls:
        return {"tool_results": {}}

    from app.agent.tools.gateway import (
        TurnQuota,
        coerce_tool_approval,
    )

    approval = coerce_tool_approval(state.get("tool_approvals"))
    quota = TurnQuota()
    results: dict[str, dict] = {}
    rejected = 0
    for i, call in enumerate(calls):
        call = call or {}
        name = call.get("name", f"tool_{i}")
        payload = _execute_single(call, state, approval=approval, quota=quota)
        if not payload.get("ok"):
            rejected += 1
        results[name] = sanitize_payload(payload)

    if rejected:
        logger.warning(
            "工具调用被安全策略拒绝 %s 次(session=%s)",
            rejected, state.get("session_id"),
        )
    return {"tool_results": results, "tool_calls": []}