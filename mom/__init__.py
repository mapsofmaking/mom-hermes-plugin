"""Maps of Making plugin for Hermes: the `/mom` command (`!mom` on Matrix).

Deterministic and read-only: a command never reaches the model. The query
functions live in `core` so that later agent tools can share them
(mapsofmaking/maps_of_making#123).
"""
from .commands import ARGS_HINT, DESCRIPTION, handle


def register(ctx):
    ctx.register_command("mom", handle, description=DESCRIPTION, args_hint=ARGS_HINT)
