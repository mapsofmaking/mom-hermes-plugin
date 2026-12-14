"""Bernard's replies for the commands. Register: dry, terse, no exclamation marks.

Taken from the old harness (harness/bernard_voice.yaml in maps_of_making).
"""

LINES = {
    "query_failed": "Couldn't reach the directory right now — try again in a moment.",
    "find_results": "Found {count} confirmed space(s) matching '{tag}' in {city}:\n{list}",
    "find_empty": "No confirmed spaces match '{tag}' in {city}.",
    "find_open_results": "Found {count} confirmed space(s) open right now in {city}:\n{list}",
    "find_open_empty": "No confirmed spaces are reporting open right now in {city}.",
    "network_results": "**{network}** — {count} confirmed member(s):\n{list}",
    "network_empty": "No confirmed spaces list '{network}' as a network. Check the exact name.",
    "seeded_note": "{count} seeded space(s) also match — they haven't registered an endpoint yet.",
    "result_cap_note": "Showing first {n} — narrow it down with a tag and a city.",
    "help_header": "Here's what I do.",
    "unknown_command": "I don't know `{verb}`.",
    "did_you_mean": "Did you mean `!mom {suggestion}`?",
    "usage": "Usage: `!mom {verb} {args}`",
    "room_not_declared": (
        "I only work in declared rooms, and this one isn't. "
        "Declare it on the space's card in mom-home (\"Matrix room\" field; an alias like "
        "`#yourspace:server` works), or in the collective's `collective.ttl`: "
        "`sc:chatRoom [ sc:platform \"{platform}\" ; sc:chatId \"{room}\" ]`."
    ),
}


def say(key: str, **kwargs) -> str:
    return LINES[key].format(**kwargs)
