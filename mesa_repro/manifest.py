"""Write, read and check a run manifest."""

from __future__ import annotations

import hashlib
import importlib
import json
import platform
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

import mesa

from .run import build_model, load_class, scenario_class_for, trace

FORMAT = "mesa-repro/1"
MANIFEST = "run.json"
TRACE = "trace.csv"
COLUMNS = ("step", "time", "agents", "state")


def _json_native(value):
    """Convert numpy scalars and arrays to plain JSON values."""
    if isinstance(value, dict):
        return {key: _json_native(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_native(item) for item in value]
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    return value


def _mesa_git() -> str | None:
    """The commit of the checkout mesa is imported from, when there is one."""
    root = Path(mesa.__file__).resolve().parent.parent
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None if out.returncode == 0 else None


def environment() -> dict:
    """What the run was produced with."""
    return {
        "mesa": mesa.__version__,
        "mesa_git": _mesa_git(),
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "platform": platform.platform(),
    }


def _source_digest(module_name: str) -> dict:
    """Hash the files a class is built from, so a changed model shows up.

    A model usually lives in a package: model.py, agents.py, and so on. All of
    them are hashed, because a change in any of them can change the run.
    """
    module = importlib.import_module(module_name)
    path = Path(module.__file__).resolve()
    root = path.parent
    files = sorted(root.rglob("*.py")) if (root / "__init__.py").exists() else [path]
    digest = hashlib.sha256()
    for file in files:
        digest.update(file.name.encode())
        digest.update(file.read_bytes())
    return {"root": str(root), "files": len(files), "sha256": digest.hexdigest()[:16]}


def _trace_digest(rows: list[dict]) -> str:
    digest = hashlib.sha256()
    for row in rows:
        digest.update(f"{row['step']},{float(row['time'])!r},{row['agents']},{row['state']}\n".encode())
    return digest.hexdigest()


def _write_trace(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        handle.write(",".join(COLUMNS) + "\n")
        for row in rows:
            handle.write(f"{row['step']},{row['time']!r},{row['agents']},{row['state']}\n")


def read_trace(path: Path) -> list[dict]:
    """Read a trace file back."""
    rows = []
    with path.open(encoding="utf-8") as handle:
        next(handle)
        for line in handle:
            step, time, agents, state = line.rstrip("\n").split(",")
            rows.append({"step": int(step), "time": float(time), "agents": int(agents), "state": state})
    return rows


def check_parameters(scenario_class, parameters: dict, where: str = "") -> None:
    """Refuse a parameter the scenario does not have.

    A scenario accepts any keyword, so a misspelled name would be stored and
    then ignored on the way back in: the replay would report a match for a
    change that was never applied.
    """
    try:
        known = set(scenario_class().to_dict()["parameters"])
    except Exception:  # noqa: BLE001 - a scenario that needs arguments cannot be checked
        return
    unknown = sorted(set(parameters) - known)
    if unknown:
        raise SystemExit(
            f"{', '.join(unknown)} is not a parameter of {scenario_class.__name__}{where}; "
            f"it takes {', '.join(sorted(known))}"
        )


def capture(
    *,
    model_path: str,
    scenario_path: str | None,
    rng,
    parameters: dict,
    steps: int,
    out_dir: Path,
) -> dict:
    """Run a model and write everything needed to run it again."""
    model_class = load_class(model_path)
    scenario_class = load_class(scenario_path) if scenario_path else scenario_class_for(model_class)
    check_parameters(scenario_class, parameters)
    scenario = scenario_class(rng=rng, **parameters)
    model = model_class(scenario)

    rows = trace(model, steps)

    manifest = {
        "format": FORMAT,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "model": {
            "path": f"{model_class.__module__}:{model_class.__name__}",
        },
        "scenario": {
            "path": f"{scenario_class.__module__}:{scenario_class.__name__}",
            "dict": _json_native(scenario.to_dict()),
        },
        "source": {
            "model": _source_digest(model_class.__module__),
            "scenario": _source_digest(scenario_class.__module__),
        },
        "run": {
            "steps": steps,
            "step_method": "Model.step",
            "stopped_early": len(rows) < steps,
        },
        "trace": {"file": TRACE, "rows": len(rows), "sha256": _trace_digest(rows)},
        "environment": environment(),
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    _write_trace(out_dir / TRACE, rows)
    (out_dir / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def load(out_dir: Path) -> tuple[dict, list[dict]]:
    """Read a captured run."""
    manifest = json.loads((out_dir / MANIFEST).read_text(encoding="utf-8"))
    if manifest.get("format") != FORMAT:
        raise ValueError(f"{out_dir} is not a {FORMAT} run (found {manifest.get('format')!r})")
    return manifest, read_trace(out_dir / manifest["trace"]["file"])


def scenario_overrides(manifest: dict, set_values: dict, rng) -> dict:
    """Return a copy of the manifest's scenario with changes applied."""
    scenario = json.loads(json.dumps(manifest["scenario"]["dict"]))
    known = set(scenario["parameters"])
    unknown = sorted(set(set_values) - known)
    if unknown:
        raise SystemExit(
            f"{', '.join(unknown)} is not a parameter of "
            f"{manifest['scenario']['path'].split(':')[-1]}, which was recorded with "
            f"{', '.join(sorted(known))}"
        )
    scenario["parameters"].update(set_values)
    if rng is not None:
        scenario_class = load_class(manifest["scenario"]["path"])
        scenario["rng"] = _json_native(scenario_class(rng=rng).to_dict()["rng"])
    return scenario


def compare(recorded: list[dict], fresh: list[dict]) -> dict:
    """Compare two traces, row by row."""
    common = min(len(recorded), len(fresh))
    for index in range(common):
        old, new = recorded[index], fresh[index]
        for column in ("time", "agents", "state"):
            if old[column] != new[column]:
                return {
                    "match": False,
                    "step": old["step"],
                    "column": column,
                    "recorded": old[column],
                    "fresh": new[column],
                    "identical_steps": index,
                }
    if len(recorded) != len(fresh):
        return {
            "match": False,
            "step": common + 1,
            "column": "rows",
            "recorded": len(recorded),
            "fresh": len(fresh),
            "identical_steps": common,
        }
    return {"match": True, "identical_steps": common}


def verify(
    out_dir: Path,
    *,
    set_values: dict | None = None,
    rng=None,
    steps: int | None = None,
    label: str | None = None,
) -> bool:
    """Run a captured run again and report whether it still matches."""
    manifest, recorded = load(out_dir)
    recorded_digest = _trace_digest(recorded)
    if recorded_digest != manifest["trace"]["sha256"]:
        print(f"warning  {out_dir / manifest['trace']['file']} does not match the hash in run.json")
    scenario = scenario_overrides(manifest, set_values or {}, rng)

    replay = {
        "model": manifest["model"],
        "scenario": {"path": manifest["scenario"]["path"], "dict": scenario},
    }
    model = build_model(replay)
    run_steps = steps if steps is not None else manifest["run"]["steps"]
    fresh = trace(model, run_steps)
    result = compare(recorded[:run_steps], fresh)

    now = environment()
    then = manifest["environment"]

    print(f"run      {manifest['model']['path'].split(':')[-1]} "
          f"({manifest['scenario']['path'].split(':')[-1]}), {run_steps} steps requested")
    if label:
        print(f"replay   {label}")
    print(f"recorded {manifest['created_at']} on mesa {then['mesa']} ({then['mesa_git'] or 'no git'}), "
          f"python {then['python']}, numpy {then['numpy']}")
    print(f"now      mesa {now['mesa']} ({now['mesa_git'] or 'no git'}), "
          f"python {now['python']}, numpy {now['numpy']}")

    source_then = manifest.get("source", {})
    for role in ("model", "scenario"):
        before = source_then.get(role)
        if not before:
            continue
        try:
            now_source = _source_digest(load_class(manifest[role]["path"]).__module__)
        except (ImportError, AttributeError, OSError):
            continue
        if now_source["sha256"] != before["sha256"]:
            print(f"warning  the {role} source changed since this run was recorded "
                  f"({before['sha256']} -> {now_source['sha256']})")

    if result["match"]:
        note = " (the model stopped itself)" if manifest["run"]["stopped_early"] else ""
        print(f"result   MATCH: {result['identical_steps']} of {result['identical_steps']} "
              f"steps identical{note}")
        return True

    if result["column"] == "rows":
        print(f"result   DIFFERS: {result['recorded']} steps recorded, {result['fresh']} replayed")
        return False

    print(f"result   DIFFERS at step {result['step']} (time {fresh[result['step'] - 1]['time']}), "
          f"column {result['column']}: recorded {result['recorded']} replayed {result['fresh']}")
    if result["identical_steps"]:
        print(f"         steps 1 to {result['identical_steps']} were identical")
    else:
        print("         the first step already differs")
    return False
