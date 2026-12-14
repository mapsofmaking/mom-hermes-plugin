"""Room gate: in a group room, Bernard answers only when a collective or a space declares that room.

Two ways to declare a room, read from the same list of public documents:

1. A collective's `collective.ttl`:

    <#collective> sc:chatRoom [ sc:platform "matrix" ; sc:chatId "!roomid" ] .

   `sc:platform` is the Hermes platform name (matrix, discord, telegram, signal, ...) and
   `sc:chatId` the chat id Hermes reports for that room, so the gate compares without converting.

2. A space's `space.ttl`, as mom-home writes it from the card's "Matrix room" field:

    <#space> schema:contactPoint [ a schema:ContactPoint ;
        schema:url <https://matrix.to/#/%23yourspace:server> ; schema:contactType "Matrix" ] .

   The matrix.to link (or a `matrix:` URI) holds a room alias or a room id.

Hermes reports Matrix rooms by room id, so a declared alias (`#name:server`) is resolved to its room
id with the Matrix directory API on the bot's homeserver. Aliases are resolved only when a group room
is not declared by id: DMs and the operator never wait on the network.

v1 reads a fixed list of documents from the plugin settings (`plugins.entries.mom.settings.collectives`
and `.spaces`, merged). v2 will walk the Maps of Making roster instead. The result is a union: a room is
allowed if any document declares it, a document may declare several rooms, several documents may
declare the same room.

Rules, in order:
- no messaging platform (CLI, local, background work): allowed, the operator is at the keyboard;
- a DM: allowed; who may DM is the platform allowlist's job (MATRIX_ALLOWED_USERS);
- a room declared by one of the documents, by id or by alias: allowed;
- anything else, including a read that failed: refused (fail closed).

Each document and each alias resolution is cached for TTL_S seconds: every read leaves a receipt in
the pod's access log, and a turn must not wait on the pod.

Cold-cache budget: a check may read N documents and resolve M aliases, each up to FETCH_TIMEOUT_S, one
after the other. Hermes's hook timeout is 30 s and a timed-out pre_llm_call fails *open*, so keep the
list short (a handful of documents and aliases).
"""
from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass
from typing import Callable, Iterable, Optional
from urllib.parse import quote, unquote, urlsplit

log = logging.getLogger(__name__)

SC = "https://w3id.org/solid-collective/vocab#"
CHAT_ROOM, PLATFORM, CHAT_ID = SC + "chatRoom", SC + "platform", SC + "chatId"
# mom-home writes https://schema.org/; accept the http form too, older tools still emit it.
SCHEMA_NS = ("https://schema.org/", "http://schema.org/")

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


def _schema_values(node: dict, local: str) -> list:
    return [v for ns in SCHEMA_NS for v in _values(node, ns + local)]


def _iri_or_literal(values: list) -> list[str]:
    """schema:url comes as an IRI ({"@id": ...}) from Turtle, as a literal when written by hand."""
    out = []
    for v in values:
        if isinstance(v, dict):
            v = v.get("@id", v.get("@value", ""))
        if isinstance(v, str) and v.strip():
            out.append(v.strip())
    return out


def _matrix_id(candidate: str) -> str:
    """A room alias (#name:server) or room id (!id or !id:server), else ''."""
    local, _, server = candidate[1:].partition(":")
    if candidate.startswith("#") and local and server:
        return candidate
    if candidate.startswith("!") and len(candidate) > 1:
        return candidate
    return ""


def matrix_room_from_url(url: str) -> str:
    """The room alias or room id in a matrix.to link or a matrix: URI, else '' (users, events, other links).

    https://matrix.to/#/%23space:server?via=x -> #space:server
    https://matrix.to/#/!roomid:server/$event -> !roomid:server
    matrix:r/space:server                     -> #space:server
    matrix:roomid/roomid:server?via=x         -> !roomid:server
    """
    url = (url or "").strip()
    if url.lower().startswith("matrix:"):
        # Cut the query and the path before decoding: an encoded '/' or '?' in the id stays in the id.
        path = url[len("matrix:"):].split("?", 1)[0]
        parts = path.split("/")
        if len(parts) < 2 or not parts[1]:
            return ""
        kind, ident = parts[0].lower(), unquote(parts[1])
        if kind == "r":
            return _matrix_id("#" + ident)
        if kind == "roomid":
            return _matrix_id("!" + ident)
        return ""
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    if parts.scheme not in ("https", "http") or (parts.hostname or "").lower() != "matrix.to":
        return ""
    # The fragment is "/<id>[/<event>][?via=...]"; the id's own '#' is usually encoded as %23.
    fragment = parts.fragment.lstrip("/").split("?", 1)[0].split("/", 1)[0]
    return _matrix_id(unquote(fragment))


