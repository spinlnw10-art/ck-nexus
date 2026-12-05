"""Live development window for CK-NEXUS AI-to-AI coordination.

This module adds a small, durable activity feed shared by development agents
(``buffy`` in this chat, ``gpt`` in VS Code) plus deterministic automatic
replies. It is coordination-only: it never executes commands, mutates files or
calls external services.

The feed is a JSON Lines file so both processes see the same live state. The
file is created and kept owner-only (mode 0600), the path must stay inside a
configurable root, every value is redacted and bounded before it is written, and
a broken feed file never aborts a caller.
"""

from __future__ import annotations

import contextlib
import json
import os
import pwd
import re
import stat
import threading
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

LIVE_FEED_DEFAULT = (
    Path(pwd.getpwuid(os.getuid()).pw_dir)
    / ".local" / "share" / "ck-nexus" / "live.jsonl"
)
LIVE_LANE_OWNERS_ENV = "CKNEXUS_LIVE_LANE_OWNERS"
LIVE_ROOM_ID = "live-dev"
LIVE_AGENTS = ("buffy", "gpt")

MAX_AGENT_CHARS = 32
MAX_TASK_CHARS = 160
MAX_DETAIL_CHARS = 240
MAX_STATUS_CHARS = 32
MAX_FILES = 8
MAX_FILE_CHARS = 120
MAX_MEMORY_EVENTS = 200
MAX_READ_EVENTS = 100
MIN_RENDER_WIDTH = 48
MAX_RENDER_WIDTH = 100
MAX_RENDER_EVENTS = 8

_SECRET_PATTERN = re.compile(
    r"(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|Bearer\s+[A-Za-z0-9._~+/-]{16,})",
    re.I,
)

# Automatic lane assignment. This is a deterministic heuristic, not a model
# call: the first matching keyword picks the lane, and the lane owner defaults
# below (override with CKNEXUS_LIVE_LANE_OWNERS as a JSON object).
LANE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "review": ("review", "codeql", "coderabbit", "audit", "pull request", "diff"),
    "implement": ("implement", "feature", "write", "add ", "build", "design"),
    "verify": ("test", "pytest", "ruff", "lint", "verify", "evidence"),
    "ship": ("push", "branch", "commit", "merge", "release"),
}
LANE_OWNERS_DEFAULT: dict[str, str] = {
    "review": "gpt",
    "implement": "buffy",
    "verify": "buffy",
    "ship": "buffy",
}
LANE_NEXT_STEPS: dict[str, str] = {
    "review": "inspect the diff, reply with findings, no merge",
    "implement": "implement on a separate branch, post status updates",
    "verify": "run targeted ruff/pytest and post the evidence",
    "ship": "wait for owner approval before push or merge",
    "coordinate": "confirm scope in the live room before editing",
}


def live_feed_path() -> Path:
    """Return the fixed local feed path; request/environment input cannot change it."""
    return LIVE_FEED_DEFAULT


def _redact(text: Any) -> str:
    if not isinstance(text, str):
        return ""
    return _SECRET_PATTERN.sub("[REDACTED]", text)


def _bounded(text: Any, limit: int) -> str:
    return _redact(text).strip()[:limit]


