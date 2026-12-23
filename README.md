# mesa-repro

A prototype that records a Mesa run so it can be run again, and checks that the
second run gives the same answer.

Built against mesa main `ab5911d`, Python 3.12, NumPy 2.5.5. This is a
prototype: nothing here is proposed to the project yet.

## The problem

When a Mesa run ends, what is left is a table. This is a recorder's output from
a five agent model:

```
 time  total
  0.0      0
  1.0      5
  2.0      9
  3.0     18
```

Nothing in that table says which seed, which parameters, which Mesa version, or
which model code produced it. Hand it to a reviewer and there is no way back to
the run.

Pickling the model does not solve it. On main, of the eleven models that
`mesa.examples` exports, eight build with their default scenario, three survive
a pickle round trip after three steps and five fail. Four fail because the
model's own data collector holds lambdas defined in `__init__`:

```
Schelling        AttributeError: Can't get local object 'Schelling.__init__.<locals>.<lambda>'
WolfSheep        AttributeError: Can't get local object 'WolfSheep.__init__.<locals>.<lambda>'
PdGrid           AttributeError: Can't get local object 'PdGrid.__init__.<locals>.<lambda>'
SugarscapeG1mt   AttributeError: Can't get local object 'SugarscapeG1mt.__init__.<locals>.<lambda>'
```

The fifth, TransitSystem, fails on a local function that a component keeps in
its state (`ContinuousState._get_state.<locals>.compute_rate`).

A pickle is not the only way to keep a run, though. A run can be rebuilt from
its inputs, and Mesa 4 already has the pieces: `Scenario.to_dict()` writes the
parameters and the exact state of the random generator, and
`Scenario.from_dict()` builds the scenario back. What was missing is something
that uses them to record a run and to check the record later.

## What it does

`capture` runs a model and writes two files:

- `run.json`: the model class, the scenario as `Scenario.to_dict()` writes it,
  the number of steps, a hash of every source file of the model's package, the
  Mesa, Python and NumPy versions, and a hash of the trace.
- `trace.csv`: one row per step with the time, the number of agents, and a hash
  of the full agent state. The hash covers every agent's id, position, cell and
  scalar attributes, so two runs that match at every row are the same run.

`verify` reads `run.json`, builds the model again, runs it, and compares the two
traces row by row. It reports MATCH, or the first step that differs, the column
that differs, and the values on each side. It also warns when the model's source
files have changed since the run was recorded.

`report` runs `verify` over several directories and prints one result each.

## Run it

```
python -m venv .venv && . .venv/bin/activate
pip install -e "/path/to/mesa[network]"
pip install -e /path/to/mesa-repro
python -m mesa_repro demo
```

The demo records two models and replays them six times. This is the real output
on main `ab5911d`:

```
mesa-repro demo: record a run, then check that it replays.
mesa 4.0.0a3.dev (ab5911d), python 3.12.16, numpy 2.5.5

[1/6] record wolf-sheep, 100 steps, seed 42
      wrote runs/wolf-sheep-42/run.json and trace.csv

[2/6] replay it unchanged
run      WolfSheep (WolfSheepScenario), 100 steps requested
recorded 2026-12-23T09:23:02+05:30 on mesa 4.0.0a3.dev (ab5911d), python 3.12.16, numpy 2.5.5
now      mesa 4.0.0a3.dev (ab5911d), python 3.12.16, numpy 2.5.5
result   MATCH: 100 of 100 steps identical

[3/6] replay it with one parameter changed (initial_sheep 100 -> 80)
run      WolfSheep (WolfSheepScenario), 100 steps requested
replay   initial_sheep=80 instead of 100
recorded 2026-12-23T09:23:02+05:30 on mesa 4.0.0a3.dev (ab5911d), python 3.12.16, numpy 2.5.5
now      mesa 4.0.0a3.dev (ab5911d), python 3.12.16, numpy 2.5.5
result   DIFFERS at step 1 (time 1.0), column agents: recorded 542 replayed 526
         the first step already differs

[4/6] replay it with a different seed (42 -> 7)
run      WolfSheep (WolfSheepScenario), 100 steps requested
replay   seed 7 instead of 42
recorded 2026-12-23T09:23:02+05:30 on mesa 4.0.0a3.dev (ab5911d), python 3.12.16, numpy 2.5.5
now      mesa 4.0.0a3.dev (ab5911d), python 3.12.16, numpy 2.5.5
result   DIFFERS at step 1 (time 1.0), column agents: recorded 542 replayed 543
         the first step already differs

[5/6] replay after a one line change to the model, then put the line back
run      WolfSheep (WolfSheepScenario), 100 steps requested
replay   grass regrows one step later
recorded 2026-12-23T09:23:02+05:30 on mesa 4.0.0a3.dev (ab5911d), python 3.12.16, numpy 2.5.5
now      mesa 4.0.0a3.dev (ab5911d), python 3.12.16, numpy 2.5.5
warning  the model source changed since this run was recorded (f94c6600bd969c06 -> 884d2f24a8b00152)
warning  the scenario source changed since this run was recorded (f94c6600bd969c06 -> 884d2f24a8b00152)
result   DIFFERS at step 31 (time 31.0), column state: recorded c0475e4e1fd33383a8286166a0bf0b67 replayed a0103041eaafc81a584824f946463f34
         steps 1 to 30 were identical
run      WolfSheep (WolfSheepScenario), 100 steps requested
replay   the line is back
recorded 2026-12-23T09:23:02+05:30 on mesa 4.0.0a3.dev (ab5911d), python 3.12.16, numpy 2.5.5
now      mesa 4.0.0a3.dev (ab5911d), python 3.12.16, numpy 2.5.5
result   MATCH: 100 of 100 steps identical

[6/6] record a model that stops itself (schelling, 100 steps asked for)
      wrote runs/schelling-42/run.json and trace.csv
run      Schelling (SchellingScenario), 100 steps requested
recorded 2026-12-23T09:23:06+05:30 on mesa 4.0.0a3.dev (ab5911d), python 3.12.16, numpy 2.5.5
now      mesa 4.0.0a3.dev (ab5911d), python 3.12.16, numpy 2.5.5
result   MATCH: 16 of 16 steps identical (the model stopped itself)

summary
  unchanged replays that matched: 3 of 3
  changed runs that were caught:  3 of 3
```

