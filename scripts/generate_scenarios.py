"""Generate the three SUMO scenarios from one shared intersection definition."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from copy import deepcopy
from xml.etree.ElementTree import Element, ElementTree, SubElement

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.utils.config_loader import load_config, resolve_signal_config


BASE_NET_NAME = "scenario1_high.net.xml"


def add_route_definitions(root: Element, movements: list[dict]) -> None:
    """Write shared route definitions."""
    for movement in movements:
        SubElement(
            root,
            "route",
            id=str(movement["route_id"]),
            edges=" ".join(movement["edges"]),
        )


def format_seconds(value: float | int | str) -> str:
    """Format SUMO duration values without noisy trailing zeroes."""
    numeric = float(value)
    if numeric.is_integer():
        return str(int(numeric))
    return f"{numeric:.3f}".rstrip("0").rstrip(".")


def static_net_name_for_profile(profile_name: str) -> str:
    """Return the generated static net name for one signal profile."""
    return f"scenario1_high_{profile_name}_static.net.xml"


def resolve_movements(config: dict, scenario: dict) -> list[dict]:
    """Return scenario movements with the requested volume profile applied."""
    movements = deepcopy(config["movements"])
    profile_name = scenario.get("volume_profile")
    if not profile_name:
        return movements

    volume_profiles = config.get("volume_profiles", {})
    if profile_name not in volume_profiles:
        raise ValueError(f"Unknown volume profile: {profile_name}")
    volumes = volume_profiles[profile_name].get("volumes", {})
    for movement in movements:
        movement_id = str(movement["id"])
        if movement_id in volumes:
            movement["vehsPerHour"] = volumes[movement_id]
    return movements


def write_static_net(
    source_net: Path,
    target_net: Path,
    signal_config: dict,
) -> None:
    """Create a static network copy with document-based phase durations."""
    tree = ElementTree()
    tree.parse(source_net)
    root = tree.getroot()

    tls_id = str(signal_config["tls_id"])
    tl_logic = None
    for candidate in root.findall("tlLogic"):
        if candidate.attrib.get("id") == tls_id:
            tl_logic = candidate
            break
    if tl_logic is None:
        raise ValueError(f"Could not find tlLogic id={tls_id!r} in {source_net}")

    phases = tl_logic.findall("phase")
    expected_count = len(signal_config["phases"]) * 3
    if len(phases) != expected_count:
        raise ValueError(
            f"Expected {expected_count} phase entries in {source_net}, found {len(phases)}"
        )

    tl_logic.set("type", "static")
    tl_logic.set("programID", f"{signal_config.get('active_profile', 'default')}_static")
    for param in list(tl_logic.findall("param")):
        tl_logic.remove(param)

    yellow_time = signal_config.get("yellow_time", 4)
    all_red_time = signal_config.get("all_red_time", 1)

    for index, phase_config in enumerate(signal_config["phases"]):
        green = phases[index * 3]
        yellow = phases[index * 3 + 1]
        all_red = phases[index * 3 + 2]

        expected_green = str(phase_config["green_state"])
        expected_yellow = str(phase_config["yellow_state"])
        if green.attrib.get("state") != expected_green:
            raise ValueError(
                f"Green state mismatch at phase {index}: "
                f"{green.attrib.get('state')} != {expected_green}"
            )
        if yellow.attrib.get("state") != expected_yellow:
            raise ValueError(
                f"Yellow state mismatch at phase {index}: "
                f"{yellow.attrib.get('state')} != {expected_yellow}"
            )

        green.set("duration", format_seconds(phase_config["base_green"]))
        yellow.set("duration", format_seconds(yellow_time))
        all_red.set("duration", format_seconds(all_red_time))
        for element in (green, yellow, all_red):
            element.attrib.pop("minDur", None)
            element.attrib.pop("maxDur", None)

    target_net.parent.mkdir(parents=True, exist_ok=True)
    tree.write(target_net, encoding="utf-8", xml_declaration=True)


def add_uniform_flow(
    root: Element,
    movement: dict,
    begin: int,
    end: int,
    vehs_per_hour: float,
    suffix: str = "",
) -> None:
    """Create one uniform flow entry."""
    SubElement(
        root,
        "flow",
        id=f"{movement['id']}{suffix}",
        type="car",
        route=str(movement["route_id"]),
        begin=str(begin),
        end=str(end),
        vehsPerHour=f"{vehs_per_hour:.6f}",
        departLane=str(movement["departLane"]),
        departSpeed="max",
    )


def add_probability_flow(
    root: Element,
    movement: dict,
    begin: int,
    end: int,
    probability: float,
    suffix: str = "",
) -> None:
    """Create one probability-based flow entry."""
    SubElement(
        root,
        "flow",
        id=f"{movement['id']}{suffix}",
        type="car",
        route=str(movement["route_id"]),
        begin=str(begin),
        end=str(end),
        probability=f"{probability:.9f}",
        departLane=str(movement["departLane"]),
        departSpeed="max",
    )


def add_clustered_flows(root: Element, movement: dict, interval_sec: int, end_sec: int) -> None:
    """Create platooned arrivals at fixed intervals."""
    vehicles_per_cluster = max(1, round(float(movement["vehsPerHour"]) * interval_sec / 3600.0))
    for cluster_index, begin in enumerate(range(0, end_sec, interval_sec)):
        SubElement(
            root,
            "flow",
            id=f"{movement['id']}_cluster_{cluster_index}",
            type="car",
            route=str(movement["route_id"]),
            begin=str(begin),
            end=str(min(begin + 1, end_sec)),
            number=str(vehicles_per_cluster),
            departLane=str(movement["departLane"]),
            departSpeed="max",
        )


def build_random_probability_scenario(root: Element, config: dict, movements: list[dict]) -> None:
    """Scenario 2-2: random arrivals with preserved hourly averages."""
    end_sec = int(config["simulation"]["end_sec"])
    for movement in movements:
        probability = float(movement["vehsPerHour"]) / 3600.0
        add_probability_flow(root, movement, 0, end_sec, probability)


def build_clustered_scenario(
    root: Element,
    config: dict,
    scenario: dict,
    movements: list[dict],
) -> None:
    """Scenario 3: mainline platoons with side-street random arrivals."""
    clustered = set(scenario["cluster_movements"])
    interval = int(scenario["cluster_interval_sec"])
    end_sec = int(config["simulation"]["end_sec"])
    for movement in movements:
        if movement["id"] in clustered:
            add_clustered_flows(root, movement, interval, end_sec)
        else:
            probability = float(movement["vehsPerHour"]) / 3600.0
            add_probability_flow(root, movement, 0, end_sec, probability)


def build_axis_swap_scenario(
    root: Element,
    config: dict,
    scenario: dict,
    movements: list[dict],
) -> None:
    """Scenario 4: demand axis swaps at a configured absolute SUMO time."""
    end_sec = int(config["simulation"]["end_sec"])
    swap_time = int(scenario["swap_time_sec"])
    movement_map = {movement["id"]: movement for movement in movements}
    paired_ids = {
        "eb_lt": "nb_lt",
        "eb_th": "nb_th",
        "eb_rt": "nb_rt",
        "wb_lt": "sb_lt",
        "wb_th": "sb_th",
        "wb_rt": "sb_rt",
        "nb_lt": "eb_lt",
        "nb_th": "eb_th",
        "nb_rt": "eb_rt",
        "sb_lt": "wb_lt",
        "sb_th": "wb_th",
        "sb_rt": "wb_rt"
    }

    for movement in movements:
        base_rate = float(movement["vehsPerHour"])
        swapped_rate = float(movement_map[paired_ids[movement["id"]]]["vehsPerHour"])
        add_uniform_flow(root, movement, 0, swap_time, base_rate, "_first")
        add_uniform_flow(root, movement, swap_time, end_sec, swapped_rate, "_second")


def build_modified_peak_scenario(
    root: Element,
    config: dict,
    scenario: dict,
    movements: list[dict],
) -> None:
    """Scenario 4: temporary east-west directional surge."""
    peak_begin = int(scenario["peak_begin_sec"])
    peak_end = int(scenario["peak_end_sec"])
    end_sec = int(config["simulation"]["end_sec"])
    ew_multiplier = float(scenario["peak_multiplier_mainline"])
    ns_multiplier = float(scenario["peak_multiplier_crossline"])

    for movement in movements:
        base_rate = float(movement["vehsPerHour"])
        multiplier = ew_multiplier if movement["id"][:2] in {"eb", "wb"} else ns_multiplier
        peak_rate = base_rate * multiplier
        add_uniform_flow(root, movement, 0, peak_begin, base_rate, "_base_1")
        add_uniform_flow(root, movement, peak_begin, peak_end, peak_rate, "_peak")
        add_uniform_flow(root, movement, peak_end, end_sec, base_rate, "_base_2")


def write_routes_file(target: Path, config: dict, scenario: dict) -> None:
    """Create one scenario-specific route file."""
    root = Element("routes")
    SubElement(root, "vType", **{key: str(value) for key, value in config["vtype"].items()})
    movements = resolve_movements(config, scenario)
    add_route_definitions(root, movements)

    pattern = str(scenario["pattern"])
    if pattern == "random_probability":
        build_random_probability_scenario(root, config, movements)
    elif pattern == "clustered_mainline":
        build_clustered_scenario(root, config, scenario, movements)
    elif pattern == "axis_swap":
        build_axis_swap_scenario(root, config, scenario, movements)
    elif pattern == "temporary_directional_peak":
        build_modified_peak_scenario(root, config, scenario, movements)
    else:
        raise ValueError(f"Unsupported scenario pattern: {pattern}")

    route_nodes = [child for child in root if child.tag == "route"]
    flow_nodes = [child for child in root if child.tag == "flow"]
    flow_nodes.sort(
        key=lambda elem: (
            float(elem.attrib.get("begin", 0.0)),
            float(elem.attrib.get("end", 0.0)),
            elem.attrib.get("id", ""),
        )
    )
    root[:] = [root[0], *route_nodes, *flow_nodes]

    target.parent.mkdir(parents=True, exist_ok=True)
    ElementTree(root).write(target, encoding="utf-8", xml_declaration=True)


def write_sumocfg_file(target: Path, route_name: str, config: dict, scenario: dict) -> None:
    """Create the matching SUMO config file."""
    simulation = config["simulation"]
    signal_profile = str(scenario.get("signal_profile", "congested"))
    net_name = static_net_name_for_profile(signal_profile)
    content = f"""<?xml version="1.0" encoding="UTF-8"?>
