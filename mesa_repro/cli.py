"""Command line entry point."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .manifest import capture, verify


def _values(pairs: list[str]) -> dict:
    """Turn key=value arguments into a dict, reading numbers as JSON."""
    out = {}
    for pair in pairs or []:
        if "=" not in pair:
            raise SystemExit(f"expected key=value, got {pair!r}")
        key, _, raw = pair.partition("=")
        try:
            out[key] = json.loads(raw)
        except json.JSONDecodeError:
            out[key] = raw
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="mesa_repro",
        description="Record a Mesa run and check that it still replays.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    cap = sub.add_parser("capture", help="run a model and write a run manifest")
    cap.add_argument("--model", required=True, help="module:Class of the model")
    cap.add_argument("--scenario", help="module:Class of the scenario; found automatically when omitted")
    cap.add_argument("--rng", help="seed for the scenario, as a JSON value")
    cap.add_argument("--set", dest="set_values", action="append", metavar="KEY=VALUE",
                     help="scenario parameter; repeat for more")
    cap.add_argument("--steps", type=int, required=True)
    cap.add_argument("--out", required=True, help="directory to write the run to")
    cap.add_argument("--quiet", action="store_true")

    ver = sub.add_parser("verify", help="replay a recorded run and compare")
    ver.add_argument("run", help="directory written by capture")
    ver.add_argument("--set", dest="set_values", action="append", metavar="KEY=VALUE",
                     help="change a parameter before replaying")
    ver.add_argument("--rng", help="replay with a different seed")
    ver.add_argument("--steps", type=int, help="replay fewer steps")
    ver.add_argument("--label", help="one line saying why this replay was run")

    rep = sub.add_parser("report", help="verify several runs and print a table")
    rep.add_argument("runs", nargs="+")

    demo = sub.add_parser("demo", help="capture two models and replay them")
    demo.add_argument("--out", default="runs")

    args = parser.parse_args(argv)

    if args.command == "capture":
        rng = None if args.rng is None else json.loads(args.rng)
        manifest = capture(
            model_path=args.model,
            scenario_path=args.scenario,
            rng=rng,
            parameters=_values(args.set_values),
            steps=args.steps,
            out_dir=Path(args.out),
        )
        if not args.quiet:
            print(f"wrote {args.out}: {manifest['trace']['rows']} steps of "
                  f"{manifest['model']['path'].split(':')[-1]}, "
                  f"mesa {manifest['environment']['mesa']} "
                  f"({manifest['environment']['mesa_git'] or 'no git'})")
        return 0

    if args.command == "verify":
        try:
            ok = verify(
                Path(args.run),
                set_values=_values(args.set_values),
                rng=None if args.rng is None else json.loads(args.rng),
                steps=args.steps,
                label=args.label,
            )
        except OSError as error:
            raise SystemExit(f"cannot read {args.run}: {error.strerror}") from error
        return 0 if ok else 1

    if args.command == "report":
        failures = 0
        for run in args.runs:
            try:
                ok = verify(Path(run))
            except (OSError, ValueError, KeyError) as error:
                print(f"{run:30s} ERROR {error}")
                failures += 1
                continue
            failures += 0 if ok else 1
            print()
        return 0 if failures == 0 else 1

    from .demo import run_demo

    return run_demo(Path(args.out))
