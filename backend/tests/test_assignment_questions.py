"""作业题库组题与客观题自动判分

覆盖:
- 教师从题库选题发布作业,越权/跨课程/重复/归档题目被拒
- 学生逐题作答后生成 AI 建议分,单选/多选/判断规则正确
- 教师确认时可直接沿用建议分
- 旧版纯文本作业仍然可用
"""
import json

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.api.assignments as assignments_api
from app.api.assignments import (
    confirm_grade, create_assignment, get_assignment, get_my_assignment,
    list_assignments, list_my_assignments, submit_assignment,
)
from app.db.session import Base
from app.models.assignment import (
    Assignment, AssignmentAnswer, AssignmentQuestion, Submission,
)
from app.models.classroom import ClassMember, Classroom, CourseEnrollment
from app.models.course import Course
from app.models.question import Question
from app.models.user import User
from app.schemas.assignment import (
    AssignmentCreate, AssignmentQuestionItem, GradeConfirmRequest,
    SubmissionCreate,
)


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    seed(session)
    yield session
    session.close()
    engine.dispose()


def seed(db):
    db.add_all([
        User(id=1, role="teacher", name="张老师", email="t1@example.com",
             password_hash="x", status="active"),
        User(id=2, role="teacher", name="李老师", email="t2@example.com",
             password_hash="x", status="active"),
        User(id=3, role="student", name="小明", email="s1@example.com",
             password_hash="x", status="active"),
        User(id=4, role="student", name="小红", email="s2@example.com",
             password_hash="x", status="active"),
        Course(id=10, teacher_id=1, name="软件测试", code="ST101",
               audit_status="approved"),
        Course(id=11, teacher_id=1, name="另一门课", code="ST102",
               audit_status="approved"),
        Classroom(id=20, teacher_id=1, course_id=10, name="测试 1 班",
                  invite_code="ABCD1234"),
        _question(101, 1, 10, "single", "以下哪个是等价类?", ["A", "B"], "A"),
        _question(102, 1, 10, "multiple", "下列属于测试类型的是",
                  ["A", "B", "C"], "A,C"),
        _question(103, 1, 10, "judge", "边界值分析属于黑盒测试", [], "true"),
        _question(104, 1, 10, "short", "简述等价类划分", [], "按输入域划分"),
        _question(105, 2, 10, "single", "别人的题", ["A", "B"], "A"),
        _question(106, 1, 11, "single", "别的课程的题", ["A", "B"], "A"),
        _question(107, 1, 10, "single", "已归档的题", ["A", "B"], "A",
                  status="archived"),
    ])
    db.add(ClassMember(class_id=20, student_id=3, status="active"))
    db.add(CourseEnrollment(course_id=10, student_id=3, source="class", class_id=20))
    db.commit()


def _question(qid, teacher_id, course_id, qtype, stem, keys, answer, status="active"):
    return Question(
        id=qid, teacher_id=teacher_id, course_id=course_id, type=qtype,
        stem=stem,
        options=json.dumps([{"key": k, "text": f"选项 {k}"} for k in keys],
                           ensure_ascii=False) if keys else None,
        answer=answer, difficulty=3, source="manual", status=status,
    )


def _create(db, questions, **kwargs):
    req = AssignmentCreate(
        title=kwargs.pop("title", "题库作业"),
        course_id=10,
        publish=True,
        questions=[AssignmentQuestionItem(question_id=qid, score=score)
                   for qid, score in questions],
        **kwargs,
    )
    return create_assignment(req, db.get(User, 1), db)


def test_create_assignment_with_question_bank(db):
    data = _create(db, [(101, 5), (102, 10), (103, 5)])
    assert data["question_count"] == 3

    assignment = db.get(Assignment, data["id"])
    links = db.query(AssignmentQuestion).filter_by(assignment_id=assignment.id) \
        .order_by(AssignmentQuestion.sort).all()
    assert [link.question_id for link in links] == [101, 102, 103]
    assert [link.sort for link in links] == [0, 1, 2]

    teacher_row = list_assignments(db.get(User, 1), db)[0]
    assert teacher_row["question_count"] == 3

    student_row = list_my_assignments(db.get(User, 3), db)[0]
    assert student_row["question_count"] == 3