## Commands

```
python -m mesa_repro capture --model module:ModelClass --steps 100 --rng 42 --out runs/name
python -m mesa_repro verify runs/name
python -m mesa_repro verify runs/name --set initial_sheep=80   # replay with a change
python -m mesa_repro verify runs/name --rng 7                  # replay with another seed
python -m mesa_repro report runs/*                             # verify several runs
```

The same commands work on a model of your own, as long as it takes one
`Scenario` argument. `examples/random_walk.py` is a small one:

```
python -m mesa_repro capture --model examples.random_walk:WalkModel --steps 50 --rng 3 --out runs/walk-3
python -m mesa_repro verify runs/walk-3
```

The scenario class is found from the model's module when `--scenario` is left
out. `--set` takes a scenario parameter and a JSON value.

## What the demo catches

1. An unchanged replay matches, 100 of 100 steps.
2. Changing `initial_sheep` from 100 to 80 is caught at step 1.
3. Changing the seed from 42 to 7 is caught at step 1.
4. Moving one line in `wolf_sheep/agents.py`, so grass regrows one step later,
   is caught at step 31 after 30 identical steps, and the source warning names
   the changed package. Putting the line back gives a match again.
5. A model that stops itself, Schelling after 16 steps, records what it ran and
   replays it, rather than failing on step 17.

The fourth case is the one that matters for review: a change in behaviour shows
up as the first step where the run diverges, not as a difference of opinion.

## Limits

- The model has to take a single `Scenario` argument, which is the Mesa 4
  pattern. Models on the old `Model(seed=...)` signature cannot be rebuilt from
  a manifest yet, so a run recorded before that migration cannot be replayed.
- The trace covers model level state. Custom recorder tables are not compared
  yet.
- A capture is only as reproducible as the model. A model that draws from the
  module level `random` or `numpy.random` instead of `model.rng` will not replay,
  and the tool reports the difference without knowing why.
- Verification runs on one environment at a time. The manifest records the Mesa
  version and the source hashes, so a replay on another version reports both,
  but there are no stored reference runs for released versions yet.

## Where this would go

Four pieces, each with something runnable at the end:

1. Provenance written by the recorders themselves, so every table carries the
   run that produced it, instead of a sidecar file.
2. Reference runs for the examples in the repository, checked in CI, so a pull
   request that changes seeded results says so in its own check.
3. Replay across Mesa versions, with a divergence report that names the first
   step and the part of Mesa that moved it.
4. Rebuilding models that use their own recorders or extra constructor
   arguments, so the manifest covers models that are not written in the example
   style.

## Files

```
mesa_repro/trace.py      a stable hash of a model's state
mesa_repro/run.py        build a model from a manifest, trace it step by step
mesa_repro/manifest.py   capture, read, compare and verify
mesa_repro/cli.py        capture, verify, report
mesa_repro/demo.py       the six step demo
examples/random_walk.py  a small model with its own scenario
```
