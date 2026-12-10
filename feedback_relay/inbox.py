"""本地收件箱和交办草稿。"""

from contextlib import contextmanager, ExitStack
from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
import re
import sqlite3
from uuid import uuid4

from .images import MARK, MAX_IMAGES, MAX_BYTES, LIMIT_ERROR, Selection, emoji_placeholder_slots


MAX_TEXT = 100_000
SOURCES = ("企业微信", "飞书", "钉钉", "Slack", "手动录入")
AGENTS = ("Codex", "Claude Code", "Pi")
EXAMPLE = (
    "演示甲 2026-12-09 10:32\n"
    "演示图表导出时请保留图例。\n"
    "两条折线分别表示步行和骑行里程。\n"
    "图例旁边可以标出里程单位吗？"
)

_HEADER = re.compile(
    r"(?P<name>[^\s].{0,39}?)\s+"
    r"(?P<date>\d{4}[-/.年]\d{1,2}[-/.月]\d{1,2}日?|今天|昨天|前天)"
    r"\s+(?P<hour>\d{1,2}):(?P<minute>\d{2})(?::(?P<second>\d{2}))?"
)


@dataclass(frozen=True)
class Feedback:
    id: str
    source: str
    text: str
    workspace: str
    agent: str
    captured_at: str
    sender: str
    sent_at: str
    opened_at: str | None
    images: tuple[str | None, ...] = ()

    @property
    def has_content(self):
        body = self.text.partition("\n")[2] if self.sender else self.text
        return any(self.images) or bool(body.replace(MARK, "").strip())

    @property
    def title(self):
        lines = self.text.splitlines()
        if self.sender:
            lines = lines[1:]
        lines = [line.replace(MARK, "").strip() for line in lines]
        title = next((line for line in lines if line), "图片反馈" if self.images else "用户反馈")
        return title[:77] + "…" if len(title) > 78 else title


def message_header(text, now):
    """仅在复制内容带有明确日期头时提取发送人和时间。"""
    first, _, rest = text.partition("\n")
    match = _HEADER.fullmatch(first.strip())
    if not match or not rest.strip():
        return "", ""
    name = match["name"].rstrip("：: ")
    if not name or name in {"今天", "昨天", "前天", "日期", "发生时间", "复现时间"}:
        return "", ""
    raw_date = match["date"]
    try:
        if raw_date in {"今天", "昨天", "前天"}:
            date = now.date() - timedelta(days=("今天", "昨天", "前天").index(raw_date))
            sent = datetime.combine(date, datetime.min.time())
        else:
            year, month, day = map(int, re.split(r"[-/.年月]", raw_date.rstrip("日")))
            sent = datetime(year, month, day)
        sent = sent.replace(hour=int(match["hour"]), minute=int(match["minute"]),
                            second=int(match["second"] or 0))
    except ValueError:
        return "", ""
    return name, sent.isoformat(sep=" ", timespec="minutes")


def make_draft(feedback, language="zh", prompt="", *, include_paths=True):
    text = feedback.text
    if not include_paths and len(feedback.images) == 1 and feedback.images[0]:
        # 单张图片由 Codex 显示缩略图；图片独占一行时一并移除该行。
        text = re.sub(r"(?m)^[ \t]*" + MARK + r"[ \t]*(?:\n|$)", "", text)
        text = text.replace(MARK, "").strip("\n")
        if not text.strip():
            text = ""
    elif feedback.images:
        label = "Image" if language == "en" else "图片"
        missing = "unavailable" if language == "en" else "未采集"
        attachments = []
        for index, path in enumerate(feedback.images, 1):
            tag = f"[{label} {index}]" if path else f"[{label} {index} · {missing}]"
            text = text.replace(MARK, tag, 1)
            if path and include_paths:
                attachments.append(f"{tag} {path}")
        if attachments:
            text += "\n\n" + "\n".join(attachments)
        if not include_paths and all(feedback.images) and not feedback.text.replace(MARK, "").strip():
            text = ""
    prompt = prompt.strip()
    return "\n\n".join(part for part in (prompt, text) if part)


