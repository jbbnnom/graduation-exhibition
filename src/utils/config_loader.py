"""Config loading helpers that prefer JSON and optionally support YAML."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any


def load_config(path: str | Path) -> dict[str, Any]:
    """Load JSON or YAML config from disk."""
    source = Path(path)
    suffix = source.suffix.lower()
    if suffix == ".json":
        return json.loads(source.read_text(encoding="utf-8"))

    if suffix in {".yaml", ".yml"}:
        try:
            import yaml  # type: ignore
        except ImportError as exc:  # pragma: no cover - depends on local environment
            raise RuntimeError(
                "YAML config requested but PyYAML is not installed. "
                "Use the provided JSON configs or install PyYAML."
            ) from exc
        return yaml.safe_load(source.read_text(encoding="utf-8"))

    raise ValueError(f"Unsupported config format: {source}")


def resolve_signal_config(
    config: dict[str, Any],
    profile_name: str | None = None,
    control_mode: str = "rl",
) -> dict[str, Any]:
    """Return a concrete signal config for one traffic-level profile.

    The repository keeps a top-level congested profile for backward
    compatibility, while the document-based traffic-level study uses the
    profiles map. This helper merges a selected profile onto the shared phase
    definitions so scripts can keep consuming a plain ``phases`` list.
    """
    if control_mode not in {"rl", "fixed", "actuated"}:
        raise ValueError("control_mode must be one of: rl, fixed, actuated")

    profiles = config.get("profiles") or {}
    selected_profile = profile_name or config.get("default_profile")
    if not profiles or selected_profile is None:
        return deepcopy(config)
    if selected_profile not in profiles:
        raise ValueError(f"Unknown signal profile: {selected_profile}")

    resolved = deepcopy(config)
    profile = deepcopy(profiles[selected_profile])
    phase_overrides = {
        str(phase["name"]): phase
        for phase in profile.get("phases", [])
    }

    resolved["active_profile"] = selected_profile
    resolved["yellow_time"] = profile.get("yellow_time", config.get("yellow_time", 4))
    resolved["all_red_time"] = profile.get("all_red_time", config.get("all_red_time", 1))
    if "fixed_cycle_sec" in profile:
        resolved["fixed_cycle_sec"] = profile["fixed_cycle_sec"]

    resolved_phases = []
    for base_phase in config["phases"]:
        phase = deepcopy(base_phase)
        override = phase_overrides.get(str(phase["name"]), {})
        phase.update(override)
        if control_mode == "actuated":
            phase["base_green"] = phase.get("actuated_default_green", phase["base_green"])
            phase["min_green"] = phase.get("actuated_min_green", phase["min_green"])
            phase["max_green"] = phase.get("actuated_max_green", phase["max_green"])
        resolved_phases.append(phase)

    resolved["phases"] = resolved_phases
    return resolved


def resolve_signal_profile_for_sumocfg(
    sumocfg_path: str | Path,
    scenario_config: dict[str, Any],
) -> str | None:
    """Infer the signal profile assigned to a SUMO config's scenario name."""
    stem = Path(sumocfg_path).stem
    for suffix in ("_fixed_time", "_full_actuated"):
        if stem.endswith(suffix):
            stem = stem[: -len(suffix)]
            break

    for scenario in scenario_config.get("scenarios", []):
        if scenario.get("name") == stem:
            return scenario.get("signal_profile")
    return None
