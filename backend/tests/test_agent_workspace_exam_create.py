"""AI 助手建卷:workspace_action exam.create

覆盖:
- 工具 schema 暴露 exam.create
- 内联题目与题库题目可混合组卷,支持草稿/发布
- 发布时给班级学生写入通知
- exam_id 缺失或不存在的错误提示
"""
import importlib
import json

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.agent.nodes import tool_executor as tool_executor_module
from app.db.session import Base
from app.models.classroom import ClassMember, Classroom
from app.models.course import Course
from app.models.exam import Exam, ExamQuestion
from app.models.notification import Notification
from app.models.question import Question
from app.models.user import User


@pytest.fixture()
def workspace(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    module = importlib.import_module("app.agent.tools.workspace")
    monkeypatch.setattr(module, "SessionLocal", Session)

    db = Session()
    try:
        db.add_all([
            User(id=1, role="teacher", name="张老师", email="t1@example.com",
                 password_hash="x", status="active"),
            User(id=2, role="teacher", name="李老师", email="t2@example.com",
                 password_hash="x", status="active"),
            User(id=3, role="student", name="小明", email="s1@example.com",
                 password_hash="x", status="active"),
            Course(id=10, teacher_id=1, name="软件测试", code="ST101",
                   audit_status="approved"),
            Classroom(id=20, teacher_id=1, course_id=10, name="测试 1 班",
                      invite_code="ABCD1234"),
            Question(
                id=201, teacher_id=1, course_id=10, type="single",
                stem="题库中的题",
                options=json.dumps([{"key": "A", "text": "甲"},
                                    {"key": "B", "text": "乙"}], ensure_ascii=False),
                answer="A", difficulty=3, source="manual", status="active",
            ),
        ])
        db.add(ClassMember(class_id=20, student_id=3, status="active"))
        db.commit()
    finally:
        db.close()
    yield module, Session
    engine.dispose()


def _inline_question():
    return {
        "type": "judge", "stem": "AI 生成的判断题", "answer": "正确",
        "difficulty": 2,
    }


def test_schema_exposes_exam_create():
    schema = next(
        item for item in tool_executor_module.TOOL_SCHEMAS
        if item["name"] == "workspace_action"
    )
    assert "exam.create" in schema["parameters"]["properties"]["action"]["enum"]


def test_exam_create_with_inline_question(workspace):
    module, Session = workspace
    result = module.workspace_action(
        "exam.create",
        {"course_id": 10, "title": "AI 组卷", "questions": [_inline_question()]},
        user_id=1, user_role="teacher",
    )
    assert result["question_count"] == 1
    assert result["total_score"] == 5

    db = Session()
    try:
        exam = db.get(Exam, result["id"])
        assert exam.status == "draft"
        assert exam.teacher_id == 1
        assert db.query(ExamQuestion).filter_by(exam_id=exam.id).count() == 1
        assert db.query(Question).filter_by(source="agent").count() == 1
    finally:
        db.close()


def test_exam_create_with_question_ids_and_publish(workspace):
    module, Session = workspace
    result = module.workspace_action(
        "exam.create",
        {
            "course_id": 10, "title": "题库组卷", "class_id": 20,
            "question_ids": [201], "per_score": 20, "publish": True,
        },
        user_id=1, user_role="teacher",
    )
    assert result["total_score"] == 20

    db = Session()
    try:
        exam = db.get(Exam, result["id"])
        assert exam.status == "published"
        assert exam.class_id == 20
        notes = db.query(Notification).filter_by(
            user_id=3, source_type="exam", source_id=str(exam.id),
        ).all()
        assert len(notes) == 1
    finally:
        db.close()


def test_exam_create_rejects_other_teacher_question(workspace):
    module, Session = workspace
    db = Session()
    try:
        db.add(Question(
            id=202, teacher_id=2, course_id=10, type="single",
            stem="别人的题",
            options=json.dumps([{"key": "A", "text": "甲"},
                                {"key": "B", "text": "乙"}], ensure_ascii=False),
            answer="A", difficulty=3, source="manual", status="active",
        ))
        db.commit()
    finally:
        db.close()

    with pytest.raises(ValueError, match="不是你创建的"):
        module.workspace_action(
            "exam.create",
            {"course_id": 10, "title": "越权组卷", "question_ids": [202]},
            user_id=1, user_role="teacher",
        )


def test_exam_create_requires_questions(workspace):
    module, _ = workspace
    with pytest.raises(ValueError, match="至少提供一道题目"):
        module.workspace_action(
            "exam.create",
            {"course_id": 10, "title": "空试卷"},
            user_id=1, user_role="teacher",
        )


def test_publish_reports_invalid_exam_id(workspace):
    module, _ = workspace
    with pytest.raises(ValueError, match="有效的 exam_id"):
        module.workspace_action(
            "exam.publish", {}, user_id=1, user_role="teacher",
        )
    with pytest.raises(ValueError, match="未找到 ID=999"):
        module.workspace_action(
            "exam.publish", {"exam_id": 999}, user_id=1, user_role="teacher",
        )


def test_publish_requires_questions(workspace):
    module, Session = workspace
    db = Session()
    try:
        exam = Exam(teacher_id=1, course_id=10, title="空试卷", status="draft")
        db.add(exam)
        db.commit()
        exam_id = exam.id
    finally:
        db.close()

    with pytest.raises(ValueError, match="没有题目"):
        module.workspace_action(
            "exam.publish", {"exam_id": exam_id}, user_id=1, user_role="teacher",
        )
