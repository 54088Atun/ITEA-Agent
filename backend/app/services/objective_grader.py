"""客观题判分:考试与作业共用

口径:
- 单选/判断:完全匹配得满分
- 多选:无错选按选中比例给分,全部选对才计为正确
"""
from app.models.question import Question

TRUE_SET = {"TRUE", "T", "1", "对", "正确", "是"}
FALSE_SET = {"FALSE", "F", "0", "错", "错误", "否"}


def normalize_given(q: Question, given: str) -> str:
    """把学生作答归一化为可比较的字符串"""
    value = (given or "").strip()
    if q.type == "judge":
        upper = value.upper()
        if upper in TRUE_SET or value in TRUE_SET:
            return "true"
        if upper in FALSE_SET or value in FALSE_SET:
            return "false"
        return upper.lower()
    if q.type == "multiple":
        parts = [
            p.strip().upper()
            for p in value.replace("，", ",").split(",")
            if p.strip()
        ]
        return ",".join(sorted(set(parts)))
    return value.upper()


def grade_objective(q: Question, given: str, full_score: int) -> tuple[int, bool]:
    """客观题计分:多选无错选按比例给分,全对才计为正确"""
    normalized = normalize_given(q, given)
    expected = normalize_given(q, q.answer)
    if q.type != "multiple":
        ok = normalized == expected
        return (full_score if ok else 0), ok

    selected = set(normalized.split(",")) if normalized else set()
    answers = set(expected.split(",")) if expected else set()
    ok = selected == answers
    if not selected or not selected.issubset(answers):
        return 0, False
    if ok:
        return full_score, True
    return round(full_score * len(selected) / len(answers)), False