def test_question_bank_permission_and_scope(db):
    with pytest.raises(HTTPException) as exc:
        _create(db, [(105, 5)])
    assert exc.value.status_code == 403

    with pytest.raises(HTTPException) as exc:
        _create(db, [(106, 5)])
    assert exc.value.status_code == 400
    assert "课程" in exc.value.detail

    with pytest.raises(HTTPException) as exc:
        _create(db, [(107, 5)])
    assert exc.value.status_code == 400
    assert "归档" in exc.value.detail

    with pytest.raises(HTTPException) as exc:
        _create(db, [(101, 5), (101, 5)])
    assert exc.value.status_code == 400
    assert "重复" in exc.value.detail


def test_objective_answers_generate_suggestion(db):
    data = _create(db, [(101, 5), (102, 10), (103, 5)])
    student = db.get(User, 3)

    submit_assignment(
        data["id"],
        SubmissionCreate(answers={"101": "A", "102": "A", "103": "TRUE"}),
        student, db,
    )
    sub = db.query(Submission).filter_by(assignment_id=data["id"]).one()
    assert sub.score is None
    # 单选 5 + 多选部分得分 5 + 判断 5 = 15 / 20 → 75
    assert sub.ai_score == 75
    assert "客观题" in sub.ai_feedback

    unit = assignments_api._auto_grade_answers(db, data["id"], sub)
    assert unit[0] == 75
    answers = db.query(AssignmentAnswer).filter_by(submission_id=sub.id).all()
    by_question = {row.question_id: row for row in answers}
    assert by_question[101].is_correct is True
    assert by_question[101].awarded_score == 5
    assert by_question[102].is_correct is False
    assert by_question[102].awarded_score == 5
    assert by_question[103].is_correct is True


def test_multiple_choice_partial_and_full_score(db):
    data = _create(db, [(102, 10)])
    student = db.get(User, 3)

    submit_assignment(data["id"], SubmissionCreate(answers={"102": "A,C"}), student, db)
    sub = db.query(Submission).filter_by(assignment_id=data["id"]).one()
    assert sub.ai_score == 100
    answer = db.query(AssignmentAnswer).filter_by(submission_id=sub.id).one()
    assert answer.is_correct is True
    assert answer.awarded_score == 10

    # 包含错误选项时应为 0 分
    submit_assignment(data["id"], SubmissionCreate(answers={"102": "A,D"}), student, db)
    db.refresh(sub)
    assert sub.ai_score == 0


def test_confirm_uses_suggestion_without_explicit_score(db):
    data = _create(db, [(101, 5), (103, 5)])
    student = db.get(User, 3)
    teacher = db.get(User, 1)
    submit_assignment(
        data["id"], SubmissionCreate(answers={"101": "A", "103": "true"}), student, db,
    )
    sub = db.query(Submission).filter_by(assignment_id=data["id"]).one()
    assert sub.ai_score == 100

    result = confirm_grade(sub.id, GradeConfirmRequest(), teacher, db)
    assert result["score"] == 100

    detail = get_my_assignment(data["id"], student, db)
    assert detail["state"] == "graded"
    assert detail["my_submission"]["score"] == 100
    assert detail["my_submission"]["answers"]["101"]["is_correct"] is True


def test_confirm_without_suggestion_requires_score(db):
    data = _create(db, [(104, 10)])
    student = db.get(User, 3)
    teacher = db.get(User, 1)
    submit_assignment(data["id"], SubmissionCreate(answers={"104": "按输入域"}), student, db)
    sub = db.query(Submission).filter_by(assignment_id=data["id"]).one()
    assert sub.ai_score is None

    with pytest.raises(HTTPException) as exc:
        confirm_grade(sub.id, GradeConfirmRequest(), teacher, db)
    assert exc.value.status_code == 400


