"""Generate fixed-time and full-actuated baseline SUMO configs.

The teammate-provided files are kept as references, but final comparison
baselines are generated from this repository's shared intersection, demand
scenarios, and signal constraints.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from xml.etree.ElementTree import Element, ElementTree, SubElement

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.generate_scenarios import (
    BASE_NET_NAME,
    format_seconds,
    static_net_name_for_profile,
    write_static_net,
)
from src.utils.config_loader import load_config, resolve_signal_config


def actuated_net_name_for_profile(profile_name: str) -> str:
    """Return the generated actuated net name for one signal profile."""
    return f"scenario1_high_{profile_name}_actuated.net.xml"


def remove_attrs(element, names: tuple[str, ...]) -> None:
    """Remove optional XML attributes when present."""
    for name in names:
        element.attrib.pop(name, None)


def write_actuated_net(
    source_net: Path,
    target_net: Path,
    signal_config: dict,
) -> None:
    """Create an actuated copy of the shared network."""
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

    tl_logic.set("type", "actuated")
    tl_logic.set("programID", "full_actuated")
    for param in list(tl_logic.findall("param")):
        tl_logic.remove(param)

    yellow_time = format_seconds(signal_config.get("yellow_time", 4))
    all_red_time = format_seconds(signal_config.get("all_red_time", 1))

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

        default_green = max(
            float(phase_config["base_green"]),
            float(phase_config["min_green"]),
        )
        green.set("duration", format_seconds(default_green))
        green.set("minDur", format_seconds(phase_config["min_green"]))
        green.set("maxDur", format_seconds(phase_config["max_green"]))

        yellow.set("duration", yellow_time)
        remove_attrs(yellow, ("minDur", "maxDur"))

        all_red.set("duration", all_red_time)
        remove_attrs(all_red, ("minDur", "maxDur"))

    for lane_id in sorted(signal_config.get("lane_storage_lengths", {})):
        SubElement(
            tl_logic,
            "param",
            key=str(lane_id),
            value=detector_id_for_lane(str(lane_id)),
        )
    SubElement(tl_logic, "param", key="max-gap", value="0.9")

    target_net.parent.mkdir(parents=True, exist_ok=True)
    tree.write(target_net, encoding="utf-8", xml_declaration=True)


def detector_id_for_lane(lane_id: str) -> str:
    """Return a stable detector id for a lane."""
    return f"fa_{lane_id}"


def write_detector_file(target: Path, signal_config: dict) -> None:
    """Create induction-loop detectors referenced by the actuated tlLogic."""
    root = Element("additional")
    for lane_id in sorted(signal_config.get("lane_storage_lengths", {})):
        SubElement(
            root,
            "inductionLoop",
            id=detector_id_for_lane(str(lane_id)),
            lane=str(lane_id),
            pos="-15.00",
            period="300.00",
            file="../../outputs/metrics/artifacts/full_actuated_detectors.xml",
        )

    target.parent.mkdir(parents=True, exist_ok=True)
    ElementTree(root).write(target, encoding="utf-8", xml_declaration=True)


def write_sumocfg(
    target: Path,
    net_value: str,
    route_value: str,
    simulation_config: dict,
    additional_value: str | None = None,
) -> None:
    """Write a SUMO config that points at shared scenario assets."""
    additional_line = ""
    if additional_value:
        additional_line = f'        <additional-files value="{additional_value}"/>\n'

    content = f"""<?xml version="1.0" encoding="UTF-8"?>
<configuration xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:noNamespaceSchemaLocation="http://sumo.dlr.de/xsd/sumoConfiguration.xsd">
    <input>
        <net-file value="{net_value}"/>
        <route-files value="{route_value}"/>
{additional_line.rstrip()}
    </input>

    <time>
        <begin value="{simulation_config['begin_sec']}"/>
        <end value="{simulation_config['end_sec']}"/>
        <step-length value="{simulation_config['step_length_sec']}"/>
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
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


def generate(args: argparse.Namespace) -> None:
    """Generate baseline assets from shared repository configs."""
    scenario_config = load_config(Path(args.scenario_config))
    signal_config = load_config(Path(args.signal_config))

    scenarios_dir = Path(args.scenarios_dir)
    net_dir = scenarios_dir / "net"
    baselines_dir = scenarios_dir / "baselines"

    source_net = net_dir / BASE_NET_NAME
    detector_path = baselines_dir / "full_actuated_detectors.add.xml"
    write_detector_file(detector_path, signal_config)
    print(f"generated={detector_path}")

    profile_names = sorted(
        {
            str(scenario.get("signal_profile", signal_config.get("default_profile", "congested")))
            for scenario in scenario_config["scenarios"]
        }
    )
    for profile_name in profile_names:
        fixed_signal = resolve_signal_config(signal_config, profile_name, control_mode="fixed")
        static_net = net_dir / static_net_name_for_profile(profile_name)
        write_static_net(source_net, static_net, fixed_signal)
        print(f"generated={static_net}")

        actuated_signal = resolve_signal_config(signal_config, profile_name, control_mode="actuated")
        actuated_net = net_dir / actuated_net_name_for_profile(profile_name)
        write_actuated_net(source_net, actuated_net, actuated_signal)
        print(f"generated={actuated_net}")

    for scenario in scenario_config["scenarios"]:
        name = str(scenario["name"])
        profile_name = str(scenario.get("signal_profile", signal_config.get("default_profile", "congested")))
        route_value = f"../routes/{name}.rou.xml"

        fixed_path = baselines_dir / f"{name}_fixed_time.sumocfg"
        write_sumocfg(
            fixed_path,
            net_value=f"../net/{static_net_name_for_profile(profile_name)}",
            route_value=route_value,
            simulation_config=scenario_config["simulation"],
        )
        print(f"generated={fixed_path}")

        actuated_path = baselines_dir / f"{name}_full_actuated.sumocfg"
        write_sumocfg(
            actuated_path,
            net_value=f"../net/{actuated_net_name_for_profile(profile_name)}",
            route_value=route_value,
            simulation_config=scenario_config["simulation"],
            additional_value="full_actuated_detectors.add.xml",
        )
        print(f"generated={actuated_path}")


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Generate fixed-time and full-actuated baseline SUMO configs."
    )
    parser.add_argument(
        "--scenario-config",
        default=str(ROOT / "configs" / "scenario_definitions.json"),
    )
    parser.add_argument(
        "--signal-config",
        default=str(ROOT / "configs" / "signal_config.json"),
    )
    parser.add_argument(
        "--scenarios-dir",
        default=str(ROOT / "scenarios"),
    )
    return parser.parse_args()


def main() -> None:
    """CLI entry point."""
    generate(parse_args())


if __name__ == "__main__":
    main()
