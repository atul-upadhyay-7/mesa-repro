"""The demo: record two runs, then try to replay them."""

from __future__ import annotations

import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import mesa

from .manifest import capture, environment, verify

WOLF_SHEEP = "mesa.examples.advanced.wolf_sheep.model:WolfSheep"
SCHELLING = "mesa.examples.basic.schelling.model:Schelling"

AGENTS = Path(mesa.__file__).resolve().parent / "examples/advanced/wolf_sheep/agents.py"
OLD_LINE = "self.model.schedule_event(self.regrow, after=self.grass_regrowth_time)"
NEW_LINE = "self.model.schedule_event(self.regrow, after=self.grass_regrowth_time + 1)"


@contextmanager
def patched(path: Path, old: str, new: str):
    """Change one line of a source file for the duration of the block."""
    original = path.read_text(encoding="utf-8")
    if old not in original:
        raise RuntimeError(f"the line to patch is not in {path}")
    path.write_text(original.replace(old, new, 1), encoding="utf-8")
    try:
        yield
    finally:
        path.write_text(original, encoding="utf-8")


def _heading(number: int, total: int, text: str) -> None:
    print()
    print(f"[{number}/{total}] {text}")


def run_demo(out_dir: Path) -> int:
    env = environment()
    print("mesa-repro demo: record a run, then check that it replays.")
    print(f"mesa {env['mesa']} ({env['mesa_git'] or 'no git'}), python {env['python']}, "
          f"numpy {env['numpy']}")

    wolf_dir = out_dir / "wolf-sheep-42"
    schelling_dir = out_dir / "schelling-42"

    _heading(1, 6, "record wolf-sheep, 100 steps, seed 42")
    capture(model_path=WOLF_SHEEP, scenario_path=None, rng=42, parameters={},
            steps=100, out_dir=wolf_dir)
    print(f"      wrote {wolf_dir}/run.json and trace.csv")

    _heading(2, 6, "replay it unchanged")
    same = verify(wolf_dir)

    _heading(3, 6, "replay it with one parameter changed (initial_sheep 100 -> 80)")
    changed = verify(wolf_dir, set_values={"initial_sheep": 80},
                     label="initial_sheep=80 instead of 100")

    _heading(4, 6, "replay it with a different seed (42 -> 7)")
    reseeded = verify(wolf_dir, rng=7, label="seed 7 instead of 42")

    _heading(5, 6, "replay after a one line change to the model, then put the line back")
    package_root = Path(__file__).resolve().parent.parent
    env = dict(os.environ, PYTHONPATH=str(package_root))
    with patched(AGENTS, OLD_LINE, NEW_LINE):
        completed = subprocess.run(
            [sys.executable, "-m", "mesa_repro", "verify", str(wolf_dir),
             "--label", "grass regrows one step later"],
            cwd=package_root, env=env, text=True, capture_output=True,
        )
        print(completed.stdout, end="")
        if completed.stderr:
            print(completed.stderr, end="")
        edited = completed.returncode == 1
    restored = verify(wolf_dir, label="the line is back")

    _heading(6, 6, "record a model that stops itself (schelling, 100 steps asked for)")
    capture(model_path=SCHELLING, scenario_path=None, rng=42, parameters={},
            steps=100, out_dir=schelling_dir)
    print(f"      wrote {schelling_dir}/run.json and trace.csv")
    schelling = verify(schelling_dir)

    print()
    print("summary")
    print(f"  unchanged replays that matched: {sum([same, schelling, restored])} of 3")
    print(f"  changed runs that were caught:  {sum([not changed, not reseeded, edited])} of 3")
    all_matched = same and schelling and restored
    all_caught = (not changed) and (not reseeded) and edited
    return 0 if all_matched and all_caught else 1
