"""作业路由:教师发布作业 / AI 建议批改 / 教师确认 / 学生提交与查看

权限与可见性:
- 教师只能操作自己课程或自己班级的作业
- 学生仅能看到已发布且命中目标(班级成员 或 已选课程)的作业
- 截止前不下发参考答案;AI 建议不写正式成绩,必须教师确认
"""
import json
import logging
import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from app.core.deps import require_student, require_teacher
from app.db.session import get_db
from app.models.assignment import (
    Assignment, AssignmentAnswer, AssignmentQuestion, Submission,
)
from app.models.classroom import (
    ClassAnnouncement, ClassMember, Classroom, CourseEnrollment,
)
from app.models.course import Course
from app.models.profile import (
    MasteryRecord, ReviewPlan, StudentProfile, WrongQuestion,
)
from app.models.question import Question
from app.models.user import User
from app.schemas.admin import BatchItemError, BatchResult
from app.schemas.assignment import (
    AssignmentBatchPublishRequest, AssignmentCreate, AssignmentRemindRequest,
    CourseAnnouncementRequest, GradeConfirmRequest, StudentFeedbackRequest,
    SubmissionCreate,
)
from app.services.feature_flags import is_enabled
from app.services.grader import grade_submission
from app.services.notifications import create_notification, notify_task_students
from app.services.objective_grader import grade_objective
from app.services.write_approval import authorize_write, record_executed

logger = logging.getLogger(__name__)
router = APIRouter(tags=["作业"])


# ---------- 内部工具 ----------

def _owned_course(db: Session, course_id: int, teacher: User) -> Course:
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="课程不存在")
    if teacher.role != "admin" and course.teacher_id != teacher.id:
        raise HTTPException(status_code=403, detail="只能操作自己的课程")
    return course


def _owned_assignment(db: Session, assignment_id: int, teacher: User) -> Assignment:
    row = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="作业不存在")
    if teacher.role != "admin" and row.teacher_id != teacher.id:
        raise HTTPException(status_code=403, detail="只能操作自己发布的作业")
    return row


def _owned_submission(db: Session, submission_id: int, teacher: User) -> Submission:
    sub = db.query(Submission).filter(Submission.id == submission_id).first()
    if not sub:
        raise HTTPException(status_code=404, detail="提交记录不存在")
    _owned_assignment(db, sub.assignment_id, teacher)
    return sub


def _student_conditions(db: Session, student: User):
    """学生可见作业的过滤条件:班级成员 或 已选课程的课程级作业"""
    class_ids = [
        cid for (cid,) in db.query(ClassMember.class_id).filter(
            ClassMember.student_id == student.id,
            ClassMember.status == "active",
        ).all()
    ]
    course_ids = [
        cid for (cid,) in db.query(CourseEnrollment.course_id).filter(
            CourseEnrollment.student_id == student.id,
        ).all()
    ]
    conditions = []
    if class_ids:
        conditions.append(Assignment.class_id.in_(class_ids))
    if course_ids:
        conditions.append(and_(
            Assignment.class_id.is_(None),
            Assignment.course_id.in_(course_ids),
        ))
    return conditions


def _visible_assignment(
    db: Session, assignment_id: int, student: User, include_closed: bool = False,
) -> Assignment:
    row = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="作业不存在")
    conditions = _student_conditions(db, student)
    statuses = ("published", "closed") if include_closed else ("published",)
    if conditions:
        visible = db.query(Assignment).filter(
            Assignment.id == assignment_id,
            Assignment.status.in_(statuses),
            or_(*conditions),
        ).first()
    else:
        visible = None
    if not visible:
        raise HTTPException(status_code=403, detail="无权查看该作业")
    return visible


def _due_passed(row: Assignment) -> bool:
    return bool(row.due_at and row.due_at < datetime.utcnow())


OBJECTIVE_TYPES = {"single", "multiple", "judge"}


def _assignment_question_rows(db: Session, assignment_id: int):
    """返回 [(AssignmentQuestion, Question)],按 sort 排序"""
    rows = (
        db.query(AssignmentQuestion)
        .filter(AssignmentQuestion.assignment_id == assignment_id)
        .order_by(AssignmentQuestion.sort, AssignmentQuestion.id)
        .all()
    )
    if not rows:
        return []
    question_ids = [row.question_id for row in rows]
    questions = {
        q.id: q for q in db.query(Question).filter(Question.id.in_(question_ids)).all()
    }
    return [(row, questions[row.question_id]) for row in rows if row.question_id in questions]


