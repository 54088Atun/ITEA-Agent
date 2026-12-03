"""生成学生端完整学习链路的演示数据(幂等,可重复执行)

覆盖:课程/班级/选课、知识点掌握度、错题本(含 AI 复盘分析)、复习计划、
作业(已批改/待批改/未提交)、考试记录、面试记录。

用法(backend 目录):
    python scripts/seed_demo_data.py
    python scripts/seed_demo_data.py --student-email student@test.com --teacher-email teacher@test.com
    python scripts/seed_demo_data.py --clean   # 先清理本脚本生成的数据再重建
"""
import argparse
import json
import secrets
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.security import hash_password  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models.assignment import (  # noqa: E402
    Assignment, AssignmentAnswer, AssignmentQuestion, Submission,
)
from app.models.classroom import (  # noqa: E402
    ClassMember, Classroom, CourseEnrollment,
)
from app.models.course import Course, KnowledgePoint  # noqa: E402
from app.models.exam import Exam, ExamQuestion, ExamRecord  # noqa: E402
from app.models.interview import InterviewRecord  # noqa: E402
from app.models.profile import (  # noqa: E402
    MasteryRecord, ReviewPlan, StudentProfile, WrongQuestion,
)
from app.models.question import Question  # noqa: E402
from app.models.user import User  # noqa: E402

SEED_SOURCE = "seed_demo"
MARK = "演示·"

KP_NAMES = ["等价类划分", "边界值分析", "黑盒测试方法", "白盒测试方法", "缺陷管理"]

WRONG_QUESTIONS = [
    {
        "slug": "wq1",
        "kp": "等价类划分",
        "error_type": "概念不清",
        "question": "对输入范围 1-100 的整数设计测试用例，以下说法正确的是？\nA. 只需测试 1 和 100\nB. 需要划分有效等价类与无效等价类\nC. 只需要无效等价类\nD. 随机取 10 个值即可",
        "my_answer": "A",
        "correct_answer": "B",
        "analysis": "等价类划分要把输入域划分为有效等价类和无效等价类，每类至少取一个代表值。",
        "ai_analysis": "你把“边界值”和“等价类”混在了一起：只取 1 和 100 是边界值思路，恰好漏掉了中间的有效等价类代表值。\n\n建议：先列出输入域（1-100 有效，<1 与 >100 无效），每类各取一个值，再单独补边界 0/1/100/101。",
    },
    {
        "slug": "wq2",
        "kp": "边界值分析",
        "error_type": "思路偏差",
        "question": "年龄字段要求 18-60 岁，边界值测试应优先覆盖哪些取值？",
        "my_answer": "18、60",
        "correct_answer": "17、18、19、59、60、61",
        "analysis": "边界值分析取边界值及其两侧相邻值，才能发现边界判断错误。",
        "ai_analysis": "你只取了边界本身，没有取边界两侧。若代码写成 `age > 18 && age < 60`，只测 18 和 60 仍会通过。\n\n建议：固定取 min-1、min、min+1、max-1、max、max+1 六个点。",
    },
    {
        "slug": "wq3",
        "kp": "黑盒测试方法",
        "error_type": "概念不清",
        "question": "下列哪一项不属于黑盒测试方法？\nA. 等价类划分\nB. 边界值分析\nC. 语句覆盖\nD. 判定表",
        "my_answer": "B",
        "correct_answer": "C",
        "analysis": "语句覆盖基于代码内部结构，属于白盒测试；其余均为黑盒方法。",
        "ai_analysis": "判断方法归属时抓住“是否看代码内部结构”。语句覆盖必须读源码统计执行路径，因此是白盒。\n\n记忆口诀：等价类、边界值、判定表、因果图、场景法 → 黑盒；语句/判定/条件/路径覆盖 → 白盒。",
    },
    {
        "slug": "wq4",
        "kp": "白盒测试方法",
        "error_type": "逻辑错误",
        "question": "某程序有两个独立 if 分支，要覆盖所有真/假组合，至少需要几个测试用例？",
        "my_answer": "2",
        "correct_answer": "4",
        "analysis": "两个独立条件各有真/假，条件组合覆盖需要 2×2=4 个用例。",
        "ai_analysis": "你按“每个分支各测一次”计算，那是语句覆盖的思路。条件组合覆盖要枚举条件的全部真假组合。\n\n建议画真值表：T/T、T/F、F/T、F/F，共 4 组。",
    },
    {
        "slug": "wq5",
        "kp": "缺陷管理",
        "error_type": "粗心大意",
        "question": "提交缺陷报告时，哪项信息最容易被遗漏但最关键？",
        "my_answer": "缺陷标题",
        "correct_answer": "可复现步骤与环境信息",
        "analysis": "没有可复现步骤和环境信息，开发无法定位问题，缺陷报告价值大幅降低。",
        "ai_analysis": "标题决定“看不看”，复现步骤决定“能不能修”。你的答案只说对了一半。\n\n建议模板：环境 → 前置条件 → 操作步骤 → 实际结果 → 期望结果 → 附件日志/截图。",
    },
    {
        "slug": "wq6",
        "kp": "等价类划分",
        "error_type": "方法不当",
        "question": "登录密码要求 8-20 位且必须包含字母和数字，用等价类划分至少需要几类有效输入？",
        "my_answer": "1",
        "correct_answer": "至少覆盖纯字母数字组合、含特殊字符、长度边界等代表类",
        "analysis": "有效等价类不止一类：长度 8/20、字符组合方式都会形成不同有效类。",
        "ai_analysis": "你把“有效输入”当成一个大类。规则包含长度与字符两类约束，应分别划分有效/无效等价类再组合。\n\n建议先列规则表，再逐条生成有效类，最后补无效类（过短、过长、纯数字、纯字母）。",
    },
]


