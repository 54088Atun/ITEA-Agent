"""班级多课程与学生端学习聚合的回归测试"""
import json
from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.api.classroom as classroom_api
import app.api.student as student_api
import app.db.session as db_session
from app.db.session import Base
from app.models.assignment import Assignment, Submission
from app.models.classroom import (
    ClassAnnouncement, ClassMember, Classroom, CourseEnrollment,
)
from app.models.course import Course, KnowledgePoint
from app.models.exam import Exam, ExamQuestion, ExamRecord
from app.models.interview import InterviewRecord
from app.models.profile import (
    MasteryRecord, ReviewPlan, StudentProfile, WrongQuestion,
)
from app.models.question import Question
from app.models.user import User
from app.schemas.classroom import ClassCreate, ClassUpdate, JoinClassRequest


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    session.add_all([
        User(id=1, role="teacher", name="张老师", email="t1@example.com",
             password_hash="x", status="active"),
        User(id=2, role="teacher", name="李老师", email="t2@example.com",
             password_hash="x", status="active"),
        User(id=3, role="admin", name="管理员", email="admin@example.com",
             password_hash="x", status="active"),
        User(id=10, role="student", name="学生甲", email="s1@example.com",
             password_hash="x", status="active"),
        User(id=11, role="student", name="学生乙", email="s2@example.com",
             password_hash="x", status="active"),
        Course(id=100, teacher_id=1, name="软件测试", code="ST101",
               semester="2026春", audit_status="approved"),
        Course(id=101, teacher_id=1, name="数据库", code="DB101",
               semester="2026春", audit_status="approved"),
        Course(id=102, teacher_id=2, name="操作系统", code="OS101",
               semester="2026秋", audit_status="approved"),
    ])
    session.commit()
    yield session
    session.close()
    engine.dispose()


def _create_multi_class(db, name="测试班"):
    return classroom_api.create_class(
        ClassCreate(name=name, course_id=100, course_ids=[100, 101]),
        db.get(User, 1), db,
    )


def _join(db, class_id, student_id=10):
    classroom = db.get(Classroom, class_id)
    return classroom_api.join_class(
        JoinClassRequest(invite_code=classroom.invite_code),
        db.get(User, student_id), db,
    )


def test_multi_course_class_create_update_and_join_are_idempotent(db):
    classroom = _create_multi_class(db)
    assert classroom.course_id == 100
    assert classroom.course_ids == [100, 101]

    _join(db, classroom.id)
    _join(db, classroom.id)
    rows = db.query(CourseEnrollment).filter_by(student_id=10).all()
    assert {(row.course_id, row.class_id, row.source) for row in rows} == {
        (100, classroom.id, "class"), (101, classroom.id, "class"),
    }

    updated = classroom_api.update_class(
        classroom.id, ClassUpdate(course_ids=[100]), db.get(User, 1), db,
    )
    assert updated.course_ids == [100]
    # 更新绑定关系不回收既有学情与选课记录。
    assert db.query(CourseEnrollment).filter_by(student_id=10).count() == 2

    with pytest.raises(HTTPException) as exc:
        classroom_api.update_class(
            classroom.id, ClassUpdate(course_ids=[102]), db.get(User, 1), db,
        )
    assert exc.value.status_code == 403


def test_leave_only_revokes_current_class_enrollments(db):
    first = _create_multi_class(db, "一班")
    second = classroom_api.create_class(
        ClassCreate(name="二班", course_id=100), db.get(User, 1), db,
    )
    _join(db, first.id)
    _join(db, second.id)
    # 非班级来源必须保留。
    enrollment = db.query(CourseEnrollment).filter_by(
        course_id=101, student_id=10,
    ).first()
    enrollment.source = "self"
    enrollment.class_id = None
    db.commit()

    classroom_api.leave_class(first.id, db.get(User, 10), db)
    remaining = db.query(CourseEnrollment).filter_by(course_id=100, student_id=10).one()
    assert remaining.class_id == second.id
    assert db.query(CourseEnrollment).filter_by(course_id=101, student_id=10).one()

    classroom_api.leave_class(second.id, db.get(User, 10), db)
    assert db.query(CourseEnrollment).filter_by(course_id=100, student_id=10).first() is None
    assert db.query(CourseEnrollment).filter_by(course_id=101, student_id=10).one()


def test_student_class_detail_is_member_only_and_archived_read_only(db):
    classroom = _create_multi_class(db)
    _join(db, classroom.id)
    db.add(ClassAnnouncement(
        class_id=classroom.id, author_id=1, content="本周实验课调教室",
    ))
    classroom_api.update_class(
        classroom.id, ClassUpdate(status="archived"), db.get(User, 1), db,
    )

    detail = classroom_api.student_class_detail(classroom.id, db.get(User, 10), db)
    data = detail.model_dump()
    assert data["id"] == classroom.id
    assert data["my_role"] == "student"
    assert data["member_count"] == 1
    assert data["teacher_name"] == "张老师"
    assert {item["id"] for item in data["courses"]} == {100, 101}
    assert data["courses"][0]["teacher_name"] == "张老师"
    assert data["announcements"][0]["content"] == "本周实验课调教室"
    assert "invite_code" not in data

    admin_detail = classroom_api.student_class_detail(
        classroom.id, db.get(User, 3), db,
    )
    assert admin_detail.my_role == "admin"
    with pytest.raises(HTTPException) as exc:
        classroom_api.student_class_detail(classroom.id, db.get(User, 11), db)
    assert exc.value.status_code == 403