def _question_payload(q: Question, row: AssignmentQuestion, with_answer: bool) -> dict:
    data = {
        "id": q.id,
        "type": q.type,
        "stem": q.stem,
        "options": json.loads(q.options) if q.options else [],
        "difficulty": q.difficulty,
        "score": row.score,
    }
    if with_answer:
        data["answer"] = q.answer
        data["analysis"] = q.analysis
    return data


def _submission_answer_map(db: Session, submission_id: int) -> dict:
    rows = db.query(AssignmentAnswer).filter(
        AssignmentAnswer.submission_id == submission_id
    ).all()
    return {row.question_id: row for row in rows}


def _auto_grade_answers(db: Session, assignment_id: int, sub: Submission) -> tuple:
    """正式提交时对客观题判分,返回 (建议分, 评语)

    建议分只按客观题满分折算;仅含简答题时返回 (None, 提示人工批改)。
    """
    pairs = _assignment_question_rows(db, assignment_id)
    answers = _submission_answer_map(db, sub.id)
    objective_total = 0
    awarded_total = 0
    has_objective = False
    for row, question in pairs:
        answer = answers.get(question.id)
        given = answer.answer if answer else ""
        if question.type in OBJECTIVE_TYPES:
            has_objective = True
            objective_total += row.score
            awarded, ok = grade_objective(question, given, row.score)
            if answer:
                answer.awarded_score = awarded
                answer.is_correct = ok
            awarded_total += awarded
        elif answer:
            answer.awarded_score = 0
            answer.is_correct = False
    if not has_objective:
        return None, "本作业仅含简答题，请教师人工批改"
    suggestion = round(awarded_total / objective_total * 100) if objective_total else 0
    return suggestion, (
        f"客观题自动判分 {awarded_total}/{objective_total} 分；"
        "文本与简答部分请教师复核"
    )


def _reflow_assignment_wrong_questions(db: Session, assignment_id: int, sub: Submission) -> int:
    """把作业客观题失分幂等写入错题本、复习计划与知识点掌握度

    参考答案/解析只在教师确认成绩后回填,避免提前泄题。
    """
    pairs = _assignment_question_rows(db, assignment_id)
    if not pairs:
        return 0
    assignment = db.get(Assignment, assignment_id)
    if not assignment or not assignment.course_id:
        return 0
    profile = db.query(StudentProfile).filter(
        StudentProfile.user_id == sub.student_id,
        StudentProfile.course_id == assignment.course_id,
    ).first()
    if not profile:
        profile = StudentProfile(
            user_id=sub.student_id, course_id=assignment.course_id,
            overall_progress=0,
        )
        db.add(profile)
        db.flush()
    answers = _submission_answer_map(db, sub.id)
    reveal = bool(sub.confirmed_at)
    created_count = 0
    for link, question in pairs:
        if question.type not in OBJECTIVE_TYPES:
            continue
        answer_row = answers.get(question.id)
        given = (answer_row.answer if answer_row else "") or ""
        _, is_correct = grade_objective(question, given, link.score)
        if is_correct:
            continue
        source_id = f"{sub.id}:{question.id}"
        wrong = db.query(WrongQuestion).filter(
            WrongQuestion.profile_id == profile.id,
            WrongQuestion.source_type == "assignment",
            WrongQuestion.source_id == source_id,
        ).first()
        created = wrong is None
        if created:
            content = f"【作业错题】{question.stem}\n我的作答：{given or '（未作答）'}"
            wrong = WrongQuestion(
                profile_id=profile.id,
                kp_id=question.kp_id,
                question_content=content[:4000],
                error_type="作业失分",
                source_type="assignment",
                source_id=source_id,
            )
            db.add(wrong)
            db.flush()
            created_count += 1
        if reveal:
            wrong.correct_answer = question.answer
            wrong.analysis = question.analysis
        if not db.query(ReviewPlan).filter(
            ReviewPlan.wrong_question_id == wrong.id,
        ).first():
            db.add(ReviewPlan(
                wrong_question_id=wrong.id,
                next_review_at=datetime.utcnow() + timedelta(days=1),
                review_count=0,
                interval_days=1,
                status="pending",
            ))
        if created and question.kp_id:
            mastery = db.query(MasteryRecord).filter(
                MasteryRecord.profile_id == profile.id,
                MasteryRecord.kp_id == question.kp_id,
            ).first()
            if not mastery:
                mastery = MasteryRecord(
                    profile_id=profile.id, kp_id=question.kp_id,
                    mastery_level=100,
                )
                db.add(mastery)
                db.flush()
            mastery.mastery_level = max(0, (mastery.mastery_level or 0) - 10)
            mastery.last_assessed_at = datetime.utcnow()
    return created_count


