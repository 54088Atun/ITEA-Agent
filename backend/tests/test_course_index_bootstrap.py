"""课程索引按需构建(ensure_course_index)单元测试

覆盖四个分支:已有索引、缺索引可建、无素材、构建异常;
以及 rag_search 在按需构建后继续检索、无素材时返回明确不可用。
"""
import importlib

import pytest

rag_module = importlib.import_module("app.agent.tools.rag_search")


class _FakeManager:
    """最小检索后端:仅实现 index_ready / search"""

    def __init__(self, ready: bool = False):
        self.ready = ready

    def index_ready(self, course_id: int) -> bool:
        return self.ready

    def search(self, query, course_id, scope, top_k):
        return [{"text": "二叉树的中序遍历", "source": "讲义.pdf", "scope": "courseware"}]


@pytest.fixture(autouse=True)
def _clear_locks():
    """锁表是进程级全局状态,用例之间清空避免互相影响"""
    rag_module._index_locks.clear()
    yield
    rag_module._index_locks.clear()


def _patch_session(monkeypatch):
    """替换 SessionLocal,避免测试真连数据库"""
    import app.db.session as db_session

    closed = []

    class _FakeSession:
        def close(self):
            closed.append(True)

    monkeypatch.setattr(db_session, "SessionLocal", _FakeSession)
    return closed


def test_ensure_returns_true_when_index_exists(monkeypatch):
    manager = _FakeManager(ready=True)
    monkeypatch.setattr(rag_module, "get_manager", lambda: manager)
    built = []
    monkeypatch.setattr(
        rag_module, "rebuild_course_index",
        lambda db, course_id: built.append(course_id) or 1,
    )

    assert rag_module.ensure_course_index(10) is True
    assert built == []


def test_ensure_builds_missing_index(monkeypatch):
    manager = _FakeManager(ready=False)
    monkeypatch.setattr(rag_module, "get_manager", lambda: manager)
    closed = _patch_session(monkeypatch)
    built = []

    def fake_rebuild(db, course_id):
        built.append(course_id)
        return 3

    monkeypatch.setattr(rag_module, "rebuild_course_index", fake_rebuild)

    assert rag_module.ensure_course_index(10) is True
    assert built == [10]
    assert closed == [True]


def test_ensure_returns_false_without_materials(monkeypatch):
    manager = _FakeManager(ready=False)
    monkeypatch.setattr(rag_module, "get_manager", lambda: manager)
    _patch_session(monkeypatch)
    monkeypatch.setattr(rag_module, "rebuild_course_index", lambda db, course_id: 0)

    assert rag_module.ensure_course_index(10) is False


def test_ensure_swallows_build_exception(monkeypatch):
    manager = _FakeManager(ready=False)
    monkeypatch.setattr(rag_module, "get_manager", lambda: manager)
    _patch_session(monkeypatch)

    def boom(db, course_id):
        raise RuntimeError("建索引炸了")

    monkeypatch.setattr(rag_module, "rebuild_course_index", boom)

    # 不抛异常,返回 False,并且锁已被释放(不会卡死后续请求)
    assert rag_module.ensure_course_index(10) is False
    assert not rag_module._course_index_lock(10).locked()


def test_rag_search_builds_then_searches(monkeypatch):
    manager = _FakeManager(ready=False)
    monkeypatch.setattr(rag_module, "get_manager", lambda: manager)
    monkeypatch.setattr(rag_module, "agent_course_scope_error", lambda *a, **k: None)
    _patch_session(monkeypatch)

    def fake_rebuild(db, course_id):
        manager.ready = True  # 模拟 build_index 落盘元数据
        return 1

    monkeypatch.setattr(rag_module, "rebuild_course_index", fake_rebuild)

    result = rag_module.rag_search("遍历", 10, user_id=1)

    assert "error" not in result
    assert result["fragments"][0]["text"] == "二叉树的中序遍历"
    assert "[1] (来源: 讲义.pdf)" in result["context"]


def test_rag_search_reports_no_materials(monkeypatch):
    manager = _FakeManager(ready=False)
    monkeypatch.setattr(rag_module, "get_manager", lambda: manager)
    monkeypatch.setattr(rag_module, "agent_course_scope_error", lambda *a, **k: None)
    _patch_session(monkeypatch)
    monkeypatch.setattr(rag_module, "rebuild_course_index", lambda db, course_id: 0)

    result = rag_module.rag_search("遍历", 10, user_id=1)

    assert result["error"] == "index_unavailable"
    assert "本课程暂无已解析的资料" in result["context"]
    assert result["fragments"] == []
