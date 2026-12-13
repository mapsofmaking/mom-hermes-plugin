"""Room gate: in a group room, Bernard answers only when a collective declares that room.

A collective declares a room in its public `collective.ttl`:

    <#collective> sc:chatRoom [ sc:platform "matrix" ; sc:chatId "!roomid" ] .

`sc:platform` is the Hermes platform name (matrix, discord, telegram, signal, ...) and
`sc:chatId` the chat id Hermes reports for that room, so the gate compares without converting.

v1 reads a fixed list of collective documents from the plugin settings
(`plugins.entries.mom.settings.collectives`). v2 will walk the Maps of Making roster instead.

Rules, in order:
- no messaging platform (CLI, local, background work): allowed, the operator is at the keyboard;
- a DM: allowed; who may DM is the platform allowlist's job (MATRIX_ALLOWED_USERS);
- a room declared by one of the collectives: allowed;
- anything else, including a read that failed: refused (fail closed).

Each collective document is cached for TTL_S seconds: every read leaves a receipt in the pod's
access log, and a turn must not wait on the pod.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass
from typing import Callable, Iterable

log = logging.getLogger(__name__)

SC = "https://w3id.org/solid-collective/vocab#"
CHAT_ROOM, PLATFORM, CHAT_ID = SC + "chatRoom", SC + "platform", SC + "chatId"

TTL_S = 300.0
FAILURE_TTL_S = 30.0
# Well under Hermes's hook timeout (30 s): a pre_llm_call that times out is skipped, i.e. fails open.
FETCH_TIMEOUT_S = 5.0
OPERATOR_PLATFORMS = frozenset({"", "local", "cli"})

Room = tuple[str, str]  # (platform, chat_id)


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str  # operator | dm | declared | undeclared | no-room


def _values(node: dict, predicate: str) -> list:
    v = node.get(predicate, [])
    return v if isinstance(v, list) else [v]


def _literal(node: dict, predicate: str) -> str:
    for v in _values(node, predicate):
        if isinstance(v, dict) and "@value" in v:
            return str(v["@value"]).strip()
        if isinstance(v, str):
            return v.strip()
    return ""


def rooms_from_jsonld(doc) -> set[Room]:
    """Every (platform, chat_id) declared with sc:chatRoom in an expanded JSON-LD document."""
    nodes = doc.get("@graph", [doc]) if isinstance(doc, dict) else list(doc or [])
    by_id = {n["@id"]: n for n in nodes if isinstance(n, dict) and "@id" in n}
    rooms: set[Room] = set()
    for node in nodes:
        if not isinstance(node, dict):
            continue
        for ref in _values(node, CHAT_ROOM):
            if not isinstance(ref, dict):
                continue
            room = by_id.get(ref.get("@id"), ref) if "@id" in ref else ref
            platform, chat_id = _literal(room, PLATFORM).lower(), _literal(room, CHAT_ID)
            if platform and chat_id:
                rooms.add((platform, chat_id))
    return rooms


def fetch_rooms(url: str) -> set[Room]:
    import httpx

    resp = httpx.get(url, headers={"Accept": "application/ld+json"}, timeout=FETCH_TIMEOUT_S,
                     follow_redirects=True)
    resp.raise_for_status()
    return rooms_from_jsonld(resp.json())


def _env_collectives() -> list[str]:
    return os.environ.get("MOM_GATE_COLLECTIVES", "").replace(",", " ").split()


class Gate:
    def __init__(self, collectives: Callable[[], Iterable[str]] = _env_collectives,
                 fetch: Callable[[str], set[Room]] = fetch_rooms, clock: Callable[[], float] = time.monotonic):
        self._collectives, self._fetch, self._clock = collectives, fetch, clock
        self._cache: dict[str, tuple[float, set[Room]]] = {}
        self._lock = threading.Lock()

    def _rooms_of(self, url: str) -> set[Room]:
        now = self._clock()
        with self._lock:
            hit = self._cache.get(url)
            if hit and hit[0] > now:
                return hit[1]
        try:
            rooms, ttl = self._fetch(url), TTL_S
        except Exception as exc:  # unreachable, 4xx, bad JSON: this collective declares nothing for now
            log.warning("mom gate: cannot read %s: %s", url, exc)
            rooms, ttl = set(), FAILURE_TTL_S
        with self._lock:
            self._cache[url] = (now + ttl, rooms)
        return rooms

    def declared_rooms(self) -> set[Room]:
        rooms: set[Room] = set()
        for url in self._collectives() or ():
            rooms |= self._rooms_of(str(url))
        return rooms

    def check(self, platform, chat_id, chat_type) -> Decision:
        platform = str(getattr(platform, "value", platform) or "").lower()
        chat_type = str(getattr(chat_type, "value", chat_type) or "").lower()
        chat_id = str(chat_id or "")
        if platform in OPERATOR_PLATFORMS:
            return Decision(True, "operator")
        if chat_type == "dm":
            return Decision(True, "dm")
        if chat_id and (platform, chat_id) in self.declared_rooms():
            return Decision(True, "declared")
        reason = "undeclared" if chat_id else "no-room"
        log.info("mom gate: refused platform=%r chat_id=%r chat_type=%r (%s)", platform, chat_id, chat_type, reason)
        return Decision(False, reason)

    def check_source(self, source) -> Decision:
        if source is None:
            return Decision(True, "operator")
        return self.check(getattr(source, "platform", ""), getattr(source, "chat_id", ""),
                          getattr(source, "chat_type", ""))


def session_room(platform_hint: str = "") -> tuple[str, str, str]:
    """(platform, chat_id, chat_type) of the running gateway turn, from Hermes's session context."""
    try:
        from gateway.session_context import get_session_env
    except ImportError:  # not inside Hermes
        return platform_hint, "", ""
    return (get_session_env("HERMES_SESSION_PLATFORM", "") or platform_hint,
            get_session_env("HERMES_SESSION_CHAT_ID", ""),
            get_session_env("HERMES_SESSION_CHAT_TYPE", ""))


gate = Gate()


def configure(collectives: Callable[[], Iterable[str]]) -> None:
    """Point the shared gate at the plugin settings (called from register)."""
    gate._collectives = collectives
