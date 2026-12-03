"""题库多格式导入:txt/md/docx/xlsx/图片

解析口径:
- 文本文档按题目模板解析,支持编号块与 [单选] 等题型标记
- Excel/docx 表格按表头列解析,无表头时按固定列顺序
- 图片先由识图模型提取文字,再走文本模板解析
"""
import re
from pathlib import Path

from app.services.material_parser import IMAGE_EXTS, extract_text_async

TYPE_MAP = {
    "单选": "single", "单选题": "single",
    "多选": "multiple", "多选题": "multiple",
    "判断": "judge", "判断题": "judge",
    "简答": "short", "简答题": "short",
}
TYPE_LABEL = {
    "single": "单选", "multiple": "多选", "judge": "判断", "short": "简答",
}
TRUE_WORDS = {"对", "正确", "是", "true", "t", "1"}
FALSE_WORDS = {"错", "错误", "否", "false", "f", "0"}
DOC_EXTS = {".txt", ".md", ".docx"}
SHEET_EXTS = {".xlsx", ".xlsm"}


def _clean_line(raw: str) -> str:
    line = (raw or "").replace("\u3000", " ").strip()
    line = line.replace("：", ":").replace("【", "[").replace("】", "]")
    return line


def _infer_type(item: dict) -> str:
    if item.get("type"):
        return item["type"]
    options = item.get("options") or []
    answer = str(item.get("answer") or "").strip()
    if len(options) >= 2:
        letters = re.sub(r"[\s,，、;；]", "", answer.upper())
        return "multiple" if len(letters) > 1 else "single"
    if answer.upper() in TRUE_WORDS or answer.upper() in FALSE_WORDS:
        return "judge"
    return "short"


def _normalize_multi_answer(answer: str) -> str:
    cleaned = re.sub(r"[\s、;；/|]+", ",", (answer or "").upper())
    if "," not in cleaned and re.fullmatch(r"[A-F]{2,}", cleaned):
        return ",".join(cleaned)
    return ",".join(part for part in cleaned.split(",") if part)


def _finalize_item(item: dict) -> tuple:
    stem = (item.get("stem") or "").strip()
    if not stem:
        return None, "缺少题干"
    answer = str(item.get("answer") or "").strip()
    if not answer:
        return None, "缺少答案"
    qtype = _infer_type(item)
    options = item.get("options") or []
    if qtype in ("single", "multiple") and len(options) < 2:
        return None, "选择题至少需要 2 个选项"
    if qtype == "multiple":
        answer = _normalize_multi_answer(answer)
    if qtype == "judge" and not options:
        options = [
            {"key": "TRUE", "text": "正确"},
            {"key": "FALSE", "text": "错误"},
        ]
    difficulty = item.get("difficulty")
    try:
        difficulty = max(1, min(5, int(difficulty or 3)))
    except (TypeError, ValueError):
        difficulty = 3
    return {
        "type": qtype,
        "stem": stem[:5000],
        "options": options,
        "answer": answer[:2000],
        "analysis": (item.get("analysis") or "").strip()[:2000],
        "difficulty": difficulty,
        "_line": item.get("_line", 0),
    }, None


def parse_questions_from_text(text: str) -> tuple[list[dict], list[dict]]:
    """按题目模板解析纯文本,返回 (有效题目, 错误列表)"""
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    items: list[dict] = []
    errors: list[dict] = []
    current = None

    def flush():
        nonlocal current
        if not current:
            return
        raw = current.pop("_raw", "")
        finalized, error = _finalize_item(current)
        if error:
            errors.append({
                "line": current.get("_line", 0),
                "message": error,
                "raw": raw[:120],
            })
        else:
            items.append(finalized)
        current = None

    number_re = re.compile(r"^\s*(\d+)\s*[.、]\s*(.*)$")
    type_re = re.compile(
        r"^\s*(?:\[(单选题|多选题|判断题|简答题|单选|多选|判断|简答)\]|"
        r"(单选题|多选题|判断题|简答题|单选|多选|判断|简答)\s*[:：])"
        r"\s*(.*)$"
    )
    option_re = re.compile(r"^([A-Fa-f])\s*[.、)）:：]\s*(.+)$")
    field_re = re.compile(
        r"^(答案|正确答案|解析|分析|难度|题型|类型)\s*[:：]\s*(.*)$"
    )

    for index, raw_line in enumerate(lines, start=1):
        line = _clean_line(raw_line)
        if not line:
            continue

        start_match = type_re.match(line)
        number_match = number_re.match(line)
        if start_match:
            flush()
            label = start_match.group(1) or start_match.group(2)
            current = {
                "_line": index,
                "_raw": raw_line,
                "type": TYPE_MAP.get(label, "single"),
                "stem": start_match.group(3).strip(),
                "options": [],
            }
            continue
        if number_match:
            flush()
            current = {
                "_line": index,
                "_raw": raw_line,
                "stem": number_match.group(2).strip(),
                "options": [],
            }
            continue

        if current is None:
            continue

        field_match = field_re.match(line)
        if field_match:
            key, value = field_match.group(1), field_match.group(2).strip()
            if key in ("答案", "正确答案"):
                current["answer"] = value
            elif key in ("解析", "分析"):
                current["analysis"] = value
            elif key == "难度":
                current["difficulty"] = value
            elif key in ("题型", "类型"):
                current["type"] = TYPE_MAP.get(value, current.get("type"))
            continue

        option_match = option_re.match(line)
        if option_match:
            current.setdefault("options", []).append({
                "key": option_match.group(1).upper(),
                "text": option_match.group(2).strip(),
            })
            continue

        # 未识别行并入题干,保留多行题干
        current["stem"] = f"{current.get('stem', '')}\n{line}".strip()

    flush()
    return items, errors