def _get_user(db, email, role, password):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        # 与登录页「演示老师/演示学生」按钮配套的账号,不存在则自动创建
        user = User(
            email=email,
            name="演示老师" if role == "teacher" else "演示学生",
            role=role,
            password_hash=hash_password(password),
            status="active",
            email_verified_at=datetime.utcnow(),
        )
        db.add(user)
        db.flush()
        print(f"created {role}: {email}")
    user.status = "active"
    user.role = user.role or role
    user.email_verified_at = user.email_verified_at or datetime.utcnow()
    return user


def _ensure_course(db, teacher, course_id=None):
    query = db.query(Course).filter(
        Course.teacher_id == teacher.id, Course.deleted_at.is_(None),
    )
    course = query.filter(Course.id == course_id).first() if course_id else query.first()
    if course:
        return course
    course = Course(
        teacher_id=teacher.id, name="软件测试基础", code=f"DEMO{secrets.randbelow(9000) + 1000}",
        semester="2026秋", syllabus="演示课程:覆盖等价类、边界值、黑盒/白盒与缺陷管理",
        audit_status="approved",
    )
    db.add(course)
    db.flush()
    return course


def _ensure_kps(db, course):
    kps = db.query(KnowledgePoint).filter(KnowledgePoint.course_id == course.id).all()
    by_name = {kp.name: kp for kp in kps}
    for name in KP_NAMES:
        if name not in by_name:
            kp = KnowledgePoint(course_id=course.id, name=name, description=f"{name}演示知识点")
            db.add(kp)
            db.flush()
            by_name[name] = kp
    return by_name


def _ensure_class(db, teacher, course, student):
    classroom = db.query(Classroom).filter(
        Classroom.teacher_id == teacher.id,
        Classroom.course_id == course.id,
        Classroom.status == "active",
    ).first()
    if not classroom:
        invite = f"DEMO{secrets.token_hex(2).upper()}"
        while db.query(Classroom).filter(Classroom.invite_code == invite).first():
            invite = f"DEMO{secrets.token_hex(2).upper()}"
        classroom = Classroom(
            teacher_id=teacher.id, course_id=course.id,
            name=f"{course.name} 演示班", semester="2026秋", invite_code=invite,
        )
        db.add(classroom)
        db.flush()
    member = db.query(ClassMember).filter(
        ClassMember.class_id == classroom.id,
        ClassMember.student_id == student.id,
    ).first()
    if not member:
        db.add(ClassMember(
            class_id=classroom.id, student_id=student.id,
            role="student", status="active",
        ))
    enrollment = db.query(CourseEnrollment).filter(
        CourseEnrollment.course_id == course.id,
        CourseEnrollment.student_id == student.id,
    ).first()
    if not enrollment:
        db.add(CourseEnrollment(
            course_id=course.id, student_id=student.id,
            source="class", class_id=classroom.id,
        ))
    return classroom


def _ensure_profile(db, student, course):
    profile = db.query(StudentProfile).filter(
        StudentProfile.user_id == student.id,
        StudentProfile.course_id == course.id,
    ).first()
    if not profile:
        profile = StudentProfile(user_id=student.id, course_id=course.id)
        db.add(profile)
        db.flush()
    profile.overall_progress = 62
    return profile


