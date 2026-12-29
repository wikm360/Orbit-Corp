"""Personal-chat turns that outlive the HTTP request.

A turn (one user question -> one assistant reply) used to live inside the SSE response: if the browser disconnected
(page change, reload, closed tab) Starlette cancelled the generator and the reply was never saved. Now a turn is a
detached background task:

* `service.begin_personal_turn` saves the user message and an assistant row with `status=generating`, registers an
  `ActiveTurn` here and spawns the task. The HTTP response only *follows* the turn (`follow`).
* While running, the turn keeps its events in memory (live fan-out to any number of followers) and checkpoints the
  partial text / artifacts / steps into the assistant row every second (`checkpoint_loop`), so the state also survives
  for readers that load the conversation over REST.
* `GET /chat/conversations/{id}/stream` re-attaches to a running turn: a `snapshot` of what exists so far, then the
  live tail. Any process other than the one running the turn falls back to polling the row (`service.attach_*`).
* A `generating` row whose heartbeat stopped (server restart/crash) is orphaned: `fail_stale_turns` marks it `failed`.

Only the process that owns the task can stop it; the registry is in-memory by design (single backend process in the
current deployment; the DB row is the cross-process source of truth).
"""

import asyncio
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator, Coroutine
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session_factory
from app.features.chat.financial import has_financial_artifacts
from app.features.chat.models import Message, MessageStatus

logger = logging.getLogger(__name__)

CHECKPOINT_INTERVAL_SECONDS = 1.0
#: A running turn writes its row at least this often, even when nothing new arrived (long silent tool calls).
HEARTBEAT_SECONDS = 5.0
#: A generating row older than this without a heartbeat is considered orphaned.
STALE_AFTER = timedelta(seconds=60)
SSE_HEARTBEAT_SECONDS = 10

INTERRUPTED_NOTE = "⚠️ پردازش پاسخ قطع شد (راه‌اندازی مجدد یا خطای سرور). لطفاً دوباره تلاش کنید."


def sse_frame(event: str, data: dict) -> str:
    # Same framing as before turns became detached (a frame starts with `event:`): existing clients parse it as is.
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def record_step(steps: list[dict], data: dict) -> None:
    """Appends an `agent_activity` event to a turn's step list (the shape stored in `messages.steps`)."""
    step = {k: data[k] for k in ("status", "tool", "args") if data.get(k) is not None}
    if steps and all(steps[-1].get(k) == step.get(k) for k in ("status", "tool", "args")):
        return
    close_steps(steps)
    steps.append({"id": str(len(steps)), **step, "state": "running", "timestamp": int(time.time() * 1000)})


def close_steps(steps: list[dict], state: str = "completed") -> None:
    for step in steps:
        if step["state"] == "running":
            step["state"] = state


@dataclass(eq=False)
class ActiveTurn:
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    user_id: uuid.UUID
    #: Every event of the turn in order; `seq` is the index. Small (text deltas), dropped with the turn.
    events: list[tuple[str, dict]] = field(default_factory=list)
    subscribers: set[asyncio.Queue] = field(default_factory=set)
    partial: list[str] = field(default_factory=list)
    artifacts: list[dict] = field(default_factory=list)
    steps: list[dict] = field(default_factory=list)
    task: asyncio.Task | None = None
    finished: bool = False
    stop_requested: bool = False
    #: True only while the agent loop itself runs; Stop may cancel the task then, never during the final save.
    engine_running: bool = False
    dirty: bool = False

    # -- fan-out -----------------------------------------------------------------------------------------------
    def publish(self, event: str, data: dict) -> None:
        seq = len(self.events)
        self.events.append((event, data))
        for queue in self.subscribers:
            queue.put_nowait((seq, event, data))

    def subscribe(self, from_seq: int = 0) -> asyncio.Queue:
        """A queue pre-loaded with `events[from_seq:]`, then fed live. `None` marks the end of the turn."""
        queue: asyncio.Queue = asyncio.Queue()
        for seq in range(from_seq, len(self.events)):
            queue.put_nowait((seq, *self.events[seq]))
        if self.finished:
            queue.put_nowait(None)
        else:
            self.subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        self.subscribers.discard(queue)

    def finish(self) -> None:
        self.finished = True
        for queue in self.subscribers:
            queue.put_nowait(None)
        self.subscribers.clear()

    # -- aggregated state (what a late reader needs) ---------------------------------------------------------
    def record(self, event: str, data: dict) -> None:
        """Folds an agent event into the partial state that is checkpointed and sent as a snapshot."""
        if event == "agent_activity":
            record_step(self.steps, data)
        elif event == "delta":
            self.partial.append(data["content"])
        elif event == "artifact":
            artifact = data["artifact"]
            query_id = artifact.get("query_id") if isinstance(artifact, dict) else None
            index = next((i for i, a in enumerate(self.artifacts) if query_id and a.get("query_id") == query_id), None)
            if index is None:
                self.artifacts.append(artifact)
            else:
                self.artifacts[index] = artifact
        self.dirty = True

    def close_steps(self, state: str = "completed") -> None:
        close_steps(self.steps, state)

    def text(self) -> str:
        return "".join(self.partial)

    def snapshot(self) -> dict:
        return {
            "message_id": str(self.message_id),
            "content": self.text(),
            "artifacts": list(self.artifacts),
            "steps": [dict(step) for step in self.steps],
            "status": MessageStatus.GENERATING.value,
        }