<configuration xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:noNamespaceSchemaLocation="http://sumo.dlr.de/xsd/sumoConfiguration.xsd">
    <input>
        <net-file value="net/{net_name}"/>
        <route-files value="routes/{route_name}"/>
    </input>

    <time>
        <begin value="{simulation['begin_sec']}"/>
        <end value="{simulation['end_sec']}"/>
        <step-length value="{simulation['step_length_sec']}"/>
    </time>

    <processing>
        <time-to-teleport value="-1"/>
    </processing>

    <report>
        <verbose value="true"/>
        <no-step-log value="true"/>
    </report>
</configuration>
"""
    target.write_text(content, encoding="utf-8")


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description="Generate the three project SUMO scenarios.")
    parser.add_argument(
        "--config",
        default=str(ROOT / "configs" / "scenario_definitions.json"),
    )
    parser.add_argument(
        "--output-dir",
        default=str(ROOT / "scenarios"),
    )
    parser.add_argument(
        "--signal-config",
        default=str(ROOT / "configs" / "signal_config.json"),
    )
    args = parser.parse_args()

    config = load_config(Path(args.config))
    signal_config = load_config(Path(args.signal_config))
    output_dir = Path(args.output_dir)
    source_net = output_dir / "net" / BASE_NET_NAME

    for profile_name in sorted(
        {
            str(scenario.get("signal_profile", signal_config.get("default_profile", "congested")))
            for scenario in config["scenarios"]
        }
    ):
        resolved_signal = resolve_signal_config(signal_config, profile_name, control_mode="fixed")
        target_net = output_dir / "net" / static_net_name_for_profile(profile_name)
        write_static_net(source_net, target_net, resolved_signal)
        print(f"generated={target_net}")

    for scenario in config["scenarios"]:
        name = str(scenario["name"])
        route_name = f"{name}.rou.xml"
        route_path = output_dir / "routes" / route_name
        sumocfg_path = output_dir / f"{name}.sumocfg"
        write_routes_file(route_path, config, scenario)
        write_sumocfg_file(sumocfg_path, route_name, config, scenario)
        print(f"generated={route_path}")
        print(f"generated={sumocfg_path}")


if __name__ == "__main__":
    main()