def _ensure_mastery(db, profile, kps):
    levels = {"等价类划分": 42, "边界值分析": 55, "黑盒测试方法": 76,
              "白盒测试方法": 63, "缺陷管理": 85}
    for name, kp in kps.items():
        row = db.query(MasteryRecord).filter(
            MasteryRecord.profile_id == profile.id,
            MasteryRecord.kp_id == kp.id,
        ).first()
        level = levels.get(name, 60)
        if row:
            row.mastery_level = level
        else:
            db.add(MasteryRecord(
                profile_id=profile.id, kp_id=kp.id, mastery_level=level,
            ))


def _ensure_wrong_questions(db, profile, kps):
    rows = []
    for item in WRONG_QUESTIONS:
        kp = kps.get(item["kp"])
        row = db.query(WrongQuestion).filter(
            WrongQuestion.profile_id == profile.id,
            WrongQuestion.source_type == SEED_SOURCE,
            WrongQuestion.source_id == item["slug"],
        ).first()
        if not row:
            row = WrongQuestion(
                profile_id=profile.id,
                source_type=SEED_SOURCE,
                source_id=item["slug"],
                question_content=item["question"],
            )
            db.add(row)
        row.kp_id = kp.id if kp else None
        row.error_type = item["error_type"]
        row.my_answer = item["my_answer"]
        row.correct_answer = item["correct_answer"]
        row.analysis = item["analysis"]
        row.ai_analysis = item["ai_analysis"]
        db.flush()
        rows.append(row)
    return rows


def _ensure_review_plans(db, wrong_rows):
    now = datetime.utcnow().replace(microsecond=0)
    for index, row in enumerate(wrong_rows):
        has_plan = db.query(ReviewPlan).filter(
            ReviewPlan.wrong_question_id == row.id,
        ).first()
        if has_plan:
            continue
        db.add(ReviewPlan(
            wrong_question_id=row.id,
            next_review_at=now - timedelta(hours=2 + index),
            review_count=index % 3,
            interval_days=2,
            status="pending",
        ))
        db.add(ReviewPlan(
            wrong_question_id=row.id,
            next_review_at=now + timedelta(days=2 + index),
            review_count=0,
            interval_days=4,
            status="pending",
        ))


def _question(db, teacher, course, stem, qtype, options, answer, analysis):
    row = db.query(Question).filter(
        Question.teacher_id == teacher.id,
        Question.course_id == course.id,
        Question.stem == stem,
    ).first()
    if row:
        return row
    row = Question(
        teacher_id=teacher.id, course_id=course.id, type=qtype, stem=stem,
        options=json.dumps(options, ensure_ascii=False) if options else None,
        answer=answer, analysis=analysis, difficulty=3,
        source=SEED_SOURCE, status="active",
    )
    db.add(row)
    db.flush()
    return row


def _options(*pairs):
    return [{"key": k, "text": v} for k, v in pairs]


def _ensure_assignment(db, teacher, course, title, description, questions,
                       due_days, student=None, answers=None, graded=False):
    """questions: [(Question, score)]"""
    assignment = db.query(Assignment).filter(
        Assignment.teacher_id == teacher.id,
        Assignment.title == title,
    ).first()
    now = datetime.utcnow().replace(microsecond=0)
    if not assignment:
        assignment = Assignment(
            teacher_id=teacher.id, course_id=course.id,
            title=title, kind="homework", description=description,
            due_at=now + timedelta(days=due_days),
            allow_late=True, status="published",
        )
        db.add(assignment)
        db.flush()
    existing_links = {
        link.question_id for link in db.query(AssignmentQuestion).filter(
            AssignmentQuestion.assignment_id == assignment.id,
        ).all()
    }
    for index, (question, score) in enumerate(questions):
        if question.id not in existing_links:
            db.add(AssignmentQuestion(
                assignment_id=assignment.id, question_id=question.id,
                score=score, sort=index,
            ))
    if student is None:
        return assignment

    sub = db.query(Submission).filter(
        Submission.assignment_id == assignment.id,
        Submission.student_id == student.id,
    ).first()
    if sub:
        return assignment
    sub = Submission(
        assignment_id=assignment.id, student_id=student.id,
        content="演示提交:按题库逐题作答", status="submitted",
        submitted_at=now - timedelta(days=1),
        ai_score=67 if graded else 50,
        ai_feedback="客观题自动判分,文本部分请教师复核" if graded else "客观题建议分,待教师确认",
        ai_graded_at=now - timedelta(days=1),
    )
    if graded:
        sub.score = 67
        sub.feedback = "客观题判分准确,注意边界值细节。"
        sub.confirmed_at = now - timedelta(hours=12)
        sub.confirmed_by = teacher.id
    db.add(sub)
    db.flush()
    for question, score in questions:
        given = (answers or {}).get(question.id, "")
        ok = given.upper() == str(question.answer or "").upper()
        db.add(AssignmentAnswer(
            submission_id=sub.id, question_id=question.id,
            answer=given, awarded_score=score if ok else 0, is_correct=ok,
        ))
    return assignment