def test_answer_must_belong_to_assignment(db):
    data = _create(db, [(101, 5)])
    with pytest.raises(HTTPException) as exc:
        submit_assignment(
            data["id"],
            SubmissionCreate(answers={"999": "A"}),
            db.get(User, 3), db,
        )
    assert exc.value.status_code == 400
    assert "不属于" in exc.value.detail


def test_text_only_assignment_still_works(db):
    data = _create(db, [])
    student = db.get(User, 3)
    result = submit_assignment(
        data["id"], SubmissionCreate(content="传统文本作答"), student, db,
    )
    assert result["state"] == "pending_review"
    sub = db.query(Submission).filter_by(assignment_id=data["id"]).one()
    assert sub.ai_score is None
    assert db.query(AssignmentQuestion).filter_by(assignment_id=data["id"]).count() == 0

    detail = get_my_assignment(data["id"], student, db)
    assert detail["questions"] == []


def test_submission_requires_content_or_answers(db):
    with pytest.raises(ValidationError):
        SubmissionCreate(content="   ", answers={"101": " "})
    with pytest.raises(ValidationError):
        SubmissionCreate()


def test_teacher_detail_includes_answers_and_questions(db):
    data = _create(db, [(101, 5), (103, 5)])
    submit_assignment(
        data["id"], SubmissionCreate(answers={"101": "A", "103": "false"}),
        db.get(User, 3), db,
    )
    detail = get_assignment(data["id"], db.get(User, 1), db)
    assert [q["id"] for q in detail["questions"]] == [101, 103]
    assert detail["questions"][0]["answer"] == "A"
    submission = detail["submissions"][0]
    assert submission["answers"]["101"]["answer"] == "A"
    assert submission["answers"]["101"]["is_correct"] is True
    assert submission["answers"]["103"]["is_correct"] is False


def test_wrong_answers_auto_added_to_wrong_book(db):
    from app.models.profile import ReviewPlan, StudentProfile, WrongQuestion

    data = _create(db, [(101, 5), (102, 10), (103, 5)])
    student = db.get(User, 3)
    submit_assignment(
        data["id"],
        SubmissionCreate(answers={"101": "B", "102": "A", "103": "true"}),
        student, db,
    )

    profile = db.query(StudentProfile).filter_by(
        user_id=student.id, course_id=10,
    ).one()
    wrong_rows = db.query(WrongQuestion).filter_by(
        profile_id=profile.id, source_type="assignment",
    ).all()
    assert len(wrong_rows) == 2
    assert all("作业错题" in row.question_content for row in wrong_rows)
    # 未确认前不下发答案
    assert all(row.correct_answer is None for row in wrong_rows)
    assert db.query(ReviewPlan).filter(
        ReviewPlan.wrong_question_id.in_([row.id for row in wrong_rows]),
    ).count() == 2

    sub = db.query(Submission).filter_by(assignment_id=data["id"]).one()
    confirm_grade(sub.id, GradeConfirmRequest(), db.get(User, 1), db)
    for row in wrong_rows:
        db.refresh(row)
        assert row.correct_answer
    # 幂等:重复确认不会重复建错题
    confirm_grade(sub.id, GradeConfirmRequest(), db.get(User, 1), db)
    assert db.query(WrongQuestion).filter_by(
        profile_id=profile.id, source_type="assignment",
    ).count() == 2


def test_correct_answers_not_added_to_wrong_book(db):
    from app.models.profile import WrongQuestion

    data = _create(db, [(101, 5), (103, 5)])
    submit_assignment(
        data["id"], SubmissionCreate(answers={"101": "A", "103": "true"}),
        db.get(User, 3), db,
    )
    assert db.query(WrongQuestion).count() == 0
