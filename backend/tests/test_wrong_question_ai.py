"""错题 AI 复盘写回:记忆节点、错题输出与 AI 分析接口"""
import asyncio
import json

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.agent.nodes.memory as memory_node
import app.api.student as student_api
from app.db.session import Base
from app.models.course import Course, KnowledgePoint
from app.models.profile import (
    MasteryRecord, ReviewPlan, StudentProfile, WrongQuestion,
)
from app.models.user import User


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = Session()
    session.add_all([
        User(id=3, role="student", name="小明", email="s@example.com",
             password_hash="x", status="active"),
        User(id=4, role="student", name="小红", email="s2@example.com",
             password_hash="x", status="active"),
        Course(id=10, teacher_id=1, name="软件测试", code="ST101",
               audit_status="approved"),
        KnowledgePoint(id=30, course_id=10, name="等价类划分", description=""),
        KnowledgePoint(id=31, course_id=10, name="边界值分析", description=""),
    ])
    session.commit()
    yield session, Session, engine
    session.close()
    engine.dispose()


def test_memory_write_persists_ai_analysis(db, monkeypatch):
    session, Session, _ = db
    monkeypatch.setattr(memory_node, "SessionLocal", Session)
    state = {
        "user_id": 3,
        "course_id": 10,
        "session_id": "",
        "messages": [{"role": "user", "content": "这道题我做错了"}],
        "profile_updates": {
            "wrong_questions": [{
                "knowledge_point": "等价类划分",
                "question_summary": "等价类划分属于哪种方法?",
                "error_type": "概念不清",
                "my_answer": "A",
                "correct_answer": "B",
                "analysis": "标准解析",
                "ai_analysis": "你把边界值和等价类混淆了。",
            }],
        },
    }
    result = memory_node.memory_write_node(state)
    assert "wrong_question" in result["profile_write_result"]["written"]

    check = Session()
    try:
        wrong = check.query(WrongQuestion).one()
        assert wrong.kp_id == 30
        assert wrong.my_answer == "A"
        assert wrong.correct_answer == "B"
        assert wrong.analysis == "标准解析"
        assert wrong.ai_analysis == "你把边界值和等价类混淆了。"
        assert check.query(ReviewPlan).filter_by(
            wrong_question_id=wrong.id,
        ).count() == 1
    finally:
        check.close()


def _seed_wrong(db_session, profile, student_id=3):
    wrong = WrongQuestion(
        profile_id=profile.id, kp_id=30,
        question_content="等价类划分属于哪种测试方法?",
        error_type="概念不清", my_answer="A", correct_answer="B",
        analysis="标准解析", ai_analysis="旧的 AI 分析",
        source_type="manual", source_id="m1",
    )
    db_session.add(wrong)
    db_session.commit()
    db_session.refresh(wrong)
    return wrong


def test_wrong_question_out_includes_ai_analysis(db):
    session, _, _ = db
    profile = StudentProfile(user_id=3, course_id=10)
    session.add(profile)
    session.commit()
    wrong = _seed_wrong(session, profile)

    data = student_api._wrong_question_out(session, 3, wrong)
    assert data.ai_analysis == "旧的 AI 分析"
    assert data.my_answer == "A"
    assert data.correct_answer == "B"
    assert data.analysis == "标准解析"


def test_ai_analyze_writes_back(db, monkeypatch):
    session, _, _ = db
    profile = StudentProfile(user_id=3, course_id=10)
    session.add(profile)
    session.commit()
    wrong = _seed_wrong(session, profile)

    async def fake_llm(messages, temperature=0.2):
        assert "等价类" in messages[-1]["content"]
        return json.dumps({
            "error_type": "逻辑错误",
            "kp_name": "边界值分析",
            "explanation": "先区分等价类与边界值,再各取代表值。",
        }, ensure_ascii=False)

    monkeypatch.setattr("app.agent.llm.llm_invoke", fake_llm)
    out = asyncio.run(student_api.analyze_wrong_question(
        wrong.id, session.get(User, 3), session,
    ))
    assert out.ai_analysis == "先区分等价类与边界值,再各取代表值。"
    assert out.error_type == "逻辑错误"

    session.refresh(wrong)
    assert wrong.ai_analysis.startswith("先区分")
    assert wrong.error_type == "逻辑错误"


def test_ai_analyze_rejects_foreign_wrong_question(db, monkeypatch):
    session, _, _ = db
    profile = StudentProfile(user_id=3, course_id=10)
    session.add(profile)
    session.commit()
    wrong = _seed_wrong(session, profile)

    async def fake_llm(messages, temperature=0.2):  # pragma: no cover
        return "{}"

    monkeypatch.setattr("app.agent.llm.llm_invoke", fake_llm)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(student_api.analyze_wrong_question(
            wrong.id, session.get(User, 4), session,
        ))
    assert exc.value.status_code == 404


def test_manual_create_stores_fields_and_plan(db):
    from app.models.classroom import CourseEnrollment

    session, _, _ = db
    session.add(CourseEnrollment(course_id=10, student_id=3))
    session.commit()
    req = student_api.WrongQuestionCreate(
        course_id=10,
        question_content="手动录入:年龄 18-60 的边界值有哪些?",
        kp_name="边界值分析",
        error_type="粗心大意",
        my_answer="18、60",
        correct_answer="17、18、19、59、60、61",
        analysis="边界值取边界及其两侧相邻值。",
    )
    out = student_api.create_wrong_question(req, session.get(User, 3), session)
    assert out.my_answer == "18、60"
    assert out.correct_answer == "17、18、19、59、60、61"
    assert out.analysis.startswith("边界值取边界")
    row = session.get(WrongQuestion, out.id)
    assert row.kp_id == 31
    assert session.query(ReviewPlan).filter_by(wrong_question_id=row.id).count() == 1


def test_mastery_updated_by_review_write(db, monkeypatch):
    session, Session, _ = db
    monkeypatch.setattr(memory_node, "SessionLocal", Session)
    state = {
        "user_id": 3,
        "course_id": 10,
        "session_id": "",
        "messages": [{"role": "user", "content": "错题"}],
        "profile_updates": {
            "wrong_questions": [{
                "knowledge_point": "边界值分析",
                "question_summary": "边界值怎么取?",
                "error_type": "思路偏差",
                "ai_analysis": "要取边界两侧。",
            }],
            "mastery_updates": [{
                "knowledge_point": "边界值分析", "mastery_level": 40,
            }],
        },
    }
    memory_node.memory_write_node(state)

    check = Session()
    try:
        record = check.query(MasteryRecord).one()
        assert record.kp_id == 31
        assert record.mastery_level == 40
    finally:
        check.close()