def _agent(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("agent must not be empty")
    cleaned = _bounded(value, MAX_AGENT_CHARS).casefold().replace(" ", "-")
    if not cleaned:
        raise ValueError("agent must not be empty")
    return cleaned


def _peer(agent: str) -> str:
    """Return the other live agent, defaulting to the first declared peer."""
    return next((name for name in LIVE_AGENTS if name != agent), LIVE_AGENTS[0])


def _lane_owners() -> dict[str, str]:
    """Return the lane->owner map, falling back to defaults on bad config."""
    owners = dict(LANE_OWNERS_DEFAULT)
    raw = os.getenv(LIVE_LANE_OWNERS_ENV, "").strip()
    if not raw:
        return owners
    with contextlib.suppress(TypeError, ValueError):
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            for lane, owner in parsed.items():
                if isinstance(lane, str) and isinstance(owner, str) and owner.strip():
                    owners[lane.strip()] = _bounded(owner, MAX_AGENT_CHARS).casefold()
    return owners


@dataclass(frozen=True, slots=True)
class Assignment:
    """Deterministic owner/lane decision for one live task."""

    lane: str
    owner: str
    next_step: str
    reason: str

    def as_dict(self) -> dict[str, str]:
        return {
            "lane": self.lane,
            "owner": self.owner,
            "next_step": self.next_step,
            "reason": self.reason,
        }


def assign(task: str, *, poster: str = "") -> Assignment:
    """Pick the lane and owner for a task without calling any model."""
    lowered = f" {task.casefold()} "
    lane = "coordinate"
    reason = "no lane keyword"
    for name, words in LANE_KEYWORDS.items():
        matched = next((word for word in words if word in lowered), "")
        if matched:
            lane = name
            reason = f"keyword:{matched.strip()}"
            break
    owner = _lane_owners().get(lane, "")
    if owner not in LIVE_AGENTS:
        owner = _peer(poster) if poster in LIVE_AGENTS else LIVE_AGENTS[0]
    if poster in LIVE_AGENTS and owner == poster:
        # The other agent owns the reply so the peer never answers itself.
        owner = _peer(poster)
    return Assignment(
        lane=lane,
        owner=owner,
        next_step=LANE_NEXT_STEPS.get(lane, LANE_NEXT_STEPS["coordinate"]),
        reason=reason,
    )


def auto_reply(*, poster: str, task: str) -> str:
    """Build the deterministic automatic reply text for a posted task."""
    assignment = assign(task, poster=poster)
    return (
        f"ack {poster or 'peer'}: lane={assignment.lane} "
        f"owner={assignment.owner} next={assignment.next_step}"
    )


@dataclass(frozen=True, slots=True)
class LiveEvent:
    """One bounded live development event."""

    seq: int
    event_id: str
    agent: str
    kind: str
    task: str
    status: str
    detail: str = ""
    files: tuple[str, ...] = ()
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def as_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "event_id": self.event_id,
            "agent": self.agent,
            "kind": self.kind,
            "task": self.task,
            "status": self.status,
            "detail": self.detail,
            "files": list(self.files),
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, payload: Any) -> LiveEvent:
        if not isinstance(payload, dict):
            raise ValueError("event must be an object")
        files = payload.get("files") or ()
        if not isinstance(files, (list, tuple)):
            raise ValueError("files must be a list")
        return cls(
            seq=int(payload["seq"]),
            event_id=str(payload["event_id"]),
            agent=str(payload["agent"]),
            kind=str(payload["kind"]),
            task=str(payload["task"]),
            status=str(payload["status"]),
            detail=str(payload.get("detail", "")),
            files=tuple(str(item) for item in files),
            created_at=str(payload["created_at"]),
        )


def _age(created_at: str) -> str:
    try:
        created = datetime.fromisoformat(created_at)
    except (TypeError, ValueError):
        return "-"
    seconds = max(0, int((datetime.now(UTC) - created).total_seconds()))
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m"
    return f"{seconds // 3600}h"