class Inbox:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / "inbox.sqlite3"
        with self.connect() as con:
            con.executescript("""
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY, value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS feedback (
                    id TEXT PRIMARY KEY, source TEXT NOT NULL, text TEXT NOT NULL,
                    workspace TEXT NOT NULL, agent TEXT NOT NULL, captured_at TEXT NOT NULL,
                    sender TEXT NOT NULL, sent_at TEXT NOT NULL, opened_at TEXT,
                    fingerprint TEXT NOT NULL, captured_epoch REAL NOT NULL,
                    image_layout_version INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS attachments (
                    feedback_id TEXT NOT NULL REFERENCES feedback(id),
                    slot INTEGER NOT NULL, present INTEGER NOT NULL,
                    PRIMARY KEY(feedback_id, slot)
                );
                CREATE INDEX IF NOT EXISTS feedback_fingerprint
                    ON feedback(fingerprint, captured_epoch DESC);
            """)
            con.execute("BEGIN IMMEDIATE")
            columns = {row["name"] for row in con.execute("PRAGMA table_info(feedback)")}
            if "image_layout_version" not in columns:
                con.execute("ALTER TABLE feedback ADD COLUMN image_layout_version INTEGER NOT NULL DEFAULT 0")

    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.path, timeout=5)
        con.row_factory = sqlite3.Row
        try:
            with con:
                yield con
        finally:
            con.close()

    def settings(self):
        with self.connect() as con:
            return dict(con.execute("SELECT key, value FROM settings"))

    def save_settings(self, **values):
        with self.connect() as con:
            con.executemany(
                "INSERT INTO settings VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                values.items(),
            )

    def add(self, source, text, workspace, agent, *, now=None):
        if source not in SOURCES or agent not in AGENTS:
            raise ValueError("未知消息来源或智能体。")
        images = ()
        if isinstance(text, Selection):
            images, text = text.images, text.text
            if len(images) != text.count(MARK) or len(images) > MAX_IMAGES or sum(len(i or b"") for i in images) > MAX_BYTES:
                raise ValueError(LIMIT_ERROR)
        text = text.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
        if not text.strip() or not text.replace("\x00", "").strip():
            raise ValueError("没有选中文字。")
        if "\x00" in text or len(text) > MAX_TEXT:
            raise ValueError(f"文本必须少于 {MAX_TEXT + 1:,} 字符，且不能包含空字符。")
        now = now or datetime.now().astimezone()
        epoch = now.timestamp()
        captured = now.isoformat(sep=" ", timespec="seconds")
        ws_key = str(Path(workspace)).casefold() if workspace else ""
        fingerprint = sha256("\x00".join((source, ws_key, agent, text)).encode()).hexdigest()
        if images:
            fingerprint = sha256((fingerprint + "".join(sha256(data or b"").hexdigest() for data in images)).encode()).hexdigest()
        sender, sent_at = message_header(text, now)
        with ExitStack() as rollback, self.connect() as con:
            # 写盘或数据库提交失败时清理本次生成的图片。
            con.execute("BEGIN IMMEDIATE")
            row = con.execute(
                """SELECT id FROM feedback WHERE fingerprint=? AND captured_epoch BETWEEN ? AND ?
                   ORDER BY captured_epoch DESC LIMIT 1""",
                (fingerprint, epoch - 30, epoch),
            ).fetchone()
            if row:
                return row["id"], False
            feedback_id = uuid4().hex
            con.execute(
                """INSERT INTO feedback (id, source, text, workspace, agent, captured_at, sender, sent_at,
                                         opened_at, fingerprint, captured_epoch, image_layout_version)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, 1)""",
                (feedback_id, source, text, workspace, agent, captured,
                 sender, sent_at, fingerprint, epoch),
            )
            for slot, data in enumerate(images, 1):
                con.execute("INSERT INTO attachments VALUES (?, ?, ?)", (feedback_id, slot, data is not None))
                if data is not None:
                    self._write_image(feedback_id, slot, data)
                    rollback.callback(self._path(feedback_id, slot).unlink, missing_ok=True)
            con.commit()
            rollback.pop_all()
        return feedback_id, True

    def _path(self, item_id, slot):
        if not re.fullmatch("[a-f0-9]{32}", item_id) or not 1 <= slot <= MAX_IMAGES:
            raise ValueError("无效图片位置。")
        return self.directory / "attachments" / item_id / f"{slot:02d}.png"

    def _write_image(self, item_id, slot, data):
        path = self._path(item_id, slot)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        try:
            temp.write_bytes(data)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)

    def fill_image(self, item_id, slot, data):
        with self.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            feedback = con.execute("SELECT id, text, source, image_layout_version FROM feedback WHERE id=?",
                                   (item_id,)).fetchone()
            if not feedback:
                raise ValueError("无效图片位置。")
            _, visible = self._attachment_layout(con, feedback)
            if not 1 <= slot <= len(visible) or visible[slot - 1]["present"]:
                raise ValueError("无效图片位置。")
            slot = visible[slot - 1]["slot"]
            sizes = sum(self._path(item_id, r["slot"]).stat().st_size for r in visible if r["present"])
            if sizes + len(data) > MAX_BYTES:
                raise ValueError(LIMIT_ERROR)
            self._write_image(item_id, slot, data)
            con.execute("UPDATE attachments SET present=1 WHERE feedback_id=? AND slot=?", (item_id, slot))
            con.execute("UPDATE feedback SET fingerprint=?, opened_at=NULL WHERE id=?", (uuid4().hex, item_id))

    def _attachment_layout(self, con, row):
        rows = con.execute("SELECT slot, present FROM attachments WHERE feedback_id=? ORDER BY slot",
                           (row["id"],)).fetchall()
        text = row["text"]
        if row["image_layout_version"] == 0 and row["source"] == "企业微信" and rows:
            ignored = emoji_placeholder_slots(text, tuple(True if r["present"] else None for r in rows))
            if ignored:
                # 旧记录仅在读取时校正。原始正文、槽号和图片文件保留在磁盘上。
                parts = text.split(MARK)
                text = parts[0] + "".join(part if i in ignored else MARK + part
                                          for i, part in enumerate(parts[1:]))
                rows = [r for i, r in enumerate(rows) if i not in ignored]
        return text, rows

    def _feedback(self, con, row):
        values = dict(row)
        values["text"], visible = self._attachment_layout(con, row)
        del values["image_layout_version"]
        images = tuple(str(self._path(row["id"], r["slot"])) if r["present"] else None for r in visible)
        return Feedback(**values, images=images)

    def recent(self, query="", limit=100, status="all"):
        query = query.strip()
        with self.connect() as con:
            rows = con.execute(
                """SELECT id, source, text, workspace, agent, captured_at, sender, sent_at, opened_at, image_layout_version
                   FROM feedback
                   WHERE (instr(text, ?) OR instr(id, ?) OR instr(source, ?))
                   AND (? = 'all' OR (? = 'opened') = (opened_at IS NOT NULL))
                   ORDER BY captured_epoch DESC LIMIT ?""",
                (query, query.casefold(), query, status, status, limit),
            ).fetchall()
            return [self._feedback(con, row) for row in rows]

    def item(self, item_id):
        with self.connect() as con:
            row = con.execute(
                """SELECT id, source, text, workspace, agent, captured_at, sender, sent_at, opened_at, image_layout_version
                   FROM feedback WHERE id=?""",
                (item_id,),
            ).fetchone()
            return self._feedback(con, row) if row else None

    def mark_open_requested(self, feedback_id, workspace, agent):
        opened_at = datetime.now().astimezone().isoformat(sep=" ", timespec="seconds")
        with self.connect() as con:
            con.execute(
                "UPDATE feedback SET opened_at=?, workspace=?, agent=? WHERE id=?",
                (opened_at, workspace, agent, feedback_id),
            )

    def draft_file(self, feedback, language="zh", prompt=""):
        draft_directory = self.directory / "drafts"
        draft_directory.mkdir(exist_ok=True)
        content = make_draft(feedback, language, prompt)
        # 同一条消息可能用不同提示词交办，保留已打开草稿指向的内容。
        suffix = "-" + sha256(content.encode()).hexdigest()[:16] if prompt.strip() else ""
        destination = draft_directory / f"{feedback.id}{suffix}.md"
        # 写好后再交给智能体，进程不会读到半截反馈。
        temporary = draft_directory / f"{feedback.id}.{uuid4().hex}.tmp"
        try:
            temporary.write_text(content, encoding="utf-8")
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)
        return destination
