#!/usr/bin/env python3
"""Prototype simulator for a restricted Nextflow-style workflow fragment.

The prototype symbolically executes workflows in a small core fragment aligned
with the formal semantics described in the associated paper. It computes:
- semantic provenance
- observed provenance (by hiding non-observable components)
- missing dependencies and simple metrics

Supported component types:
- map
- process
- branch

Input workflow format: JSON.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, List, Tuple, Any, Optional


@dataclass
class DataItem:
    id: str
    value: str


@dataclass
class TraceEvent:
    step: int
    component: str
    component_type: str
    observable: bool
    inputs: List[Dict[str, str]]
    outputs: List[Dict[str, str]]
    details: Dict[str, Any]


class IdFactory:
    def __init__(self) -> None:
        self.counter = 0

    def new_id(self) -> str:
        self.counter += 1
        return f"d{self.counter}"


class WorkflowSimulator:
    def __init__(self, spec: Dict[str, Any]) -> None:
        self.spec = spec
        self.id_factory = IdFactory()
        self.channels: Dict[str, List[DataItem]] = {}
        self.components: List[Dict[str, Any]] = spec["components"]
        self.read_positions: Dict[Tuple[str, str], int] = {}
        self.trace: List[TraceEvent] = []
        self.semantic_edges: List[Tuple[str, str, str]] = []  # src, dst, component
        self.observed_edges: List[Tuple[str, str, str]] = []
        self.node_labels: Dict[str, str] = {}
        self._initialize()

    def _initialize(self) -> None:
        # Seed input channels with identified symbolic data items.
        for channel_name, values in self.spec["inputs"].items():
            self.channels[channel_name] = []
            for value in values:
                item = DataItem(self.id_factory.new_id(), value)
                self.channels[channel_name].append(item)
                self.node_labels[item.id] = item.value

        # Ensure all referenced channels exist.
        for comp in self.components:
            for channel in comp.get("inputs", []):
                self.channels.setdefault(channel, [])
                self.read_positions[(comp["name"], channel)] = 0
            for channel in comp.get("outputs", []):
                self.channels.setdefault(channel, [])
            if comp["type"] == "branch":
                self.channels.setdefault(comp["input"], [])
                self.read_positions[(comp["name"], comp["input"])] = 0
                for route in comp["routes"]:
                    self.channels.setdefault(route["output"], [])
                if "default_output" in comp:
                    self.channels.setdefault(comp["default_output"], [])

    def enabled(self, comp: Dict[str, Any]) -> bool:
        if comp["type"] == "branch":
            channel = comp["input"]
            pos = self.read_positions[(comp["name"], channel)]
            return pos < len(self.channels[channel])
        else:
            for channel in comp.get("inputs", []):
                pos = self.read_positions[(comp["name"], channel)]
                if pos >= len(self.channels[channel]):
                    return False
            return True

    def run(self) -> None:
        step = 0
        while True:
            fired = False
            for comp in self.components:
                if self.enabled(comp):
                    step += 1
                    self.fire(comp, step)
                    fired = True
            if not fired:
                break

    def fire(self, comp: Dict[str, Any], step: int) -> None:
        comp_type = comp["type"]
        observable = bool(comp.get("observable", False))
        inputs: List[DataItem]
        outputs: List[DataItem]
        details: Dict[str, Any] = {}

        if comp_type == "branch":
            in_channel = comp["input"]
            pos = self.read_positions[(comp["name"], in_channel)]
            item = self.channels[in_channel][pos]
            self.read_positions[(comp["name"], in_channel)] += 1
            inputs = [item]
            target_output = self._route_branch(comp, item.value)
            out_item = DataItem(self.id_factory.new_id(), item.value)
            self.channels[target_output].append(out_item)
            self.node_labels[out_item.id] = out_item.value
            outputs = [out_item]
            details = {"selected_output": target_output}
        else:
            inputs = []
            input_values = []
            for channel in comp.get("inputs", []):
                pos = self.read_positions[(comp["name"], channel)]
                item = self.channels[channel][pos]
                self.read_positions[(comp["name"], channel)] += 1
                inputs.append(item)
                input_values.append(item.value)

            outputs = []
            templates: List[str] = comp.get("output_templates", [])
            out_channels: List[str] = comp.get("outputs", [])
            if len(templates) != len(out_channels):
                raise ValueError(
                    f"Component {comp['name']} has {len(out_channels)} outputs but {len(templates)} templates"
                )
            for out_channel, template in zip(out_channels, templates):
                value = template.format(*input_values)
                out_item = DataItem(self.id_factory.new_id(), value)
                self.channels[out_channel].append(out_item)
                self.node_labels[out_item.id] = out_item.value
                outputs.append(out_item)

        event = TraceEvent(
            step=step,
            component=comp["name"],
            component_type=comp_type,
            observable=observable,
            inputs=[asdict(x) for x in inputs],
            outputs=[asdict(x) for x in outputs],
            details=details,
        )
        self.trace.append(event)

        for src in inputs:
            for dst in outputs:
                edge = (src.id, dst.id, comp["name"])
                self.semantic_edges.append(edge)
                if observable:
                    self.observed_edges.append(edge)

    def _route_branch(self, comp: Dict[str, Any], value: str) -> str:
        for route in comp["routes"]:
            if self._condition_matches(route["condition"], value):
                return route["output"]
        if "default_output" in comp:
            return comp["default_output"]
        raise ValueError(f"No matching branch route for value {value!r} in component {comp['name']}")

    @staticmethod
    def _condition_matches(cond: Dict[str, Any], value: str) -> bool:
        kind = cond["kind"]
        if kind == "contains":
            return cond["text"] in value
        if kind == "contains_any":
            return any(t in value for t in cond["texts"])
        if kind == "starts_with":
            return value.startswith(cond["text"])
        if kind == "ends_with":
            return value.endswith(cond["text"])
        if kind == "equals":
            return value == cond["text"]
        raise ValueError(f"Unsupported condition kind: {kind}")

    def metrics(self) -> Dict[str, Any]:
        sem = {(s, d) for s, d, _ in self.semantic_edges}
        obs = {(s, d) for s, d, _ in self.observed_edges}
        missing = sem - obs
        by_component: Dict[str, int] = {}
        observable_map = {c["name"]: bool(c.get("observable", False)) for c in self.components}
        for s, d, comp_name in self.semantic_edges:
            if not observable_map.get(comp_name, False) and (s, d) in missing:
                by_component[comp_name] = by_component.get(comp_name, 0) + 1
        by_type: Dict[str, int] = {}
        comp_type_map = {c["name"]: c["type"] for c in self.components}
        for s, d, comp_name in self.semantic_edges:
            if not observable_map.get(comp_name, False) and (s, d) in missing:
                comp_type = comp_type_map.get(comp_name, "unknown")
                by_type[comp_type] = by_type.get(comp_type, 0) + 1
        return {
            "workflow": self.spec.get("name", "unnamed"),
            "semantic_edges": len(sem),
            "observed_edges": len(obs),
            "missing_edges": len(missing),
            "missing_dependency_ratio": 0.0 if not sem else round(len(missing) / len(sem), 3),
            "missing_edges_by_component": dict(sorted(by_component.items())),
            "missing_edges_by_component_type": dict(sorted(by_type.items())),
        }

    def export(self, outdir: Path) -> None:
        outdir.mkdir(parents=True, exist_ok=True)
        with (outdir / "trace.json").open("w", encoding="utf-8") as f:
            json.dump([asdict(ev) for ev in self.trace], f, indent=2)
        with (outdir / "metrics.json").open("w", encoding="utf-8") as f:
            json.dump(self.metrics(), f, indent=2)
        self._write_dot(outdir / "semantic_provenance.dot", {(s, d) for s, d, _ in self.semantic_edges}, "Semantic provenance")
        self._write_dot(outdir / "observed_provenance.dot", {(s, d) for s, d, _ in self.observed_edges}, "Observed provenance")
        sem = {(s, d) for s, d, _ in self.semantic_edges}
        obs = {(s, d) for s, d, _ in self.observed_edges}
        self._write_dot(outdir / "missing_dependencies.dot", sem - obs, "Missing dependencies")
        with (outdir / "channels_final.json").open("w", encoding="utf-8") as f:
            json.dump({k: [asdict(x) for x in v] for k, v in self.channels.items()}, f, indent=2)

    def _write_dot(self, path: Path, edges: set[Tuple[str, str]], graph_label: str) -> None:
        nodes = set()
        for s, d in edges:
            nodes.add(s)
            nodes.add(d)
        # Include isolated nodes from inputs if graph empty or sparse.
        if not nodes:
            nodes = set(self.node_labels.keys())
        with path.open("w", encoding="utf-8") as f:
            f.write("digraph provenance {\n")
            f.write(f'  label="{graph_label}";\n  labelloc="t";\n')
            for node in sorted(nodes, key=lambda x: int(x[1:]) if x[1:].isdigit() else x):
                label = self.node_labels.get(node, node).replace('"', '\\"')
                f.write(f'  {node} [label="{node}: {label}"];\n')
            for s, d in sorted(edges, key=lambda t: (int(t[0][1:]), int(t[1][1:]))):
                f.write(f"  {s} -> {d};\n")
            f.write("}\n")


def load_spec(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulate a restricted Nextflow-style workflow fragment.")
    parser.add_argument("--spec", required=True, help="Path to workflow JSON specification.")
    parser.add_argument("--outdir", required=True, help="Directory where outputs will be written.")
    args = parser.parse_args()

    spec = load_spec(Path(args.spec))
    sim = WorkflowSimulator(spec)
    sim.run()
    sim.export(Path(args.outdir))
    print(json.dumps(sim.metrics(), indent=2))


if __name__ == "__main__":
    main()