def _teacher_summary(row: Assignment, total: int, pending: int) -> dict:
    return {
        "id": row.id,
        "title": row.title,
        "kind": row.kind,
        "course_id": row.course_id,
        "class_id": row.class_id,
        "description": row.description,
        "due_at": row.due_at,
        "allow_late": row.allow_late,
        "status": row.status,
        "created_at": row.created_at,
        "submission_count": total,
        "pending_count": pending,
    }


# ---------- 教师端 ----------

@router.post("/teacher/assignments")
def create_assignment(
    req: AssignmentCreate,
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """发布作业:必须绑定课程,班级仅作为发放范围(决策 #8)"""
    if not is_enabled(db, "feature_assignments"):
        raise HTTPException(status_code=403, detail="作业与考试功能已关闭")
    if not req.course_id:
        raise HTTPException(status_code=400, detail="作业必须绑定课程")
    _owned_course(db, req.course_id, teacher)
    if req.class_id:
        classroom = db.query(Classroom).filter(Classroom.id == req.class_id).first()
        if not classroom:
            raise HTTPException(status_code=404, detail="班级不存在")
        if teacher.role != "admin" and classroom.teacher_id != teacher.id:
            raise HTTPException(status_code=403, detail="只能向自己的班级发布作业")
        if classroom.course_id and classroom.course_id != req.course_id:
            raise HTTPException(status_code=400, detail="所选班级不属于该课程")

    question_items = list(req.questions or [])
    question_ids = [item.question_id for item in question_items]
    if len(set(question_ids)) != len(question_ids):
        raise HTTPException(status_code=400, detail="同一道题不能重复加入作业")
    question_map = {}
    if question_ids:
        rows = db.query(Question).filter(
            Question.id.in_(question_ids),
            Question.status == "active",
        ).all()
        question_map = {q.id: q for q in rows}
        missing = [qid for qid in question_ids if qid not in question_map]
        if missing:
            raise HTTPException(
                status_code=400,
                detail=f"题目不存在或已归档: {missing[0]}",
            )
        for qid in question_ids:
            question = question_map[qid]
            if question.course_id != req.course_id:
                raise HTTPException(status_code=400, detail="题目不属于该课程")
            if teacher.role != "admin" and question.teacher_id != teacher.id:
                raise HTTPException(status_code=403, detail="只能使用自己创建的题目")

    due_at = req.due_at
    if due_at is None and req.due_days:
        due_at = datetime.utcnow() + timedelta(days=req.due_days)

    row = Assignment(
        teacher_id=teacher.id,
        course_id=req.course_id,
        class_id=req.class_id,
        title=req.title.strip()[:120],
        kind=req.kind,
        description=req.description,
        reference_answer=req.reference_answer,
        due_at=due_at,
        allow_late=req.allow_late,
        status="published" if req.publish else "draft",
    )
    db.add(row)
    db.flush()
    for index, item in enumerate(question_items):
        db.add(AssignmentQuestion(
            assignment_id=row.id,
            question_id=item.question_id,
            score=item.score,
            sort=index,
        ))
    if row.status == "published":
        notify_task_students(
            db, "assignment", row.id, row.title, row.course_id, row.class_id,
            f"/student/assignments?assignment_id={row.id}",
        )
    db.commit()
    db.refresh(row)
    logger.info("作业发布: %s (teacher=%s)", row.title, teacher.id)
    data = _teacher_summary(row, 0, 0)
    data["question_count"] = len(question_items)
    return data


@router.get("/teacher/assignments")
def list_assignments(
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    query = db.query(Assignment)
    if teacher.role != "admin":
        query = query.filter(Assignment.teacher_id == teacher.id)
    rows = query.order_by(Assignment.id.desc()).limit(50).all()
    question_counts = dict(
        db.query(AssignmentQuestion.assignment_id, func.count(AssignmentQuestion.id))
        .filter(AssignmentQuestion.assignment_id.in_([r.id for r in rows] or [0]))
        .group_by(AssignmentQuestion.assignment_id)
        .all()
    )
    result = []
    for row in rows:
        total = db.query(func.count(Submission.id)).filter(
            Submission.assignment_id == row.id,
            Submission.status == "submitted",
        ).scalar() or 0
        pending = db.query(func.count(Submission.id)).filter(
            Submission.assignment_id == row.id,
            Submission.status == "submitted",
            Submission.confirmed_at.is_(None),
        ).scalar() or 0
        item = _teacher_summary(row, total, pending)
        item["question_count"] = question_counts.get(row.id, 0)
        result.append(item)
    return result


@router.get("/teacher/assignments/{assignment_id}")
def get_assignment(
    assignment_id: int,
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """作业详情与提交列表(AI 建议与正式成绩分开展示)"""
    row = _owned_assignment(db, assignment_id, teacher)
    subs = (
        db.query(Submission, User)
        .join(User, Submission.student_id == User.id)
        .filter(
            Submission.assignment_id == row.id,
            Submission.status == "submitted",
        )
        .order_by(Submission.id.desc())
        .all()
    )
    submissions = [
        {
            "id": sub.id,
            "student_id": sub.student_id,
            "student_name": user.name,
            "content": sub.content,
            "attachment_url": sub.attachment_url,
            "ai_score": sub.ai_score,
            "ai_feedback": sub.ai_feedback,
            "ai_graded_at": sub.ai_graded_at,
            "score": sub.score,
            "feedback": sub.feedback,
            "confirmed": sub.confirmed_at is not None,
            "confirmed_at": sub.confirmed_at,
            "submitted_at": sub.submitted_at or sub.created_at,
        }
        for sub, user in subs
    ]
    answer_rows = db.query(AssignmentAnswer).filter(
        AssignmentAnswer.submission_id.in_([s["id"] for s in submissions] or [0])
    ).all()
    answers_by_sub = {}
    for answer in answer_rows:
        answers_by_sub.setdefault(answer.submission_id, {})[str(answer.question_id)] = {
            "answer": answer.answer,
            "awarded_score": answer.awarded_score,
            "is_correct": answer.is_correct,
        }
    for item in submissions:
        item["answers"] = answers_by_sub.get(item["id"], {})

    pairs = _assignment_question_rows(db, row.id)
    data = _teacher_summary(row, len(submissions), sum(
        1 for s in submissions if not s["confirmed"]
    ))
    data["reference_answer"] = row.reference_answer
    data["questions"] = [
        _question_payload(question, link, True) for link, question in pairs
    ]
    data["submissions"] = submissions
    return data


@router.post("/teacher/assignments/{assignment_id}/publish")
def publish_assignment(
    assignment_id: int,
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
    confirm: bool = False,
):
    row = _owned_assignment(db, assignment_id, teacher)
    action = authorize_write(
        db, teacher, "assignment.publish", confirmed=confirm,
        target_type="assignment", target_id=row.id,
        detail={"title": row.title, "from": row.status},
    )
    row.status = "published"
    notify_task_students(
        db, "assignment", row.id, row.title, row.course_id, row.class_id,
        f"/student/assignments?assignment_id={row.id}",
    )
    record_executed(
        db, teacher, action, target_type="assignment", target_id=row.id,
        detail={"title": row.title, "status": "published"},
    )
    db.commit()
    return {"id": row.id, "status": row.status}


@router.post("/teacher/assignments/{assignment_id}/close")
def close_assignment(
    assignment_id: int,
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
    confirm: bool = False,
):
    row = _owned_assignment(db, assignment_id, teacher)
    action = authorize_write(
        db, teacher, "assignment.close", confirmed=confirm,
        target_type="assignment", target_id=row.id,
        detail={"title": row.title, "from": row.status},
    )
    row.status = "closed"
    record_executed(
        db, teacher, action, target_type="assignment", target_id=row.id,
        detail={"title": row.title, "status": "closed"},
    )
    db.commit()
    return {"id": row.id, "status": row.status}


@router.post("/teacher/assignments/{assignment_id}/allow-late")
def set_allow_late(
    assignment_id: int,
    enabled: bool,
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    row = _owned_assignment(db, assignment_id, teacher)
    row.allow_late = enabled
    db.commit()
    return {"id": row.id, "allow_late": row.allow_late}


@router.post("/teacher/submissions/{submission_id}/ai-grade")
async def ai_grade_submission(
    submission_id: int,
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """生成 AI 建议评分:只写 ai_* 字段,不改变正式成绩"""
    sub = _owned_submission(db, submission_id, teacher)
    if sub.status != "submitted":
        raise HTTPException(status_code=400, detail="草稿不参与教师批改")
    assignment = db.query(Assignment).filter(
        Assignment.id == sub.assignment_id
    ).first()
    action = authorize_write(
        db, teacher, "assignment.ai_grade", confirmed=True,
        target_type="submission", target_id=sub.id,
        detail={"assignment_id": sub.assignment_id},
    )
    result = None
    pairs = _assignment_question_rows(db, assignment.id)
    text_answer = (sub.content or "").strip()
    if pairs:
        # 组题作业:客观题建议分已在提交时生成,AI 只补充文本作答点评
        if text_answer:
            result = await grade_submission(
                assignment.title, assignment.description, text_answer,
                assignment.reference_answer,
            )
            if sub.ai_score is None:
                sub.ai_score = result["score"]
            prefix = (sub.ai_feedback + "\n") if sub.ai_feedback else ""
            sub.ai_feedback = f"{prefix}AI 文本点评：{result['feedback']}"
        elif not sub.ai_feedback:
            sub.ai_feedback = "客观题已自动判分，暂无文本作答可点评"
    else:
        result = await grade_submission(
            assignment.title, assignment.description, text_answer,
            assignment.reference_answer,
        )
        sub.ai_score = result["score"]
        sub.ai_feedback = result["feedback"]
    sub.ai_graded_at = datetime.utcnow()
    record_executed(
        db, teacher, action, target_type="submission", target_id=sub.id,
        detail={"ai_score": sub.ai_score, "source": (result or {}).get("source", "objective")},
    )
    db.commit()
    return {
        "submission_id": sub.id,
        "ai_score": sub.ai_score,
        "ai_feedback": sub.ai_feedback,
        "source": (result or {}).get("source", "objective"),
        "confirmed": sub.confirmed_at is not None,
    }


@router.post("/teacher/submissions/{submission_id}/confirm")
def confirm_grade(
    submission_id: int,
    req: GradeConfirmRequest,
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """教师确认评分:写入正式 score/feedback 后学生才可见"""
    sub = _owned_submission(db, submission_id, teacher)
    if sub.status != "submitted":
        raise HTTPException(status_code=400, detail="草稿不参与教师批改")
    score = req.score if req.score is not None else sub.ai_score
    if score is None:
        raise HTTPException(status_code=400, detail="请填写分数，或先生成自动判分建议")
    action = authorize_write(
        db, teacher, "assignment.grade_confirm", confirmed=True,
        target_type="submission", target_id=sub.id,
        detail={"assignment_id": sub.assignment_id, "score": score},
    )
    sub.score = score
    sub.feedback = req.feedback if req.feedback is not None else sub.ai_feedback
    sub.confirmed_at = datetime.utcnow()
    sub.confirmed_by = teacher.id
    # 确认后再回填正确答案/解析到错题本,避免提前泄题
    _reflow_assignment_wrong_questions(db, sub.assignment_id, sub)
    record_executed(
        db, teacher, action, target_type="submission", target_id=sub.id,
        detail={"score": sub.score},
    )
    db.commit()
    return {
        "submission_id": sub.id,
        "score": sub.score,
        "feedback": sub.feedback,
        "confirmed": True,
    }


@router.post("/teacher/assignments/batch-publish")
def batch_publish_assignments(
    req: AssignmentBatchPublishRequest,
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
    confirm: bool = False,
):
    """批量发布作业:默认只预演,确认后统一审批并一次性提交"""
    result = BatchResult(dry_run=req.dry_run)
    ids = list(dict.fromkeys(req.assignment_ids))
    rows = db.query(Assignment).filter(Assignment.id.in_(ids)).all()
    found = {row.id: row for row in rows}
    changed = []
    for assignment_id in ids:
        row = found.get(assignment_id)
        if row is None:
            result.failed.append(BatchItemError(id=assignment_id, reason="作业不存在"))
            continue
        if teacher.role != "admin" and row.teacher_id != teacher.id:
            result.skipped.append(
                BatchItemError(id=assignment_id, reason="只能操作自己发布的作业")
            )
            continue
        if row.status == "published":
            result.skipped.append(BatchItemError(id=assignment_id, reason="作业已发布"))
            continue
        changed.append(row)

    result.affected = [row.id for row in changed]
    if req.dry_run or not changed:
        return result

    action = authorize_write(
        db, teacher, "assignment.publish", confirmed=confirm,
        target_type="assignment", target_id=changed[0].id,
        detail={"assignment_ids": result.affected, "count": len(changed)},
    )
    for row in changed:
        row.status = "published"
        notify_task_students(
            db, "assignment", row.id, row.title, row.course_id, row.class_id,
            f"/student/assignments?assignment_id={row.id}",
        )
    record_executed(
        db, teacher, action, target_type="assignment", target_id=None,
        detail={"assignment_ids": result.affected, "count": len(changed)},
    )
    db.commit()
    return result


@router.post("/teacher/assignments/{assignment_id}/remind")
def remind_assignment(
    assignment_id: int,
    req: AssignmentRemindRequest,
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """提醒未提交学生:默认只预演,按批次幂等写入站内通知"""
    row = _owned_assignment(db, assignment_id, teacher)
    if row.class_id is not None:
        roster = [uid for (uid,) in db.query(ClassMember.student_id).filter(
            ClassMember.class_id == row.class_id,
            ClassMember.status == "active",
        ).all()]
    elif row.course_id is not None:
        roster = [uid for (uid,) in db.query(CourseEnrollment.student_id).filter(
            CourseEnrollment.course_id == row.course_id,
        ).all()]
    else:
        roster = []
    submitted = {
        uid for (uid,) in db.query(Submission.student_id).filter(
            Submission.assignment_id == row.id,
            Submission.status == "submitted",
        ).all()
    }
    targets = sorted(set(roster) - submitted)
    result = BatchResult(dry_run=req.dry_run, affected=targets)
    if req.dry_run or not targets:
        return result

    message = (req.message or "").strip() or f"作业“{row.title}”尚未提交，请尽快完成。"
    batch = uuid.uuid4().hex[:8]
    affected = []
    for user_id in targets:
        created = create_notification(
            db=db,
            user_id=user_id,
            category="assignment",
            title=f"作业提醒：{row.title}",
            message=message,
            link_url=f"/student/assignments?assignment_id={row.id}",
            source_type="assignment",
            source_id=f"{row.id}:remind:{batch}",
        )
        if created is None:
            result.skipped.append(
                BatchItemError(id=user_id, reason="学生已关闭作业通知")
            )
        else:
            affected.append(user_id)
    result.affected = affected
    db.commit()
    return result


@router.post("/teacher/students/{student_id}/feedback")
def give_student_feedback(
    student_id: int,
    req: StudentFeedbackRequest,
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
    confirm: bool = False,
):
    """教师对指定学生作业给出成绩与反馈,等价于确认该次提交"""
    row = _owned_assignment(db, req.assignment_id, teacher)
    sub = db.query(Submission).filter(
        Submission.assignment_id == row.id,
        Submission.student_id == student_id,
    ).first()
    if not sub:
        raise HTTPException(status_code=404, detail="该学生尚未提交作业")
    if sub.status != "submitted":
        raise HTTPException(status_code=400, detail="该学生尚未正式提交")

    action = authorize_write(
        db, teacher, "assignment.grade_confirm", confirmed=confirm,
        target_type="submission", target_id=sub.id,
        detail={
            "assignment_id": row.id,
            "student_id": student_id,
            "score": req.score,
        },
    )
    sub.score = req.score
    sub.feedback = req.feedback if req.feedback is not None else sub.ai_feedback
    sub.confirmed_at = datetime.utcnow()
    sub.confirmed_by = teacher.id
    record_executed(
        db, teacher, action, target_type="submission", target_id=sub.id,
        detail={"assignment_id": row.id, "student_id": student_id, "score": sub.score},
    )
    db.commit()
    return {
        "submission_id": sub.id,
        "assignment_id": row.id,
        "student_id": student_id,
        "score": sub.score,
        "feedback": sub.feedback,
        "confirmed_at": sub.confirmed_at,
    }


@router.post("/teacher/courses/{course_id}/announcement")
def publish_course_announcement(
    course_id: int,
    req: CourseAnnouncementRequest,
    teacher: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """按课程发布公告:落到该课程下的班级公告板,一个班级一条"""
    course = _owned_course(db, course_id, teacher)
    content = (req.content or "").strip()
    if not content:
        raise HTTPException(status_code=400, detail="公告内容不能为空")
    query = db.query(Classroom).filter(Classroom.course_id == course.id)
    if req.class_id is not None:
        query = query.filter(Classroom.id == req.class_id)
    classes = query.all()
    if not classes:
        raise HTTPException(status_code=404, detail="班级不存在或不属于该课程")

    announcements = []
    for classroom in classes:
        row = ClassAnnouncement(
            class_id=classroom.id, author_id=teacher.id, content=content,
        )
        db.add(row)
        db.flush()
        announcements.append({"id": row.id, "class_id": classroom.id})
    db.commit()
    return {
        "course_id": course.id,
        "announcements": announcements,
        "count": len(announcements),
    }


# ---------- 学生端 ----------

def _student_submission_state(sub: Submission | None, due_passed: bool) -> str:
    if sub is None:
        return "overdue" if due_passed else "not_submitted"
    if sub.status == "draft":
        return "draft"
    if sub.confirmed_at is not None:
        return "graded"
    return "pending_review"


@router.get("/student/assignments")
def list_my_assignments(
    student: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    """我的作业:仅已发布且命中目标"""
    conditions = _student_conditions(db, student)
    if not conditions:
        return []
    rows = (
        db.query(Assignment)
        .filter(Assignment.status == "published", or_(*conditions))
        .order_by(Assignment.id.desc())
        .limit(50)
        .all()
    )
    teachers = {
        u.id: u.name for u in db.query(User).filter(
            User.id.in_([r.teacher_id for r in rows] or [0])
        ).all()
    }
    courses = {
        c.id: c.name for c in db.query(Course).filter(
            Course.id.in_([r.course_id for r in rows if r.course_id] or [0])
        ).all()
    }
    subs = {
        s.assignment_id: s for s in db.query(Submission).filter(
            Submission.student_id == student.id,
            Submission.assignment_id.in_([r.id for r in rows] or [0]),
        ).all()
    }
    question_counts = dict(
        db.query(AssignmentQuestion.assignment_id, func.count(AssignmentQuestion.id))
        .filter(AssignmentQuestion.assignment_id.in_([r.id for r in rows] or [0]))
        .group_by(AssignmentQuestion.assignment_id)
        .all()
    )
    result = []
    for row in rows:
        sub = subs.get(row.id)
        result.append({
            "id": row.id,
            "title": row.title,
            "kind": row.kind,
            "description": row.description,
            "course_id": row.course_id,
            "course_name": courses.get(row.course_id),
            "teacher_name": teachers.get(row.teacher_id, ""),
            "due_at": row.due_at,
            "allow_late": row.allow_late,
            "created_at": row.created_at,
            "question_count": question_counts.get(row.id, 0),
            "state": _student_submission_state(sub, _due_passed(row)),
            "score": sub.score if sub and sub.confirmed_at else None,
        })
    return result


@router.get("/student/assignments/{assignment_id}")
def get_my_assignment(
    assignment_id: int,
    student: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    """作业详情:截止前不下发参考答案;未确认的 AI 建议不下发"""
    row = _visible_assignment(db, assignment_id, student)
    sub = db.query(Submission).filter(
        Submission.assignment_id == row.id,
        Submission.student_id == student.id,
    ).first()
    due_passed = _due_passed(row)
    my_submission = None
    pairs = _assignment_question_rows(db, row.id)
    if sub:
        answer_map = _submission_answer_map(db, sub.id)
        my_answers = {}
        for link, question in pairs:
            answer = answer_map.get(question.id)
            if answer is None:
                continue
            item = {"answer": answer.answer}
            if sub.confirmed_at is not None:
                item["awarded_score"] = answer.awarded_score
                item["is_correct"] = answer.is_correct
            my_answers[str(question.id)] = item
        my_submission = {
            "id": sub.id,
            "content": sub.content,
            "attachment_url": sub.attachment_url,
            "status": sub.status,
            "submitted_at": sub.submitted_at or sub.created_at if sub.status == "submitted" else None,
            "confirmed": sub.confirmed_at is not None,
            "score": sub.score if sub.confirmed_at else None,
            "feedback": sub.feedback if sub.confirmed_at else None,
            "answers": my_answers,
        }
    return {
        "id": row.id,
        "title": row.title,
        "kind": row.kind,
        "description": row.description,
        "course_id": row.course_id,
        "due_at": row.due_at,
        "allow_late": row.allow_late,
        "status": row.status,
        "due_passed": due_passed,
        "reference_answer": row.reference_answer if due_passed else None,
        "questions": [
            _question_payload(question, link, due_passed)
            for link, question in pairs
        ],
        "state": _student_submission_state(sub, due_passed),
        "my_submission": my_submission,
    }


@router.post("/student/assignments/{assignment_id}/submit")
def submit_assignment(
    assignment_id: int,
    req: SubmissionCreate,
    student: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    """保存私有草稿或正式提交;已确认评分的提交不可修改"""
    row = _visible_assignment(db, assignment_id, student, include_closed=True)
    if row.status != "published":
        raise HTTPException(status_code=400, detail="作业已关闭，无法提交")
    if _due_passed(row) and (req.draft or not row.allow_late):
        detail = "已过截止时间，无法保存草稿" if req.draft else "已过截止时间，无法提交"
        raise HTTPException(status_code=400, detail=detail)

    sub = db.query(Submission).filter(
        Submission.assignment_id == row.id,
        Submission.student_id == student.id,
    ).first()
    if sub and sub.confirmed_at is not None:
        raise HTTPException(status_code=400, detail="作业已批改，不能再次提交")
    if sub and sub.status == "submitted" and req.draft:
        raise HTTPException(status_code=400, detail="正式提交后不能回退为草稿")

    pairs = _assignment_question_rows(db, row.id)
    allowed_ids = {question.id for _, question in pairs}
    normalized_answers = {}
    for raw_id, value in (req.answers or {}).items():
        try:
            question_id = int(raw_id)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="题目编号不合法")
        if question_id not in allowed_ids:
            raise HTTPException(status_code=400, detail="作答包含不属于该作业的题目")
        normalized_answers[question_id] = str(value or "").strip()[:5000]
    if req.answers and not allowed_ids:
        raise HTTPException(status_code=400, detail="该作业未配置题目，请直接填写文本作答")

    content = (req.content or "").strip()
    if sub is None:
        sub = Submission(
            assignment_id=row.id,
            student_id=student.id,
            content=content,
            attachment_url=req.attachment_url,
        )
        db.add(sub)
    else:
        sub.content = content
        sub.attachment_url = req.attachment_url
        # 内容变更后,旧的 AI 建议失效
        sub.ai_score = None
        sub.ai_feedback = None
        sub.ai_graded_at = None
    sub.status = "draft" if req.draft else "submitted"
    sub.submitted_at = None if req.draft else datetime.utcnow()
    db.flush()

    if pairs:
        existing = _submission_answer_map(db, sub.id)
        for question_id in allowed_ids:
            answer = existing.get(question_id)
            if answer is None:
                answer = AssignmentAnswer(
                    submission_id=sub.id,
                    question_id=question_id,
                    answer="",
                )
                db.add(answer)
            answer.answer = normalized_answers.get(question_id, "")
        db.flush()
        if req.draft:
            sub.ai_score = None
            sub.ai_feedback = None
            sub.ai_graded_at = None
        else:
            suggestion, feedback = _auto_grade_answers(db, row.id, sub)
            sub.ai_score = suggestion
            sub.ai_feedback = feedback
            sub.ai_graded_at = datetime.utcnow()
            _reflow_assignment_wrong_questions(db, row.id, sub)

    db.commit()
    db.refresh(sub)
    return {
        "id": sub.id,
        "assignment_id": row.id,
        "state": "draft" if req.draft else "pending_review",
        "status": sub.status,
        "submitted_at": sub.submitted_at,
    }