def _ensure_exam(db, teacher, course, questions):
    title = f"{MARK}阶段测验（已结束）"
    exam = db.query(Exam).filter(
        Exam.teacher_id == teacher.id, Exam.title == title,
    ).first()
    if not exam:
        exam = Exam(
            teacher_id=teacher.id, course_id=course.id, title=title,
            description="演示考试:覆盖等价类与边界值",
            duration_minutes=45, total_score=30, status="closed",
        )
        db.add(exam)
        db.flush()
    existing = {
        row.question_id for row in db.query(ExamQuestion).filter(
            ExamQuestion.exam_id == exam.id,
        ).all()
    }
    for index, (question, score) in enumerate(questions):
        if question.id not in existing:
            db.add(ExamQuestion(
                exam_id=exam.id, question_id=question.id,
                score=score, sort=index,
            ))
    return exam


def _ensure_exam_record(db, exam, student, questions, answers):
    record = db.query(ExamRecord).filter(
        ExamRecord.exam_id == exam.id, ExamRecord.student_id == student.id,
    ).first()
    if record:
        return
    correct = sum(
        1 for q, _ in questions
        if str(answers.get(q.id, "")).upper() == str(q.answer or "").upper()
    )
    db.add(ExamRecord(
        exam_id=exam.id, student_id=student.id,
        answers=json.dumps({str(q.id): answers.get(q.id, "") for q, _ in questions}),
        total_score=20, correct_count=correct, question_count=len(questions),
        submitted_at=datetime.utcnow() - timedelta(days=3),
    ))


def _ensure_interviews(db, profile):
    if db.query(InterviewRecord).filter(
        InterviewRecord.profile_id == profile.id,
        InterviewRecord.feedback.like(f"{MARK}%"),
    ).first():
        return
    db.add(InterviewRecord(
        profile_id=profile.id, round=1,
        question="请说明黑盒测试与白盒测试的区别,并各举一个方法。",
        answer="黑盒不看内部实现,白盒看代码逻辑。",
        score=72,
        score_dimensions=json.dumps(
            {"表达": 75, "准确性": 70, "深度": 68, "应变": 75}, ensure_ascii=False,
        ),
        feedback="演示·概念基本正确,但方法举例不够具体,建议补充等价类与语句覆盖。",
        visibility="private",
    ))
    db.add(InterviewRecord(
        profile_id=profile.id, round=2,
        question="如果线上出现一个偶现缺陷,你会怎么设计复现步骤?",
        answer="先收集环境与日志,再按操作路径逐步缩小范围。",
        score=81,
        score_dimensions=json.dumps(
            {"表达": 82, "准确性": 80, "深度": 78, "应变": 84}, ensure_ascii=False,
        ),
        feedback="演示·思路清晰,可再补充最小化复现与版本回退策略。",
        visibility="private",
    ))


def clean(db, teacher):
    """清理本脚本生成的数据(仅演示标记)"""
    titles = db.query(Assignment.id).filter(
        Assignment.teacher_id == teacher.id,
        Assignment.title.like(f"{MARK}%"),
    ).all()
    assignment_ids = [row[0] for row in titles]
    if assignment_ids:
        sub_ids = [row[0] for row in db.query(Submission.id).filter(
            Submission.assignment_id.in_(assignment_ids),
        ).all()]
        if sub_ids:
            db.query(AssignmentAnswer).filter(
                AssignmentAnswer.submission_id.in_(sub_ids),
            ).delete(synchronize_session=False)
        db.query(Submission).filter(
            Submission.assignment_id.in_(assignment_ids),
        ).delete(synchronize_session=False)
        db.query(AssignmentQuestion).filter(
            AssignmentQuestion.assignment_id.in_(assignment_ids),
        ).delete(synchronize_session=False)
        db.query(Assignment).filter(Assignment.id.in_(assignment_ids)).delete(
            synchronize_session=False,
        )
    exam_ids = [row[0] for row in db.query(Exam.id).filter(
        Exam.teacher_id == teacher.id, Exam.title.like(f"{MARK}%"),
    ).all()]
    if exam_ids:
        db.query(ExamRecord).filter(ExamRecord.exam_id.in_(exam_ids)).delete(
            synchronize_session=False,
        )
        db.query(ExamQuestion).filter(ExamQuestion.exam_id.in_(exam_ids)).delete(
            synchronize_session=False,
        )
        db.query(Exam).filter(Exam.id.in_(exam_ids)).delete(synchronize_session=False)
    wrong_ids = [row[0] for row in db.query(WrongQuestion.id).filter(
        WrongQuestion.source_type == SEED_SOURCE,
    ).all()]
    if wrong_ids:
        db.query(ReviewPlan).filter(
            ReviewPlan.wrong_question_id.in_(wrong_ids),
        ).delete(synchronize_session=False)
        db.query(WrongQuestion).filter(WrongQuestion.id.in_(wrong_ids)).delete(
            synchronize_session=False,
        )
    db.query(Question).filter(Question.source == SEED_SOURCE).delete(
        synchronize_session=False,
    )
    db.query(InterviewRecord).filter(
        InterviewRecord.feedback.like(f"{MARK}%"),
    ).delete(synchronize_session=False)
    db.commit()