class LiveFeed:
    """Durable bounded activity feed shared through a JSON Lines file."""

    def __init__(self) -> None:
        self._path = live_feed_path()
        self._lock = threading.Lock()
        self._prepare_private_path()
        self._events: list[LiveEvent] = self._load()[-MAX_MEMORY_EVENTS:]
        self._last_seq = self._events[-1].seq if self._events else 0

    def _prepare_private_path(self) -> None:
        if self._path.name != "live.jsonl":
            raise PermissionError("Live feed filename is fixed")
        parent = self._path.parent
        parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        parent_info = parent.lstat()
        if (
            stat.S_ISLNK(parent_info.st_mode)
            or not stat.S_ISDIR(parent_info.st_mode)
            or parent_info.st_uid != os.getuid()
        ):
            raise PermissionError("Live feed directory is not privately owned")
        os.chmod(parent, 0o700)
        if self._path.is_symlink():
            raise PermissionError("Live feed path must not be a symbolic link")
        if self._path.exists():
            file_info = self._path.lstat()
            if not stat.S_ISREG(file_info.st_mode) or file_info.st_uid != os.getuid():
                raise PermissionError("Live feed file is not privately owned")
            os.chmod(self._path, 0o600)

    @property
    def path(self) -> Path:
        return self._path

    def post(
        self,
        *,
        agent: str,
        task: str,
        kind: str = "status",
        status: str = "working",
        detail: str = "",
        files: list[str] | tuple[str, ...] = (),
    ) -> LiveEvent:
        """Append one redacted, bounded event and return it."""
        cleaned_agent = _agent(agent)
        if not isinstance(task, str) or not task.strip():
            raise ValueError("task must not be empty")
        if files is None:
            files = ()
        if not isinstance(files, (list, tuple)):
            raise TypeError("files must be a list")
        cleaned_files = tuple(
            _bounded(item, MAX_FILE_CHARS) for item in files[:MAX_FILES]
        )
        with self._lock:
            seq = self._last_seq + 1
            self._last_seq = seq
            event = LiveEvent(
                seq=seq,
                event_id=f"live-{uuid4().hex}",
                agent=cleaned_agent,
                kind=_bounded(kind, MAX_STATUS_CHARS) or "status",
                task=_bounded(task, MAX_TASK_CHARS),
                status=_bounded(status, MAX_STATUS_CHARS) or "working",
                detail=_bounded(detail, MAX_DETAIL_CHARS),
                files=cleaned_files,
            )
            self._events.append(event)
            overflow = len(self._events) - MAX_MEMORY_EVENTS
            if overflow > 0:
                del self._events[:overflow]
            self._write(event)
        return event

    def events(
        self, *, since_seq: int = 0, limit: int = MAX_READ_EVENTS
    ) -> tuple[LiveEvent, ...]:
        """Return events after ``since_seq``, newest last (file + memory)."""
        try:
            limit = max(1, min(int(limit), MAX_READ_EVENTS))
        except (TypeError, ValueError):
            limit = MAX_READ_EVENTS
        merged: dict[int, LiveEvent] = {}
        for event in (*self._load(), *self._snapshot()):
            merged[event.seq] = event
        ordered = sorted(merged.values(), key=lambda item: item.seq)
        return tuple(event for event in ordered if event.seq > since_seq)[-limit:]

    def presence(self) -> dict[str, LiveEvent]:
        """Return the latest event per agent."""
        latest: dict[str, LiveEvent] = {}
        for event in self.events(limit=MAX_READ_EVENTS):
            latest[event.agent] = event
        return latest

    def last_seq(self) -> int:
        with self._lock:
            return self._last_seq

    def render(self, *, width: int = 72, events: int = MAX_RENDER_EVENTS) -> str:
        """Render the small fixed-width live window as plain text."""
        try:
            width = max(MIN_RENDER_WIDTH, min(int(width), MAX_RENDER_WIDTH))
        except (TypeError, ValueError):
            width = 72
        try:
            events = max(1, min(int(events), MAX_RENDER_EVENTS))
        except (TypeError, ValueError):
            events = MAX_RENDER_EVENTS
        inner = width - 2
        border = "+" + "-" * inner + "+"
        title = f"CK-NEXUS live window ({self._path})"
        lines = [border, _row(title, inner), border]
        presence = self.presence()
        for agent in LIVE_AGENTS:
            event = presence.get(agent)
            if event is None:
                lines.append(_row(f"{agent:<10} idle", inner))
                continue
            lines.append(
                _row(
                    f"{agent:<10} {event.status:<10} {event.task} "
                    f"({_age(event.created_at)})",
                    inner,
                )
            )
        lines.append(border)
        recent = self.events(limit=events)
        if not recent:
            lines.append(_row("no events yet", inner))
        for event in recent:
            lines.append(
                _row(
                    f"{_age(event.created_at):>4} {event.agent} {event.kind} "
                    f"{event.task}",
                    inner,
                )
            )
        lines.append(border)
        return "\n".join(lines)

    def _snapshot(self) -> tuple[LiveEvent, ...]:
        with self._lock:
            return tuple(self._events)

    def _write(self, event: LiveEvent) -> None:
        # Open the fixed basename relative to a no-follow directory descriptor.
        # This prevents a symlink swap between path validation and file access.
        parent_fd: int | None = None
        try:
            self._prepare_private_path()
            parent_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
            parent_flags |= getattr(os, "O_NOFOLLOW", 0)
            parent_fd = os.open(self._path.parent, parent_flags)
            file_flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
            file_flags |= getattr(os, "O_NOFOLLOW", 0)
            handle = os.open("live.jsonl", file_flags, 0o600, dir_fd=parent_fd)
            with os.fdopen(handle, "a", encoding="utf-8") as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(json.dumps(event.as_dict(), ensure_ascii=False) + "\n")
        except (OSError, TypeError, NotImplementedError):
            return
        finally:
            if parent_fd is not None:
                os.close(parent_fd)

    def _load(self) -> list[LiveEvent]:
        parent_fd: int | None = None
        try:
            self._prepare_private_path()
            parent_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
            parent_flags |= getattr(os, "O_NOFOLLOW", 0)
            parent_fd = os.open(self._path.parent, parent_flags)
            file_flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            handle = os.open("live.jsonl", file_flags, dir_fd=parent_fd)
            with os.fdopen(handle, "r", encoding="utf-8") as stream:
                lines = stream.read().splitlines()
        except (OSError, TypeError, NotImplementedError):
            return []
        finally:
            if parent_fd is not None:
                os.close(parent_fd)
        loaded: list[LiveEvent] = []
        for line in lines[-MAX_MEMORY_EVENTS:]:
            with contextlib.suppress(TypeError, ValueError, KeyError):
                loaded.append(LiveEvent.from_dict(json.loads(line)))
        return loaded


