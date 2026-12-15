"""The registry holds every swappable piece: factor packs, mills, machines, grid sources and
energy models. Built-ins load first, then plugins found through the ``cradlecut.plugins``
entry-point group, then any pack paths you pass in.

A plugin is a callable that takes the registry::

    def register(reg):
        reg.add_pack("my_mill_epds.yaml")
        reg.add_grid_source("watttime", MyGridSource())
        reg.add_energy_model("spindle_log", my_model)
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from importlib import resources
from importlib.metadata import entry_points
from pathlib import Path
from typing import Callable

import yaml

from .model import Range

ENTRY_POINT_GROUP = "cradlecut.plugins"
PACKS_ENV = "CRADLECUT_PACKS"


@dataclass
class MaterialFactor:
    id: str
    material: str
    route: str
    value: Range  # kg CO2e per kg
    pack: str
    boundary: str
    quality: str
    source_title: str = ""
    source_url: str = ""
    locator: str = ""
    checked_on: str = ""
    verified: str = ""
    product_form: str | None = None
    mill_match: str | None = None
    extra: dict = field(default_factory=dict)

    def provenance(self) -> dict:
        d = {"factor_id": self.id, "pack": self.pack, "boundary": self.boundary,
             "quality": self.quality, "source_title": self.source_title,
             "source_url": self.source_url, "locator": self.locator,
             "checked_on": self.checked_on, "verified": self.verified}
        return {k: v for k, v in d.items() if v}


@dataclass
class MillRule:
    match: str
    route: str
    evidence: str
    source_url: str = ""

    def matches(self, name: str) -> bool:
        return bool(re.search(self.match, name, re.I))


def _str(v) -> str:
    return "" if v is None else str(v)


class Registry:
    def __init__(self) -> None:
        self.materials: dict[str, MaterialFactor] = {}
        self.mills: list[MillRule] = []
        self.machines: dict[str, dict] = {}
        self.grid_tables: dict[str, dict] = {}  # eGRID-style annual tables by pack name
        self.grid_sources: dict[str, object] = {}
        self.energy_models: dict[str, Callable] = {}
        self.packs: list[str] = []

    # -- loading -------------------------------------------------------------------------
    @classmethod
    def default(cls, extra_packs: list[str | Path] | None = None,
                plugins: bool = True) -> Registry:
        from . import energy, grid  # local import: these register built-ins

        reg = cls()
        data = resources.files("cradlecut") / "data"
        for sub in ("materials", "mills", "machines", "grid"):
            for f in sorted((data / sub).iterdir(), key=lambda p: p.name):
                if f.name.endswith((".yaml", ".yml")):
                    reg.add_pack_text(f.read_text(encoding="utf-8"), f"builtin:{sub}/{f.name}")
        energy.register_builtins(reg)
        grid.register_builtins(reg)
        if plugins:
            for ep in entry_points(group=ENTRY_POINT_GROUP):
                ep.load()(reg)
        env = os.environ.get(PACKS_ENV, "")
        for p in [x for x in env.split(os.pathsep) if x] + list(extra_packs or []):
            reg.add_pack(p)
        return reg

    def add_pack(self, path: str | Path) -> None:
        p = Path(path)
        self.add_pack_text(p.read_text(encoding="utf-8"), str(p))

    def add_pack_text(self, text: str, origin: str) -> None:
        doc = yaml.safe_load(text) or {}
        name = doc.get("pack", origin)
        self.packs.append(name)
        if "factors" in doc:
            for f in doc["factors"]:
                self.add_material(self._factor_from(doc, f))
        if "mills" in doc:
            for m in doc["mills"]:
                self.mills.insert(0, MillRule(m["match"], m["route"], _str(m.get("evidence")),
                                              _str(m.get("source_url"))))
        if "machines" in doc:
            for m in doc["machines"]:
                self.machines[m["id"]] = m
        if "regions" in doc:
            self.grid_tables[name] = doc

    @staticmethod
    def _factor_from(doc: dict, f: dict) -> MaterialFactor:
        mode = float(f["kg_co2e_per_kg"])
        spec = f.get("range")
        if spec is None and isinstance(doc.get("uncertainty"), dict):
            u = doc["uncertainty"]
            low = float(f["co2_only_kg_per_kg"]) if u.get("low") == "original" else mode
            spec = {"kind": u.get("kind", "assumed"), "low": low,
                    "high": mode * (1 + float(u.get("high_pct", 0)) / 100),
                    "note": "route average; low end is the CO2-only value"}
        rng = Range.from_spec(mode, spec, default=Range.pct(mode, 10, 10, "assumed",
                                                            "no range given; assumed +/-10%"))
        return MaterialFactor(
            id=f["id"], material=f["material"], route=f.get("route", "unknown"), value=rng,
            pack=doc.get("pack", ""), boundary=f.get("boundary", doc.get("boundary", "")),
            quality=f.get("quality", doc.get("quality", "")),
            source_title=_str(f.get("source_title", doc.get("title"))),
            source_url=_str(f.get("source_url", doc.get("source_url"))),
            locator=_str(f.get("locator", doc.get("locator"))),
            checked_on=_str(f.get("checked_on", doc.get("checked_on"))),
            verified=_str(f.get("verified", doc.get("verified", "fulltext"))),
            product_form=f.get("product_form"), mill_match=f.get("mill_match"),
            extra={k: v for k, v in f.items() if k in ("declared", "gwp_method", "issued",
                                                       "valid_years", "note",
                                                       "co2_only_kg_per_kg",
                                                       "scrap_share")})

    # -- adding pieces -------------------------------------------------------------------
    def add_material(self, factor: MaterialFactor) -> None:
        self.materials[factor.id] = factor

    def add_grid_source(self, name: str, source: object) -> None:
        self.grid_sources[name] = source

    def add_energy_model(self, name: str, fn: Callable) -> None:
        self.energy_models[name] = fn

    # -- lookups -------------------------------------------------------------------------
    def mill_route(self, mill_name: str | None) -> MillRule | None:
        if not mill_name:
            return None
        return next((m for m in self.mills if m.matches(mill_name)), None)

    def default_grid_table(self) -> str:
        for name, t in self.grid_tables.items():
            if t.get("default"):
                return name
        return next(iter(self.grid_tables))
