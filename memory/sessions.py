"""会话持久化: SQLite 存储对话历史, 支持列出 / 恢复 / 删除。

零依赖 (标准库 sqlite3)。数据库默认 data/sessions.db。
消息中的 tool_calls 以 JSON 序列化, 加载时还原, 保证 ReAct 历史完整可续。
"""

import json
import sqlite3
import time
import uuid
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "sessions.db"


class SessionStore:
    def __init__(self, db_path: str | Path = DEFAULT_DB):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        # check_same_thread=False: Web 模式下工作线程与事件循环线程共用
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_tables()

    def _init_tables(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT '新对话',
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                idx INTEGER NOT NULL,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT,
                tool_calls TEXT,
                tool_call_id TEXT,
                PRIMARY KEY (session_id, idx)
            );
        """)
        self.conn.commit()

    # ---- 会话 ----

    def create(self, title: str = "新对话") -> str:
        sid = uuid.uuid4().hex[:12]
        now = time.time()
        self.conn.execute(
            "INSERT INTO sessions (id, title, created_at, updated_at) VALUES (?,?,?,?)",
            (sid, title, now, now),
        )
        self.conn.commit()
        return sid

    def list(self) -> list[dict]:
        rows = self.conn.execute("""
            SELECT s.id, s.title, s.updated_at, COUNT(m.idx) AS n
            FROM sessions s LEFT JOIN messages m ON m.session_id = s.id
            GROUP BY s.id ORDER BY s.updated_at DESC
        """).fetchall()
        return [dict(r) for r in rows]

    def set_title(self, session_id: str, title: str):
        self.conn.execute(
            "UPDATE sessions SET title=?, updated_at=? WHERE id=?",
            (title[:60], time.time(), session_id),
        )
        self.conn.commit()

    def delete(self, session_id: str):
        self.conn.execute("DELETE FROM messages WHERE session_id=?", (session_id,))
        self.conn.execute("DELETE FROM sessions WHERE id=?", (session_id,))
        self.conn.commit()

    # ---- 消息 ----

    def save(self, session_id: str, messages: list[dict]):
        """整体替换某会话的消息 (简单可靠, 对话规模下性能足够)。"""
        self.conn.execute("DELETE FROM messages WHERE session_id=?", (session_id,))
        self.conn.executemany(
            "INSERT INTO messages (idx, session_id, role, content, tool_calls, tool_call_id) "
            "VALUES (?,?,?,?,?,?)",
            [
                (
                    i, session_id, m.get("role"),
                    m.get("content"),
                    json.dumps(m["tool_calls"], ensure_ascii=False) if m.get("tool_calls") else None,
                    m.get("tool_call_id"),
                )
                for i, m in enumerate(messages)
            ],
        )
        self.conn.execute(
            "UPDATE sessions SET updated_at=? WHERE id=?", (time.time(), session_id)
        )
        self.conn.commit()

    def load(self, session_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT role, content, tool_calls, tool_call_id FROM messages "
            "WHERE session_id=? ORDER BY idx", (session_id,)
        ).fetchall()
        messages = []
        for r in rows:
            m: dict = {"role": r["role"], "content": r["content"]}
            if r["tool_calls"]:
                m["tool_calls"] = json.loads(r["tool_calls"])
            if r["tool_call_id"]:
                m["tool_call_id"] = r["tool_call_id"]
            messages.append(m)
        return messages

    def close(self):
        self.conn.close()