def test_student_detail_hides_unapproved_courses(db):
    classroom = _create_multi_class(db)
    _join(db, classroom.id)
    db.get(Course, 101).audit_status = "pending"
    db.commit()

    detail = classroom_api.student_class_detail(classroom.id, db.get(User, 10), db)
    assert {course.id for course in detail.courses} == {100}


def test_student_courses_use_enrollments_and_allow_missing_profiles(db):
    classroom = _create_multi_class(db)
    _join(db, classroom.id)
    db.add(StudentProfile(user_id=10, course_id=100, overall_progress=40))
    db.commit()

    rows = student_api.my_courses(student=db.get(User, 10), db=db)
    assert {row["id"] for row in rows} == {100, 101}
    by_id = {row["id"]: row for row in rows}
    assert by_id[100]["overall_progress"] == 40.0
    assert by_id[101]["overall_progress"] == 0.0
    assert by_id[100]["teacher_name"] == "张老师"
    assert by_id[100]["classes"] == [{"id": classroom.id, "name": "测试班"}]
    assert {row["id"] for row in student_api.my_courses(
        student=db.get(User, 10), db=db, keyword="数据", semester="2026春",
        class_id=classroom.id,
    )} == {101}


def test_learning_overview_includes_enrollments_without_creating_profiles(db):
    classroom = _create_multi_class(db)
    _join(db, classroom.id)
    db.add_all([
        Assignment(teacher_id=1, course_id=100, title="课程作业", status="published"),
        Exam(teacher_id=1, course_id=101, title="课程考试", status="published",
             duration_minutes=60),
    ])
    db.commit()

    result = student_api.learning_overview(
        course_id=None, student=db.get(User, 10), db=db,
    )
    assert result["summary"]["course_count"] == 2
    assert result["summary"]["pending_assignments"] == 1
    assert result["summary"]["pending_exams"] == 1
    assert all(item["course"]["overall_progress"] == 0 for item in result["courses"])
    assert db.query(StudentProfile).filter_by(user_id=10).count() == 0


def _seed_learning_stats(db, classroom):
    now = datetime.utcnow()
    profile = StudentProfile(user_id=10, course_id=100, overall_progress=50)
    db.add(profile)
    db.flush()
    db.add_all([
        KnowledgePoint(id=200, course_id=100, name="等价类"),
        KnowledgePoint(id=201, course_id=100, name="边界值"),
        MasteryRecord(profile_id=profile.id, kp_id=200, mastery_level=30),
        MasteryRecord(profile_id=profile.id, kp_id=201, mastery_level=90),
        Assignment(id=300, teacher_id=1, course_id=100, title="课程作业",
                   status="published"),
        Assignment(id=301, teacher_id=1, course_id=100, class_id=classroom.id,
                   title="班级作业", status="published"),
        Assignment(id=302, teacher_id=1, course_id=100, title="草稿作业", status="draft"),
        Submission(assignment_id=300, student_id=10, content="答案", status="submitted",
                   submitted_at=now, confirmed_at=now, score=90),
        Submission(assignment_id=301, student_id=10, content="草稿", status="draft"),
        Exam(id=400, teacher_id=1, course_id=100, title="课程考试",
             status="published", duration_minutes=60, due_at=now + timedelta(days=1)),
        Exam(id=401, teacher_id=1, course_id=101, class_id=classroom.id, title="班级考试",
             status="closed", duration_minutes=60),
        ExamRecord(exam_id=400, student_id=10, answers="{}", total_score=80),
        InterviewRecord(profile_id=profile.id, round=1, question="一", score=80,
                        created_at=now - timedelta(hours=1)),
        InterviewRecord(profile_id=profile.id, round=2, question="二", score=100,
                        created_at=now),
    ])
    db.add_all([
        WrongQuestion(id=500, profile_id=profile.id, question_content="错题一"),
        WrongQuestion(id=501, profile_id=profile.id, question_content="错题二"),
    ])
    db.add_all([
        ReviewPlan(wrong_question_id=500, next_review_at=now - timedelta(days=1),
                   status="pending"),
        ReviewPlan(wrong_question_id=500, next_review_at=now + timedelta(days=1),
                   status="pending"),
        ReviewPlan(wrong_question_id=501, next_review_at=now - timedelta(days=2),
                   status="done"),
    ])
    db.commit()