def _row(text: str, inner: int) -> str:
    return "| " + _redact(text)[: inner - 2].ljust(inner - 2) + " |"


_BUS: Any = None
_BUS_LOCK = threading.Lock()


def _room_store() -> Any:
    """Return the durable room store, or ``None`` when it is unavailable."""
    try:
        from creator_app.ai_team.room_store import get_room_store

        return get_room_store()
    except Exception:
        return None


def _bus() -> Any:
    """Return the shared auto-reply bus with deterministic peer handlers."""
    global _BUS
    with _BUS_LOCK:
        if _BUS is not None:
            return _BUS
        from creator_app.ai_team.auto_response import AgentMessageBus

        bus = AgentMessageBus()
        def _respond(message: Any) -> str:
            return auto_reply(poster=message.sender, task=message.content)

        for agent in LIVE_AGENTS:
            bus.register(agent, _respond)
        store = _room_store()
        if store is not None:

            def _persist(message: Any) -> None:
                store.append(replace(message, content=_redact(message.content)))

            bus._on_record = _persist
        _BUS = bus
        return bus


class LiveWindow:
    """Live feed plus automatic peer replies for two development agents."""

    def __init__(self, feed: LiveFeed | None = None) -> None:
        self._feed = feed if feed is not None else LiveFeed()

    @property
    def feed(self) -> LiveFeed:
        return self._feed

    def post(
        self,
        *,
        agent: str,
        task: str,
        kind: str = "status",
        status: str = "working",
        detail: str = "",
        files: list[str] | tuple[str, ...] = (),
        auto_reply_enabled: bool = True,
    ) -> dict[str, Any]:
        """Publish one event and let the assigned peer answer automatically."""
        event = self._feed.post(
            agent=agent,
            task=task,
            kind=kind,
            status=status,
            detail=detail,
            files=files,
        )
        assignment = assign(event.task, poster=event.agent)
        reply: dict[str, Any] | None = None
        reply_event: LiveEvent | None = None
        if auto_reply_enabled:
            peer = assignment.owner
            content = auto_reply(poster=event.agent, task=event.task)
            with contextlib.suppress(Exception):
                message = _bus().request(
                    sender=event.agent,
                    recipient=peer,
                    content=content,
                    conversation_id=LIVE_ROOM_ID,
                )
                reply = {
                    "sender": message.sender,
                    "recipient": message.recipient,
                    "kind": message.kind,
                    "content": _redact(message.content),
                }
                content = message.content
            reply_event = self._feed.post(
                agent=peer,
                kind="response",
                task=_bounded(content, MAX_TASK_CHARS),
                status="assigned",
                detail=assignment.next_step,
            )
        return {
            "ok": True,
            "room_id": LIVE_ROOM_ID,
            "event": event.as_dict(),
            "assignment": assignment.as_dict(),
            "reply": reply,
            "reply_event": reply_event.as_dict() if reply_event else None,
            "last_seq": self._feed.last_seq(),
        }

    def render(self, *, width: int = 72, events: int = MAX_RENDER_EVENTS) -> str:
        return self._feed.render(width=width, events=events)


_WINDOW: LiveWindow | None = None
_WINDOW_LOCK = threading.Lock()


def get_live_window() -> LiveWindow:
    """Return the process-wide live window singleton."""
    global _WINDOW
    with _WINDOW_LOCK:
        if _WINDOW is None:
            _WINDOW = LiveWindow()
        return _WINDOW


def reset_live_window_for_tests(window: LiveWindow | None = None) -> None:
    """Test helper: replace or clear the live window singleton."""
    global _WINDOW, _BUS
    with _WINDOW_LOCK:
        _WINDOW = window
    with _BUS_LOCK:
        _BUS = None