def main():
    parser = argparse.ArgumentParser(description="生成学生端演示数据")
    parser.add_argument("--student-email", default="2023010101@campus.edu")
    parser.add_argument("--teacher-email", default="t1001@campus.edu")
    parser.add_argument("--password", default="Demo@123456",
                        help="账号不存在时的初始密码(与登录页演示按钮一致)")
    parser.add_argument("--course-id", type=int, default=None)
    parser.add_argument("--clean", action="store_true", help="先清理演示数据再重建")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        student = _get_user(db, args.student_email, "student", args.password)
        teacher = _get_user(db, args.teacher_email, "teacher", args.password)
        if args.clean:
            clean(db, teacher)
        course = _ensure_course(db, teacher, args.course_id)
        kps = _ensure_kps(db, course)
        _ensure_class(db, teacher, course, student)
        profile = _ensure_profile(db, student, course)
        _ensure_mastery(db, profile, kps)
        wrong_rows = _ensure_wrong_questions(db, profile, kps)
        _ensure_review_plans(db, wrong_rows)
        _ensure_interviews(db, profile)

        q1 = _question(
            db, teacher, course,
            "等价类划分中,有效等价类指的是?",
            "single", _options(("A", "合理的输入集合"), ("B", "非法输入集合")),
            "A", "有效等价类是有意义的输入集合。",
        )
        q2 = _question(
            db, teacher, course,
            "边界值分析需要覆盖边界及其两侧相邻值。",
            "judge", None, "正确", "边界值取 min-1、min、min+1 等。",
        )
        q3 = _question(
            db, teacher, course,
            "下列属于黑盒测试方法的有?",
            "multiple", _options(("A", "等价类划分"), ("B", "边界值分析"), ("C", "语句覆盖")),
            "A,B", "语句覆盖属于白盒测试。",
        )
        q4 = _question(
            db, teacher, course,
            "缺陷报告中最关键的字段是什么?",
            "single", _options(("A", "可复现步骤"), ("B", "提交人")),
            "A", "没有复现步骤无法定位缺陷。",
        )

        _ensure_assignment(
            db, teacher, course, f"{MARK}客观题练习（已批改）",
            "完成 3 道客观题,系统会自动判分并给出建议分。",
            [(q1, 5), (q2, 5), (q3, 10)], due_days=-1,
            student=student,
            answers={q1.id: "A", q2.id: "正确", q3.id: "A"},
            graded=True,
        )
        _ensure_assignment(
            db, teacher, course, f"{MARK}待批改作业",
            "2 道客观题,提交后等待教师确认成绩。",
            [(q1, 5), (q4, 5)], due_days=5,
            student=student,
            answers={q1.id: "A", q4.id: "B"},
            graded=False,
        )
        _ensure_assignment(
            db, teacher, course, f"{MARK}文本作业（未提交）",
            "用 200 字说明你如何为一个登录功能设计测试用例。",
            [], due_days=7,
        )

        exam = _ensure_exam(db, teacher, course, [(q1, 10), (q2, 10), (q3, 10)])
        _ensure_exam_record(
            db, exam, student, [(q1, 10), (q2, 10), (q3, 10)],
            {q1.id: "A", q2.id: "正确", q3.id: "A"},
        )

        # 已提交作业的错题回填到错题本(幂等)
        from app.api.assignments import _reflow_assignment_wrong_questions

        for sub in db.query(Submission).filter(
            Submission.student_id == student.id,
        ).all():
            _reflow_assignment_wrong_questions(db, sub.assignment_id, sub)

        db.commit()
        print(
            f"ok: student={student.email} course={course.id}({course.name}) "
            f"kps={len(kps)} wrong={len(wrong_rows)} 作业=3 考试=1 面试=2"
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
