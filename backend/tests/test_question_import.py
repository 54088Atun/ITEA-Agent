"""题库多格式导入:文本模板 / Excel / Word / 图片

覆盖:
- 文本模板解析出单选/多选/判断,错误带行号
- 无题型标记时按选项与答案推断
- xlsx 表头解析、docx 段落解析、图片识图降级
- 批量入库全量校验,非法题目整体拒绝
"""
import asyncio

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.services.question_importer as importer
from app.api.exams import import_questions
from app.db.session import Base
from app.models.course import Course
from app.models.question import Question
from app.models.user import User
from app.schemas.exam import QuestionImportRequest
from app.services.question_importer import (
    _rows_to_items, parse_question_file, parse_questions_from_text,
)

SAMPLE_TEXT = """[单选] 以下哪个是等价类?
A. 有效等价类
B. 无效等价类
答案: A
解析: 按输入域划分
难度: 4

[多选] 下列属于测试类型的是
A. 单元测试
B. 集成测试
C. 验收测试
答案: A、B
难度: 2

[判断] 边界值分析属于黑盒测试
答案: 正确
"""


def test_parse_text_template():
    items, errors = parse_questions_from_text(SAMPLE_TEXT)
    assert errors == []
    assert [item["type"] for item in items] == ["single", "multiple", "judge"]
    assert items[0]["answer"] == "A"
    assert items[0]["difficulty"] == 4
    assert items[0]["_line"] == 1
    assert items[1]["answer"] == "A,B"
    assert items[2]["options"] == [
        {"key": "TRUE", "text": "正确"},
        {"key": "FALSE", "text": "错误"},
    ]


def test_parse_text_reports_line_errors():
    text = """[单选] 缺少答案的题
A. 甲
B. 乙

[单选] 每题缺选项
答案: A
"""
    items, errors = parse_questions_from_text(text)
    assert items == []
    assert [(e["line"], e["message"]) for e in errors] == [
        (1, "缺少答案"),
        (5, "选择题至少需要 2 个选项"),
    ]


def test_infer_type_without_label():
    text = """1. 下列属于黑盒测试的是
A. 等价类划分
B. 代码审查
答案: AB
"""
    items, errors = parse_questions_from_text(text)
    assert errors == []
    assert items[0]["type"] == "multiple"
    assert items[0]["answer"] == "A,B"


def test_rows_with_header():
    rows = [
        ["题型", "题干", "A", "B", "答案", "解析", "难度"],
        ["单选", "以下哪个是等价类?", "有效", "无效", "A", "按输入域", "4"],
        ["判断", "边界值属于黑盒测试", "", "", "正确", "", "2"],
    ]
    items, errors = _rows_to_items(rows, start_line=1)
    assert errors == []
    assert [item["type"] for item in items] == ["single", "judge"]
    assert items[0]["options"] == [
        {"key": "A", "text": "有效"},
        {"key": "B", "text": "无效"},
    ]
    assert items[1]["answer"] == "正确"
    assert items[0]["_line"] == 2


def test_rows_without_header_use_fixed_columns():
    rows = [
        ["单选", "固定列题干", "甲", "乙", "", "", "A", "解析", "3"],
    ]
    items, errors = _rows_to_items(rows, start_line=1)
    assert errors == []
    assert items[0]["stem"] == "固定列题干"
    assert items[0]["answer"] == "A"


def test_parse_txt_file(tmp_path):
    path = tmp_path / "questions.txt"
    path.write_text(SAMPLE_TEXT, encoding="utf-8")
    items, errors = asyncio.run(parse_question_file(path, "questions.txt"))
    assert errors == []
    assert len(items) == 3


def test_parse_xlsx_file(tmp_path):
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["题型", "题干", "A", "B", "答案", "解析", "难度"])
    sheet.append(["单选", "从 Excel 导入的题", "甲", "乙", "B", "", "3"])
    path = tmp_path / "questions.xlsx"
    workbook.save(path)

    items, errors = asyncio.run(parse_question_file(path, "questions.xlsx"))
    assert errors == []
    assert items[0]["stem"] == "从 Excel 导入的题"
    assert items[0]["answer"] == "B"


def test_parse_docx_file(tmp_path):
    from docx import Document

    document = Document()
    for line in SAMPLE_TEXT.splitlines():
        if line.strip():
            document.add_paragraph(line)
    path = tmp_path / "questions.docx"
    document.save(path)

    items, errors = asyncio.run(parse_question_file(path, "questions.docx"))
    assert errors == []
    assert len(items) == 3


def test_parse_image_uses_extracted_text(tmp_path, monkeypatch):
    async def fake_extract(path, filename):
        return SAMPLE_TEXT

    monkeypatch.setattr(importer, "extract_text_async", fake_extract)
    path = tmp_path / "questions.png"
    path.write_bytes(b"fake")
    items, errors = asyncio.run(parse_question_file(path, "questions.png"))
    assert errors == []
    assert len(items) == 3


def test_unsupported_extension(tmp_path):
    path = tmp_path / "questions.pdf"
    path.write_text("x", encoding="utf-8")
    with pytest.raises(ValueError):
        asyncio.run(parse_question_file(path, "questions.pdf"))


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    session.add_all([
        User(id=1, role="teacher", name="张老师", email="t1@example.com",
             password_hash="x", status="active"),
        Course(id=10, teacher_id=1, name="软件测试", code="ST101",
               audit_status="approved"),
    ])
    session.commit()
    yield session
    session.close()
    engine.dispose()


def _item(**overrides):
    data = {
        "type": "single", "stem": "批量导入题",
        "options": [{"key": "A", "text": "甲"}, {"key": "B", "text": "乙"}],
        "answer": "A", "difficulty": 3,
    }
    data.update(overrides)
    return data


def test_import_questions_batch(db):
    result = import_questions(
        QuestionImportRequest(course_id=10, items=[_item(), _item(stem="第二题")]),
        db.get(User, 1), db,
    )
    assert result["created"] == 2
    rows = db.query(Question).all()
    assert {row.source for row in rows} == {"import"}


def test_import_questions_rejects_invalid_batch(db):
    with pytest.raises(HTTPException) as exc:
        import_questions(
            QuestionImportRequest(
                course_id=10,
                items=[_item(), _item(answer="Z", _line=8)],
            ),
            db.get(User, 1), db,
        )
    assert exc.value.status_code == 400
    detail = exc.value.detail
    assert detail["errors"][0]["line"] == 8
    assert db.query(Question).count() == 0
