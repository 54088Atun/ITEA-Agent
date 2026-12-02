"""批量重建课程检索索引

用法(在 backend 目录):
    python scripts/reindex_all.py                  # 重建全部课程
    python scripts/reindex_all.py --course-id 210014
    python scripts/reindex_all.py --only-missing   # 只补还没有索引的课程

说明:
    索引按"审核通过 + 解析完成"的素材构建(rebuild_course_index 的筛选条件),
    无向量依赖时自动降级为 BM25 词法检索。--only-missing 用于首次部署/重启后
    一次性补齐历史课程,已有索引的课程直接跳过。
"""
import argparse
import logging
import os
import sys

# 确保能导入 app 包
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def collect_course_ids(course_id: int | None) -> list[int]:
    """取待处理课程:指定单课,否则取 courses 表全部课程"""
    from app.db.session import SessionLocal
    from app.models.course import Course

    if course_id:
        return [course_id]

    db = SessionLocal()
    try:
        return [row[0] for row in db.query(Course.id).order_by(Course.id).all()]
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description="批量重建课程检索索引")
    parser.add_argument("--course-id", type=int, default=None, help="只处理指定课程")
    parser.add_argument(
        "--only-missing", action="store_true",
        help="只补还没有索引文件的课程",
    )
    args = parser.parse_args()

    from app.agent.tools.rag_search import index_ready, rebuild_course_index
    from app.db.session import SessionLocal

    course_ids = collect_course_ids(args.course_id)
    built = skipped = failed = 0

    for cid in course_ids:
        if args.only_missing and index_ready(cid):
            skipped += 1
            continue
        # 每课程独立会话,单课失败只回滚自己,不影响后续课程
        db = SessionLocal()
        try:
            total = rebuild_course_index(db, cid)
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            failed += 1
            logger.error("课程 %s 建索引失败: %s", cid, exc)
        else:
            if total > 0:
                built += 1
                logger.info("课程 %s 建索引完成(%d chunks)", cid, total)
            else:
                # 没有已审核且解析完成的素材,如实跳过,不伪造索引
                skipped += 1
                logger.warning("课程 %s 无已解析素材,跳过", cid)
        finally:
            db.close()

    print(f"建索引 {built} 门 / 跳过 {skipped} 门 / 失败 {failed} 门")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