def _cell(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _rows_to_items(rows, start_line: int = 1) -> tuple[list[dict], list[dict]]:
    """把表格行转换为题目;自动识别表头,否则按固定列顺序"""
    rows = [[_cell(cell) for cell in row] for row in rows]
    rows = [(idx, row) for idx, row in enumerate(rows, start=start_line)
            if any(cell for cell in row)]
    if not rows:
        return [], []

    header_index = None
    headers = []
    for idx, row in rows[:5]:
        joined = " ".join(row)
        if "题干" in joined or "题目" in joined:
            if "答案" in joined or "题型" in joined:
                header_index = idx
                headers = [cell.replace(" ", "") for cell in row]
                break

    def find_col(*names):
        for pos, name in enumerate(headers):
            if name in names:
                return pos
        return None

    col_type = col_stem = col_answer = col_analysis = col_difficulty = None
    option_cols = {}
    if header_index is not None:
        col_type = find_col("题型", "类型")
        col_stem = find_col("题干", "题目", "问题")
        col_answer = find_col("答案", "正确答案")
        col_analysis = find_col("解析", "分析")
        col_difficulty = find_col("难度")
        for key in "ABCDEF":
            for name in (key, f"选项{key}", f"{key}选项"):
                pos = find_col(name)
                if pos is not None:
                    option_cols[key] = pos
                    break

    items: list[dict] = []
    errors: list[dict] = []
    for idx, row in rows:
        if header_index is not None and idx <= header_index:
            continue
        if header_index is not None:
            def at(pos):
                return row[pos] if pos is not None and pos < len(row) else ""
            label = at(col_type)
            item = {
                "type": TYPE_MAP.get(label, None),
                "stem": at(col_stem),
                "answer": at(col_answer),
                "analysis": at(col_analysis),
                "difficulty": at(col_difficulty),
                "_line": idx,
                "options": [
                    {"key": key, "text": at(pos)}
                    for key, pos in sorted(option_cols.items(), key=lambda kv: kv[0])
                    if at(pos)
                ],
            }
        else:
            padded = row + [""] * (9 - len(row))
            item = {
                "type": TYPE_MAP.get(padded[0], None),
                "stem": padded[1],
                "options": [
                    {"key": key, "text": padded[2 + offset]}
                    for offset, key in enumerate("ABCD")
                    if padded[2 + offset]
                ],
                "answer": padded[6],
                "analysis": padded[7],
                "difficulty": padded[8],
                "_line": idx,
            }
        if not any([item.get("stem"), item.get("answer")]):
            continue
        finalized, error = _finalize_item(item)
        if error:
            errors.append({
                "line": idx,
                "message": error,
                "raw": " | ".join(cell for cell in row if cell)[:120],
            })
        else:
            items.append(finalized)
    return items, errors


def _read_plain(path: Path) -> str:
    for encoding in ("utf-8-sig", "utf-8", "gbk"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="ignore")


def _parse_docx(path: Path) -> tuple[list[dict], list[dict]]:
    from docx import Document

    document = Document(str(path))
    text_parts = []
    for paragraph in document.paragraphs:
        if paragraph.text.strip():
            text_parts.append(paragraph.text)
    items, errors = parse_questions_from_text("\n".join(text_parts))
    if items or errors:
        return items, errors
    # 段落未命中模板时,尝试把表格当作题目表
    table_items: list[dict] = []
    table_errors: list[dict] = []
    for table in document.tables:
        rows = [[cell.text for cell in row.cells] for row in table.rows]
        rows_items, rows_errors = _rows_to_items(rows)
        table_items.extend(rows_items)
        table_errors.extend(rows_errors)
    return table_items, table_errors


def _parse_sheet(path: Path) -> tuple[list[dict], list[dict]]:
    from openpyxl import load_workbook

    workbook = load_workbook(str(path), read_only=True, data_only=True)
    try:
        sheet = workbook.worksheets[0]
        rows = list(sheet.iter_rows(values_only=True))
        return _rows_to_items(rows, start_line=1)
    finally:
        workbook.close()


async def parse_question_file(path: Path, filename: str) -> tuple[list[dict], list[dict]]:
    """按扩展名解析题目文件,返回 (题目列表, 错误列表)"""
    suffix = Path(filename).suffix.lower()
    if suffix in SHEET_EXTS:
        return _parse_sheet(path)
    if suffix == ".docx":
        return _parse_docx(path)
    if suffix in DOC_EXTS:
        return parse_questions_from_text(_read_plain(path))
    if suffix in IMAGE_EXTS:
        text = await extract_text_async(path, filename)
        return parse_questions_from_text(text)
    raise ValueError("暂不支持该文件格式，请上传 txt/md/docx/xlsx 或图片")
