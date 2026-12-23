"""Build a model from a recorded description, and trace it step by step."""

from __future__ import annotations

import importlib

from mesa.experimental.scenarios import Scenario

from .trace import fingerprint


def load_class(path: str):
    """Load ``module:Class`` or ``module.Class``."""
    if ":" in path:
        module_name, class_name = path.split(":", 1)
    else:
        module_name, _, class_name = path.rpartition(".")
    if not module_name:
        raise ValueError(f"{path!r} needs a module, for example mesa.examples.basic.schelling.model:Schelling")
    module = importlib.import_module(module_name)
    return getattr(module, class_name)


def scenario_class_for(model_class) -> type[Scenario]:
    """Find the Scenario subclass a model's module defines."""
    module = importlib.import_module(model_class.__module__)
    candidates = [
        value
        for value in vars(module).values()
        if isinstance(value, type) and issubclass(value, Scenario) and value is not Scenario
    ]
    if len(candidates) != 1:
        raise LookupError(
            f"{model_class.__module__} defines {len(candidates)} Scenario classes; "
            "pass the scenario class explicitly"
        )
    return candidates[0]


def build_model(manifest: dict):
    """Rebuild the model a manifest describes."""
    model_class = load_class(manifest["model"]["path"])
    scenario_class = load_class(manifest["scenario"]["path"])
    scenario = scenario_class.from_dict(manifest["scenario"]["dict"])
    return model_class(scenario)


def trace(model, steps: int) -> list[dict]:
    """Step a model and record its state after every step.

    A model that stops itself ends the trace early: there is nothing to record
    after it stops, and stepping it again raises.
    """
    rows = []
    for step in range(1, steps + 1):
        if model.stopped:
            break
        model.step()
        state, agents = fingerprint(model)
        rows.append({"step": step, "time": model.time, "agents": agents, "state": state})
    return rows