def rooms_from_jsonld(doc) -> set[Room]:
    """Every room declared in an expanded JSON-LD document: sc:chatRoom nodes and Matrix contactPoints.

    Matrix rooms from contactPoints come back as ("matrix", "#alias:server") or ("matrix", "!roomid");
    the gate resolves aliases later.
    """
    nodes = doc.get("@graph", [doc]) if isinstance(doc, dict) else list(doc or [])
    by_id = {n["@id"]: n for n in nodes if isinstance(n, dict) and "@id" in n}

    def deref(ref):
        return by_id.get(ref.get("@id"), ref) if "@id" in ref else ref

    rooms: set[Room] = set()
    for node in nodes:
        if not isinstance(node, dict):
            continue
        for ref in _values(node, CHAT_ROOM):
            if not isinstance(ref, dict):
                continue
            room = deref(ref)
            platform, chat_id = _literal(room, PLATFORM).lower(), _literal(room, CHAT_ID)
            if platform and chat_id:
                rooms.add((platform, chat_id))
        for ref in _schema_values(node, "contactPoint"):
            if not isinstance(ref, dict):
                continue
            # Only the contactPoint's own schema:url: the space's schema:url is its website.
            point = deref(ref)
            kinds = {str(v.get("@value", "") if isinstance(v, dict) else v).strip().lower()
                     for v in _schema_values(point, "contactType")}
            if "matrix" not in kinds:
                continue
            for url in _iri_or_literal(_schema_values(point, "url")):
                chat_id = matrix_room_from_url(url)
                if chat_id:
                    rooms.add(("matrix", chat_id))
    return rooms


def fetch_rooms(url: str) -> set[Room]:
    import httpx

    resp = httpx.get(url, headers={"Accept": "application/ld+json"}, timeout=FETCH_TIMEOUT_S,
                     follow_redirects=True)
    resp.raise_for_status()
    return rooms_from_jsonld(resp.json())


def resolve_alias(homeserver: str, alias: str) -> Optional[str]:
    """Room id of a Matrix alias, from the client-server directory API (no auth needed). Raises on failure."""
    import httpx

    url = homeserver.rstrip("/") + "/_matrix/client/v3/directory/room/" + quote(alias, safe="")
    resp = httpx.get(url, timeout=FETCH_TIMEOUT_S, follow_redirects=True)
    resp.raise_for_status()  # 404: the alias does not exist (M_NOT_FOUND)
    room_id = str(resp.json().get("room_id") or "")
    return room_id if room_id.startswith("!") else None


def _split(value) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        return value.replace(",", " ").split()
    return [str(v).strip() for v in value if str(v).strip()]


def _env_list(name: str) -> list[str]:
    return _split(os.environ.get(name, ""))


def document_urls(get_config: Callable[[str], object] = lambda _key: None) -> list[str]:
    """collectives (setting, else MOM_GATE_COLLECTIVES) + spaces (setting, else MOM_GATE_SPACES), de-duplicated.

    Both keys take the same kind of document: the parser reads collective.ttl and space.ttl alike.
    """
    urls = (_split(get_config("collectives")) or _env_list("MOM_GATE_COLLECTIVES")) + \
           (_split(get_config("spaces")) or _env_list("MOM_GATE_SPACES"))
    return list(dict.fromkeys(urls))


def _env_homeserver() -> str:
    return os.environ.get("MATRIX_HOMESERVER", "").strip()


class Gate:
    def __init__(self, collectives: Callable[[], Iterable[str]] = document_urls,
                 fetch: Callable[[str], set[Room]] = fetch_rooms, clock: Callable[[], float] = time.monotonic,
                 resolve: Callable[[str, str], Optional[str]] = resolve_alias,
                 homeserver: Callable[[], str] = _env_homeserver):
        self._collectives, self._fetch, self._clock = collectives, fetch, clock
        self._resolve, self._homeserver = resolve, homeserver
        self._cache: dict[str, tuple[float, set[Room]]] = {}
        self._aliases: dict[tuple[str, str], tuple[float, Optional[str]]] = {}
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

    def _room_id_of(self, alias: str) -> Optional[str]:
        """Cached alias -> room id; None when it cannot be resolved (fail closed, logged once per TTL)."""
        homeserver = str(self._homeserver() or "").strip()
        key, now = (homeserver, alias), self._clock()
        with self._lock:
            hit = self._aliases.get(key)
            if hit and hit[0] > now:
                return hit[1]
        room_id, ttl = None, TTL_S
        if not homeserver:
            log.warning("mom gate: cannot resolve %s: no Matrix homeserver (matrix_homeserver / MATRIX_HOMESERVER)",
                        alias)
            ttl = FAILURE_TTL_S
        else:
            try:
                room_id = self._resolve(homeserver, alias) or None
            except Exception as exc:  # 404, unreachable, bad JSON: the alias declares nothing for now
                log.warning("mom gate: cannot resolve %s on %s: %s", alias, homeserver, exc)
            if room_id is None:
                ttl = FAILURE_TTL_S
        with self._lock:
            self._aliases[key] = (now + ttl, room_id)
        return room_id

    def _declared_by_alias(self, chat_id: str, rooms: set[Room]) -> bool:
        for platform, declared in sorted(rooms):
            if platform == "matrix" and declared.startswith("#") and self._room_id_of(declared) == chat_id:
                return True
        return False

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
        if chat_id:
            rooms = self.declared_rooms()
            # By id first; aliases cost a network call, so only when the id is not declared as such.
            if (platform, chat_id) in rooms or (platform == "matrix" and self._declared_by_alias(chat_id, rooms)):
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


def configure(collectives: Callable[[], Iterable[str]], homeserver: Optional[Callable[[], str]] = None) -> None:
    """Point the shared gate at the plugin settings (called from register).

    The shared object is mutated, not replaced: commands.py bound it at import time.
    """
    gate._collectives = collectives
    if homeserver is not None:
        gate._homeserver = homeserver
