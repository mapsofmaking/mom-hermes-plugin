"""The `/mom` command: parse the verb, call core, answer in Bernard's voice."""
from __future__ import annotations

import asyncio
import difflib

from . import core
from .gate import gate
from .voice import say

DESCRIPTION = "Maps of Making: look up spaces and networks"
ARGS_HINT = "<verb> [args]"

# verb -> (args shape, one-line description). Single source for dispatch, help and suggestions.
VERBS = {
    "find": ("{tag|open|closed} {city}", "Confirmed spaces by specialty and city, or open/closed right now"),
    "network": ("{name}", "Confirmed spaces in a network"),
    "help": ("[verb]", "List what I do"),
}


def _format(spaces: list[dict]) -> str:
    lines = []
    for s in spaces:
        city = f" — {s['city']}" if s["city"] else ""
        web = f" ({s['website']})" if s["website"] else ""
        lines.append(f"• {s['name']}{city}{web}")
    return "\n".join(lines)


def _with_notes(text: str, count: int, limit: int, seeded: int) -> str:
    if count >= limit:
        text += "\n" + say("result_cap_note", n=limit)
    if seeded:
        text += "\n" + say("seeded_note", count=seeded)
    return text


def help_text(verb: str = "") -> str:
    if verb in VERBS:
        shape, description = VERBS[verb]
        return f"`!mom {verb} {shape}` — {description}"
    lines = [f"• `!mom {v} {shape}` — {d}" for v, (shape, d) in VERBS.items()]
    return "\n".join([say("help_header"), "", *lines])


def _usage(verb: str) -> str:
    return say("usage", verb=verb, args=VERBS[verb][0])


async def _find(rest: str) -> str:
    parts = rest.split(maxsplit=1)
    if len(parts) < 2:
        return _usage("find")
    tag, city = parts[0], parts[1].strip()
    if tag.lower() in ("open", "closed"):
        spaces = await core.find_open(tag.lower() == "open", city)
        if not spaces:
            return say("find_open_empty", city=city)
        return _with_notes(say("find_open_results", count=len(spaces), city=city, list=_format(spaces)),
                           len(spaces), core.FIND_LIMIT, 0)
    spaces, seeded = await core.find_spaces(tag, city)
    if not spaces:
        return _with_notes(say("find_empty", tag=tag, city=city), 0, core.FIND_LIMIT, seeded)
    return _with_notes(say("find_results", count=len(spaces), tag=tag, city=city, list=_format(spaces)),
                       len(spaces), core.FIND_LIMIT, seeded)


async def _network(rest: str) -> str:
    name = rest.strip()
    if not name:
        return _usage("network")
    spaces, seeded = await core.network_spaces(name)
    if not spaces:
        return _with_notes(say("network_empty", network=name), 0, core.NETWORK_LIMIT, seeded)
    return _with_notes(say("network_results", network=name, count=len(spaces), list=_format(spaces)),
                       len(spaces), core.NETWORK_LIMIT, seeded)


def refusal(platform, room) -> str:
    platform = str(getattr(platform, "value", platform) or "")
    return say("room_not_declared", platform=platform, room=room or "?")


async def handle(raw_args: str, source=None, **_context) -> str:
    """Entry point Hermes calls for `/mom ...` (and `!mom ...` on Matrix).

    `source` is the Hermes SessionSource of the message; Hermes passes it because it is declared.
    """
    decision = await asyncio.to_thread(gate.check_source, source)
    if not decision.allowed:
        return refusal(getattr(source, "platform", ""), getattr(source, "chat_id", ""))
    text = (raw_args or "").strip()
    if not text:
        return help_text()
    verb, _, rest = text.partition(" ")
    verb = verb.lower()
    try:
        if verb == "help":
            return help_text(rest.strip().lower())
        if verb == "find":
            return await _find(rest)
        if verb == "network":
            return await _network(rest)
    except core.QueryFailed:
        return say("query_failed")
    reply = say("unknown_command", verb=verb)
    close = difflib.get_close_matches(verb, VERBS, n=1, cutoff=0.6)
    if close:
        return reply + " " + say("did_you_mean", suggestion=close[0])
    return reply + "\n\n" + help_text()