def test_learning_stats_return_real_aggregates_and_validate_scope(db):
    classroom = _create_multi_class(db)
    _join(db, classroom.id)
    _seed_learning_stats(db, classroom)

    stats = student_api.learning_stats(
        course_id=None, class_id=None, student=db.get(User, 10), db=db,
    )
    assert stats == {
        "course_count": 2,
        "assignment_total": 2,
        "assignment_submitted": 1,
        "assignment_graded": 1,
        "assignment_completion_rate": 50.0,
        "exam_total": 2,
        "exam_submitted": 1,
        "exam_completion_rate": 50.0,
        "exam_average_score": 80.0,
        "wrong_question_count": 2,
        "due_review_count": 1,
        "completed_review_count": 1,
        "interview_count": 2,
        "interview_average_score": 90.0,
        "last_interview_score": 100,
        "average_mastery": 60.0,
    }

    course_stats = student_api.learning_stats(
        course_id=101, class_id=None, student=db.get(User, 10), db=db,
    )
    assert course_stats["course_count"] == 1
    assert course_stats["assignment_total"] == 0
    assert course_stats["exam_total"] == 1
    assert course_stats["average_mastery"] == 0.0

    class_stats = student_api.learning_stats(
        course_id=None, class_id=classroom.id, student=db.get(User, 10), db=db,
    )
    assert class_stats["course_count"] == 2
    assert class_stats["assignment_total"] == 1
    assert class_stats["exam_total"] == 1

    with pytest.raises(HTTPException) as exc:
        student_api.learning_stats(
            course_id=None, class_id=classroom.id, student=db.get(User, 11), db=db,
        )
    assert exc.value.status_code == 403
    with pytest.raises(HTTPException) as exc:
        student_api.learning_stats(
            course_id=102, class_id=None, student=db.get(User, 10), db=db,
        )
    assert exc.value.status_code == 403


def test_learning_stats_empty_values_are_zero(db):
    classroom = _create_multi_class(db)
    _join(db, classroom.id)
    stats = student_api.learning_stats(
        course_id=101, class_id=None, student=db.get(User, 10), db=db,
    )
    assert stats["course_count"] == 1
    assert all(value == 0 for key, value in stats.items() if key != "course_count")


def test_exam_wrong_answers_follow_reveal_permission_in_wrong_and_reviews(db):
    classroom = _create_multi_class(db)
    _join(db, classroom.id)
    profile = StudentProfile(user_id=10, course_id=100)
    db.add(profile)
    db.flush()
    now = datetime.utcnow()
    question = Question(
        id=600, teacher_id=1, course_id=100, type="single", stem="题干",
        options=json.dumps([{"key": "A", "text": "甲"}, {"key": "B", "text": "乙"}]),
        answer="A", analysis="答案解析",
    )
    exam = Exam(
        id=601, teacher_id=1, course_id=100, title="未揭晓考试", status="published",
        duration_minutes=60, due_at=now + timedelta(days=1),
    )
    db.add_all([question, exam])
    db.add(ExamQuestion(exam_id=601, question_id=600, score=5))
    record = ExamRecord(
        id=602, exam_id=601, student_id=10, answers=json.dumps({"600": "B"}),
        total_score=0,
    )
    db.add(record)
    wrong = WrongQuestion(
        id=603, profile_id=profile.id, question_content="【考试失分】题干",
        source_type="exam_record", source_id="602:600",
    )
    db.add(wrong)
    db.add(ReviewPlan(
        wrong_question_id=603, next_review_at=now + timedelta(days=1), status="pending",
    ))
    db.commit()

    hidden = student_api.list_wrong_questions(
        course_id=100, limit=50, student=db.get(User, 10), db=db,
    )[0]
    assert hidden.my_answer == "B"
    assert hidden.correct_answer is None
    assert hidden.analysis is None

    exam.status = "closed"
    db.commit()
    revealed = student_api.list_wrong_questions(
        course_id=100, limit=50, student=db.get(User, 10), db=db,
    )[0]
    assert revealed.my_answer == "B"
    assert revealed.correct_answer == "A"
    assert revealed.analysis == "答案解析"

    reviews = student_api.list_review_plans(
        course_id=100, status="all", student=db.get(User, 10), db=db,
    )
    assert reviews[0].my_answer == "B"
    assert reviews[0].correct_answer == "A"
    assert reviews[0].analysis == "答案解析"


def test_init_backfills_primary_and_demo_class_enrollment_courses(db, monkeypatch):
    db.add_all([
        Classroom(id=700, teacher_id=1, course_id=100, name="普通班",
                  invite_code="PRIMARY1"),
        Classroom(id=701, teacher_id=1, course_id=None, name="演示班",
                  invite_code="DEMO0001"),
        CourseEnrollment(course_id=101, student_id=11, source="class", class_id=701),
    ])
    db.commit()
    monkeypatch.setattr(db_session, "SessionLocal", sessionmaker(bind=db.bind))

    db_session._seed_class_courses()
    db_session._seed_class_courses()

    from app.models.classroom import ClassCourse
    pairs = {(row.class_id, row.course_id) for row in db.query(ClassCourse).all()}
    assert pairs == {(700, 100), (701, 101)}

    # 教师解绑后再次启动，不得从历史选课恢复已删除关联。
    db.query(ClassCourse).filter_by(class_id=701, course_id=101).delete()
    db.commit()
    db_session._seed_class_courses()
    pairs = {(row.class_id, row.course_id) for row in db.query(ClassCourse).all()}
    assert pairs == {(700, 100)}