_active: dict[uuid.UUID, ActiveTurn] = {}
_tasks: set[asyncio.Task] = set()  # strong references: the loop only keeps weak ones


def get_active_turn(conversation_id: uuid.UUID) -> ActiveTurn | None:
    return _active.get(conversation_id)


def register(turn: ActiveTurn) -> None:
    _active[turn.conversation_id] = turn


def unregister(turn: ActiveTurn) -> None:
    if _active.get(turn.conversation_id) is turn:
        del _active[turn.conversation_id]


def spawn(coro: Coroutine[Any, Any, Any]) -> asyncio.Task:
    task = asyncio.create_task(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return task


async def shutdown(timeout: float = 5.0) -> None:
    """Server stopping: cancel running turns so each can mark its reply as interrupted instead of leaving it orphaned."""
    tasks = [turn.task for turn in _active.values() if turn.task is not None]
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.wait(tasks, timeout=timeout)


# -- following a turn over SSE ---------------------------------------------------------------------------------


async def follow(turn: ActiveTurn, from_seq: int = 0, *, snapshot: bool = False) -> AsyncIterator[str]:
    """SSE frames of a turn. `snapshot=True` starts with the state so far and then only the new events (re-attach)."""
    if snapshot:
        initial = turn.snapshot()
        queue = turn.subscribe(len(turn.events))
        yield sse_frame("snapshot", initial)
    else:
        queue = turn.subscribe(from_seq)
    try:
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=SSE_HEARTBEAT_SECONDS)
            except asyncio.TimeoutError:
                # Tools such as ask_accounting_db can be silent for minutes; idle connections get cut by proxies.
                yield ": ping\n\n"
                continue
            if item is None:
                return
            _, event, data = item
            yield sse_frame(event, data)
    finally:
        turn.unsubscribe(queue)


# -- persistence -------------------------------------------------------------------------------------------------


def _row_values(turn: ActiveTurn) -> dict:
    return {
        "content": turn.text(),
        "artifacts": list(turn.artifacts),
        "steps": [dict(step) for step in turn.steps],
        "contains_financial": has_financial_artifacts(turn.artifacts),
        "updated_at": func.now(),
    }


async def write_checkpoint(turn: ActiveTurn) -> None:
    """Persists the partial state. Guarded by `status = generating` so it can never overwrite the final result."""
    async with async_session_factory() as db:
        await db.execute(
            update(Message)
            .where(Message.id == turn.message_id, Message.status == MessageStatus.GENERATING.value)
            .values(**_row_values(turn))
        )
        await db.commit()


async def checkpoint_loop(turn: ActiveTurn) -> None:
    last_write = time.monotonic()
    while not turn.finished:
        await asyncio.sleep(CHECKPOINT_INTERVAL_SECONDS)
        if turn.finished:
            return
        now = time.monotonic()
        if not turn.dirty and now - last_write < HEARTBEAT_SECONDS:
            continue
        turn.dirty = False
        try:
            await write_checkpoint(turn)
            last_write = now
        except Exception:  # a failed checkpoint must never kill the turn; the next tick retries
            logger.exception("Checkpoint of turn %s failed", turn.message_id)


# -- orphans -----------------------------------------------------------------------------------------------------


def _fresh_cutoff(older_than: timedelta) -> datetime:
    return datetime.now(timezone.utc) - older_than


async def fail_stale_turns(
    db: AsyncSession, conversation_id: uuid.UUID | None = None, *, older_than: timedelta = STALE_AFTER
) -> int:
    """Marks `generating` replies whose heartbeat stopped as `failed` (the process that ran them is gone)."""
    heartbeat = func.coalesce(Message.updated_at, Message.created_at)
    stmt = select(Message).where(Message.status == MessageStatus.GENERATING.value, heartbeat < _fresh_cutoff(older_than))
    if conversation_id is not None:
        stmt = stmt.where(Message.conversation_id == conversation_id)
    rows = (await db.execute(stmt)).scalars().all()
    changed = 0
    for message in rows:
        if (turn := _active.get(message.conversation_id)) is not None and turn.message_id == message.id:
            continue  # alive in this process, merely slow to checkpoint
        message.content = f"{message.content}\n\n{INTERRUPTED_NOTE}" if message.content else INTERRUPTED_NOTE
        message.status = MessageStatus.FAILED.value
        message.updated_at = datetime.now(timezone.utc)
        changed += 1
    if changed:
        await db.commit()
        logger.warning("Marked %d orphaned assistant repl%s as failed", changed, "y" if changed == 1 else "ies")
    return changed


async def conversations_with_active_turn(db: AsyncSession, conversation_ids: list[uuid.UUID]) -> set[uuid.UUID]:
    if not conversation_ids:
        return set()
    heartbeat = func.coalesce(Message.updated_at, Message.created_at)
    result = await db.execute(
        select(Message.conversation_id)
        .where(
            Message.conversation_id.in_(conversation_ids),
            Message.status == MessageStatus.GENERATING.value,
            heartbeat >= _fresh_cutoff(STALE_AFTER),
        )
        .distinct()
    )
    return set(result.scalars().all())


async def has_fresh_generating_reply(db: AsyncSession, conversation_id: uuid.UUID) -> bool:
    return conversation_id in await conversations_with_active_turn(db, [conversation_id])
