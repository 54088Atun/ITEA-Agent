"""导入 uploads/<course_id>/ 下已存在但未入库的课程素材

用法(在 backend 目录):
    python scripts/import_materials.py --course-id 210014
    python scripts/import_materials.py --course-id 210014 --dry-run   # 只预览不写库
    python scripts/import_materials.py --all                          # 扫描所有课程的素材目录
    python scripts/import_materials.py --course-id 10 --scope syllabus

说明:
    - 只扫描 uploads/<course_id>/ 根目录下的文件;drafts/ 等子目录跳过,
      其中 drafts 是"知识点大纲草稿"(teacher.py 的 kp-drafts 接口写入),
      不是课程素材,不能被当作课件入库。
    - 幂等:按 file_path 判重,已登记过的文件直接跳过,重复执行不会重复入库。
    - 素材类型默认按文件名推断(教学大纲→syllabus,习题/练习→exercise,
      面试→interview,其余→courseware),也可用 --scope 强制指定。
    - 导入会建立 CourseMaterial + MaterialParseJob,并同步执行解析与内容审核;
      审核通过(approved + done)后由解析流程自动重建课程索引,
      因此不会绕过 moderation_status / parse status 的筛选条件。
    - 素材文件不存在时如实报告"没有可导入的文件",不伪造任何文本或来源。
"""
import argparse
import logging
import os
import sys

# 确保能导入 app 包
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

VALID_SCOPES = ("courseware", "syllabus", "exercise", "interview")


def _norm(path: str) -> str:
    """统一路径比较口径,避免 Windows 大小写/分隔符差异导致重复入库"""
    return os.path.normcase(os.path.abspath(path))


def infer_scope(filename: str) -> str:
    """按文件名推断素材类型,便于同目录下多种资料一次导入"""
    if "教学大纲" in filename or "大纲" in filename:
        return "syllabus"
    if "习题" in filename or "练习" in filename:
        return "exercise"
    if "面试" in filename:
        return "interview"
    return "courseware"


def collect_course_ids(course_id: int | None, scan_all: bool) -> list[int]:
    """确定要处理的课程:指定单课,或 uploads 下所有数字命名的课程目录"""
    if course_id:
        return [course_id]

    from app.core.config import settings

    if not scan_all:
        return []

    ids = []
    for name in sorted(os.listdir(settings.upload_path)):
        if name.isdigit():
            ids.append(int(name))
    return ids


def iter_material_files(course_dir) -> list:
    """列出课程目录根下的可解析素材文件(跳过 drafts 等子目录)"""
    from app.services.material_parser import SUPPORTED_EXTS

    files = []
    if not course_dir.is_dir():
        return files
    for entry in sorted(course_dir.iterdir()):
        if not entry.is_file():
            continue
        if entry.suffix.lower() not in SUPPORTED_EXTS:
            logger.info("跳过不支持的文件: %s", entry.name)
            continue
        if entry.stat().st_size <= 0:
            logger.warning("跳过空文件: %s", entry.name)
            continue
        files.append(entry)
    return files


def import_course(course_id: int, forced_scope: str | None, dry_run: bool) -> tuple[int, int, int]:
    """导入单课素材,返回 (导入成功, 跳过, 失败)"""
    from app.core.config import settings
    from app.db.session import SessionLocal
    from app.models.course import Course, CourseMaterial
    from app.services.material_parse_jobs import enqueue, run_parse_job

    imported = skipped = failed = 0
    course_dir = settings.upload_path / str(course_id)

    db = SessionLocal()
    try:
        course = db.query(Course).filter(Course.id == course_id).first()
        if course is None:
            logger.error("课程 %s 不存在,跳过", course_id)
            return 0, 0, 1

        files = iter_material_files(course_dir)
        if not files:
            logger.warning(
                "课程 %s 在 %s 下没有可导入的素材文件,请人工上传(PDF/DOCX/PPTX/TXT 等)",
                course_id, course_dir,
            )
            return 0, 0, 0

        existing = {
            _norm(row[0]) for row in db.query(CourseMaterial.file_path).filter(
                CourseMaterial.course_id == course_id,
            ).all()
        }

        for path in files:
            if _norm(str(path)) in existing:
                logger.info("已入库,跳过: %s", path.name)
                skipped += 1
                continue

            scope = forced_scope or infer_scope(path.name)

            if dry_run:
                logger.info("[dry-run] 将导入: %s (title=%s, scope=%s)",
                            path, path.stem, scope)
                imported += 1
                continue

            material = CourseMaterial(
                course_id=course_id, type=scope, title=path.stem[:200],
                file_path=str(path), chunk_count=0,
                moderation_status="pending",
            )
            try:
                db.add(material)
                db.commit()
                db.refresh(material)
                job = enqueue(db, material)
                job = run_parse_job(db, job.id)
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                failed += 1
                logger.error("导入失败 %s: %s", path.name, exc)
                continue

            if job is not None and job.status == "done":
                imported += 1
                logger.info(
                    "导入成功: %s (material=%s, chunks=%s)",
                    path.name, material.id, material.chunk_count,
                )
            else:
                # 审核拒绝或解析失败:如实记录,不改写状态
                failed += 1
                logger.warning(
                    "入库但解析未通过: %s (material=%s, status=%s, error=%s)",
                    path.name, material.id,
                    job.status if job else "unknown",
                    (job.error if job else "") or "",
                )
    finally:
        db.close()
    return imported, skipped, failed


def main():
    parser = argparse.ArgumentParser(description="导入 uploads/<course_id>/ 下未入库的课程素材")
    parser.add_argument("--course-id", type=int, default=None, help="只处理指定课程")
    parser.add_argument("--all", action="store_true", help="扫描 uploads 下所有课程目录")
    parser.add_argument("--scope", choices=VALID_SCOPES, default=None,
                        help="强制指定素材类型;不填则按文件名推断")
    parser.add_argument("--dry-run", action="store_true", help="只预览,不写库")
    args = parser.parse_args()

    course_ids = collect_course_ids(args.course_id, args.all)
    if not course_ids:
        print("请指定 --course-id 或 --all")
        sys.exit(2)

    total_imported = total_skipped = total_failed = 0
    for cid in course_ids:
        imported, skipped, failed = import_course(cid, args.scope, args.dry_run)
        total_imported += imported
        total_skipped += skipped
        total_failed += failed

    prefix = "[dry-run] 将" if args.dry_run else ""
    print(
        f"{prefix}导入 {total_imported} 个 / 跳过 {total_skipped} 个 / 失败 {total_failed} 个"
    )
    if total_failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
