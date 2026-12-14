from .commands import ARGS_HINT, DESCRIPTION, handle


def register(ctx):
    ctx.register_command("mom", handle, description=DESCRIPTION, args_hint=ARGS_HINT)
