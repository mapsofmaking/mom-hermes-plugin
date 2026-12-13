from . import gate
from .commands import ARGS_HINT, DESCRIPTION, handle, refusal


def pre_llm_call(platform: str = "", **_payload):
    """Free text follows the same room rule as commands: undeclared room, no model call."""
    room_platform, chat_id, chat_type = gate.session_room(platform)
    if gate.gate.check(room_platform, chat_id, chat_type).allowed:
        return None
    return {"action": "block", "message": refusal(room_platform, chat_id)}


def register(ctx):
    gate.configure(lambda: ctx.get_config("collectives", []) or gate._env_collectives())
    ctx.register_command("mom", handle, description=DESCRIPTION, args_hint=ARGS_HINT)
    ctx.register_hook("pre_llm_call", pre_llm_call)
