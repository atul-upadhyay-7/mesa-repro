"""A fingerprint of a model's state that stays the same across processes.

The fingerprint covers what a modeller would call "the state of the run":
which agents exist, where they are, and their scalar attributes. It leaves out
object identity, so two models built from the same seed and stepped the same
number of times give the same fingerprints, while two models that diverged do
not.
"""

from __future__ import annotations

import hashlib

_SCALARS = (bool, int, float, str, type(None))


def _text(value: object) -> str | None:
    """Return a stable text form for a value, or None if it has none.

    Only scalars and flat containers of scalars are compared. Anything else is
    skipped on purpose: a nested object would be compared by identity, and its
    repr carries a memory address, which differs between two identical runs.
    """
    if isinstance(value, _SCALARS):
        return repr(value)
    if isinstance(value, (tuple, list)) and all(isinstance(x, _SCALARS) for x in value):
        return repr(tuple(value))
    return None


def agent_line(agent) -> str:
    """Describe one agent as a line of text."""
    parts = [type(agent).__name__, f"id={agent.unique_id}"]

    pos = getattr(agent, "pos", None)
    pos_text = _text(pos)
    if pos_text is not None:
        parts.append(f"pos={pos_text}")

    cell = getattr(agent, "cell", None)
    coordinate = getattr(cell, "coordinate", None)
    coordinate_text = _text(coordinate)
    if coordinate_text is not None:
        parts.append(f"cell={coordinate_text}")

    for name in sorted(vars(agent)):
        if name.startswith("_") or name in {"pos", "cell"}:
            continue
        value_text = _text(vars(agent)[name])
        if value_text is not None:
            parts.append(f"{name}={value_text}")

    return "|".join(parts)


def fingerprint(model) -> tuple[str, int]:
    """Return (state hash, number of agents) for a model."""
    lines = sorted(agent_line(agent) for agent in model.agents)
    digest = hashlib.sha256()
    digest.update(f"time={model.time!r}\n".encode())
    digest.update(f"agents={len(lines)}\n".encode())
    for line in lines:
        digest.update(line.encode())
        digest.update(b"\n")
    return digest.hexdigest()[:32], len(lines)
