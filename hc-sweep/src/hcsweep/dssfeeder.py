"""Hosting capacity on OpenDSS circuits, unbalanced and with laterals, as modeled.

Claims 1-9 run on synthetic balanced feeders in pandapower. This module runs
the same search on circuits written for OpenDSS, so the claims can be tested
on topology derived from real utility feeders (claim 10). It is a harness, not
a second implementation of the physics: OpenDSS solves the circuit, and the
search reuses `hosting.first_violation`, the audited first-violation scan, so a
hosting capacity here means exactly what it means everywhere else in the
package.

What is checked, and why it matches the synthetic model:

- **Voltage**: every *primary* node, phase to neutral, against ANSI C84.1 Range
  A, 1.05 pu. Primary means a bus whose line-to-line base lies between 1 and
  35 kV, so substation high sides and customer secondaries are both out. The
  synthetic feeders have no secondaries, and leaving them out keeps the two
  models comparable; secondary rise is real and is listed as not modeled.
- **Thermal**: every primary line and every transformer on the feeder or on
  its path to the source, against its normal rating. Lines declared as
  switches, and anything rated at 9,999 A or more, are modeling devices whose
  ratings are defaults or placeholders; the conductors either side of them are
  checked. Elements a circuit gives no rating at all (OpenDSS then assumes
  400 A) are named per circuit and not checked: an assumed rating is not data.
- **Controls** act as in a steady-state study (OpenDSS static control mode):
  regulators tap and switched capacitors switch. Every evaluation starts from
  the same light-load device state, so a result never depends on the order in
  which sizes were tried.

Generation is placed two ways. *Distributed*: in proportion to every customer
load on the feeder, at the primary terminals of the load's service
transformer (or at the load itself where it is modeled on the primary), the
analogue of claims 1-7's generation spread along the trunk. *Nodal*: one
balanced three-phase project at one three-phase primary bus, the analogue of
claim 8, repeated at every such bus.
"""

from __future__ import annotations

import fnmatch
import math
import shutil
import tempfile
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .feeder import V_MAX_PU
from .hosting import FAST_TRACK_FRACTION, first_violation

V_LIMIT_PU = V_MAX_PU
THERMAL_LIMIT_PCT = 100.0
PRIMARY_KV_LL = (1.0, 35.0)
UNBOUNDED_AMPS = 9999.0
# Hour-beginning indices of the solar window used for minimum daytime load:
# 10:00 to 14:00.
DAY_HOURS = (10, 11, 12, 13)
CAP_CONFIGS = ("modeled", "fixed", "none")
# OpenDSS error number for "Max Control Iterations Exceeded".
MAX_CONTROL_ITERATIONS_ERROR = 485


def _dss():
    import opendssdirect as dss  # imported lazily: the rest of the package does not need it

    return dss


_SCRATCH: dict[Path, tuple[Path, dict]] = {}


def _snapshot(src: Path) -> dict:
    return {p.relative_to(src).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns)
            for p in src.rglob("*") if p.is_file()}


def _scratch_copy(master: Path) -> Path:
    """The master file's directory, copied to a temp dir once per process and
    again only if a file in it changes."""
    src = master.parent.resolve()
    snap = _snapshot(src)
    if src not in _SCRATCH or _SCRATCH[src][1] != snap:
        dst = Path(tempfile.mkdtemp(prefix="hcsweep-dss-")) / src.name
        shutil.copytree(src, dst)
        _SCRATCH[src] = (dst, snap)
    return _SCRATCH[src][0] / master.name


def _bus(spec: str) -> str:
    """Bus name without node suffixes, lower-cased as OpenDSS reports buses."""
    return spec.split(".")[0].lower()


@dataclass(frozen=True)
class Connection:
    """Where and how a generator attaches: an OpenDSS bus spec with nodes."""

    bus: str
    phases: int
    kv: float
    conn: str  # "wye" or "delta"


@dataclass
class LoadRecord:
    name: str
    bus: str
    kw: float
    kvar: float
    shape: str  # yearly shape name, or "" if none
    in_feeder: bool
    connection: Connection | None = None


@dataclass
class SearchResult:
    hosting_kw: float
    binding: str
    evaluations: int = 0


@dataclass
class DSSFeeder:
    """One OpenDSS circuit, a feeder head, and the indices a search needs.

    `master` is the circuit's master file. `feeder_head` is the element whose
    second terminal starts the study feeder, so a substation that also serves
    other feeders (modeled as aggregate loads) is handled: only loads downstream
    of the head count toward the feeder's peak, and only the feeder's own
    elements are checked.
    """

    master: Path
    feeder_head: str
    setup: tuple[str, ...] = ()
    name: str = ""
    # Elements whose rating the model does not supply (OpenDSS then assumes
    # 400 A), as fnmatch patterns on lower-case names: not thermally checked.
    unrated: tuple[str, ...] = ()
    # filled by _index()
    buses: set = field(default_factory=set, repr=False)
    parent: dict = field(default_factory=dict, repr=False)
    loads: list = field(default_factory=list, repr=False)

    def __post_init__(self):
        self.master = Path(self.master)
        self.name = self.name or self.master.parent.name
        self.compile()

    # ------------------------------------------------------------------ build
    def compile(self):
        dss = _dss()
        dss.Basic.AllowChangeDir(False)
        dss.Text.Command("clear")
        # Compiled from a scratch copy of the circuit's directory, never in
        # place: OpenDSS writes beside the files it reads (ckt24's regulator
        # has debugtrace on, and writes a CSV there while compiling), which
        # would break the byte-for-byte manifest of the fetched circuits.
        dss.Text.Command(f'compile "{_scratch_copy(self.master)}"')
        dss.Text.Command("batchedit regcontrol..* debugtrace=no")
        for cmd in self.setup:
            dss.Text.Command(cmd)
        dss.Text.Command("set mode=snapshot controlmode=static")
        dss.Text.Command("set maxiter=200 maxcontroliter=200")
        self._generators: list[str] = []
        self._index()

    def _index(self):
        dss = _dss()
        # bus voltage bases (line-to-neutral kV in OpenDSS)
        self.kv_base_ll = {}
        for b in dss.Circuit.AllBusNames():
            dss.Circuit.SetActiveBus(b)
            self.kv_base_ll[b.lower()] = dss.Bus.kVBase() * math.sqrt(3)

        # graph of series power-delivery elements
        self.pd_names = [n.lower() for n in dss.PDElements.AllNames()]
        adj: dict[str, list[tuple[str, str]]] = {}
        self.pd_buses: dict[str, list[str]] = {}
        for name in self.pd_names:
            dss.Circuit.SetActiveElement(name)
            if not dss.CktElement.Enabled():
                continue
            terms = [_bus(s) for s in dss.CktElement.BusNames()]
            self.pd_buses[name] = terms
            if len(set(terms)) < 2:
                continue  # shunt element
            for a in terms:
                for b in terms:
                    if a != b:
                        adj.setdefault(a, []).append((b, name))
        self._adj = adj

        head = self.feeder_head.lower()
        if head not in self.pd_buses:
            raise ValueError(f"feeder head {self.feeder_head} is not an enabled element")
        up, down = self.pd_buses[head][0], self.pd_buses[head][1]
        self.head_up, self.head_down = up, down

        # breadth-first tree of the feeder, never crossing the head
        parent = {down: (None, head)}
        queue = deque([down])
        while queue:
            a = queue.popleft()
            for b, el in adj.get(a, []):
                if el == head or b in parent:
                    continue
                parent[b] = (a, el)
                queue.append(b)
        if up in parent:
            raise ValueError("feeder is not radial at its head: the upstream bus is reachable")
        self.parent = parent
        self.buses = set(parent)
        self.children: dict[str, list[str]] = {}
        for b, (a, _) in parent.items():
            if a is not None:
                self.children.setdefault(a, []).append(b)

        # path from the head's upstream bus back to the source bus
        dss.Vsources.First()
        dss.Circuit.SetActiveElement(f"vsource.{dss.Vsources.Name()}")
        self.source_bus = _bus(dss.CktElement.BusNames()[0])
        # ordered from the head's upstream bus toward the source
        self.source_path_buses = self._path_to(up, self.source_bus, avoid=self.buses)[::-1]
        self.source_path_elements = self._path_elements[::-1]

        self._index_nodes()
        self._index_monitored()
        self._index_loads()
        self._index_regulators_and_caps()

    def _path_to(self, start, goal, avoid):
        prev = {start: None}
        queue = deque([start])
        while queue:
            a = queue.popleft()
            if a == goal:
                break
            for b, el in self._adj.get(a, []):
                if b in prev or b in avoid:
                    continue
                prev[b] = (a, el)
                queue.append(b)
        if goal not in prev:
            raise ValueError(f"no path from {start} to the source bus {goal}")
        buses, elements, cur = [], [], goal
        while cur != start:
            a, el = prev[cur]
            buses.append(cur)
            elements.append(el)
            cur = a
        buses.append(start)
        self._path_elements = elements
        return buses

    def is_primary(self, bus: str) -> bool:
        kv = self.kv_base_ll.get(bus, 0.0)
        return PRIMARY_KV_LL[0] <= kv <= PRIMARY_KV_LL[1]

    def _index_nodes(self):
        dss = _dss()
        nodes = [n.lower() for n in dss.Circuit.AllNodeNames()]
        self.node_names = nodes
        watched = self.buses | set(self.source_path_buses)
        self.primary_node_idx = np.array(
            [i for i, n in enumerate(nodes) if _bus(n) in watched and self.is_primary(_bus(n))],
            dtype=int,
        )
        self.node_bus = np.array([_bus(n) for n in nodes])

    def _index_monitored(self):
        dss = _dss()
        watched = self.buses | set(self.source_path_buses)
        idx = []
        for i, name in enumerate(self.pd_names):
            terms = self.pd_buses.get(name)
            if not terms or len(set(terms)) < 2:
                continue
            if not all(t in watched for t in terms):
                continue
            cls = name.split(".")[0]
            dss.Circuit.SetActiveElement(name)
            amps = dss.CktElement.NormalAmps()
            if amps <= 0 or amps >= UNBOUNDED_AMPS:
                continue
            if cls == "line" and not self.is_primary(terms[0]):
                continue
            if cls == "line":
                dss.Lines.Name(name.split(".", 1)[1])
                if dss.Lines.IsSwitch():
                    continue  # a modeling device: its rating is a default or 9,999 A
            if any(fnmatch.fnmatchcase(name, pat) for pat in self.unrated):
                continue
            if cls == "transformer" and not all(self.is_primary(t) or
                                                self.kv_base_ll.get(t, 0) > PRIMARY_KV_LL[1]
                                                for t in terms):
                continue  # service transformers: the synthetic model has none
            if cls not in ("line", "transformer"):
                continue
            idx.append(i)
        self.monitored_idx = np.array(idx, dtype=int)

    def _index_loads(self):
        dss = _dss()
        loads = []
        i = dss.Loads.First()
        while i:
            name = dss.Loads.Name()
            dss.Circuit.SetActiveElement(f"load.{name}")
            bus = _bus(dss.CktElement.BusNames()[0])
            loads.append(LoadRecord(
                name=name, bus=bus, kw=dss.Loads.kW(), kvar=dss.Loads.kvar(),
                shape=dss.Loads.Yearly() or "", in_feeder=bus in self.buses,
            ))
            i = dss.Loads.Next()
        self.loads = loads
        for rec in loads:
            if rec.in_feeder:
                rec.connection = self._primary_connection(rec)

    def _primary_connection(self, rec: LoadRecord) -> Connection:
        """Primary-side attachment of a load: itself if on the primary, else the
        primary winding of the transformer that serves it."""
        dss = _dss()
        if self.is_primary(rec.bus):
            dss.Circuit.SetActiveElement(f"load.{rec.name}")
            dss.Loads.Name(rec.name)
            return Connection(dss.CktElement.BusNames()[0], dss.Loads.Phases(),
                              dss.Loads.kV(), "delta" if dss.Loads.IsDelta() else "wye")
        cur = rec.bus
        while True:
            up, el = self.parent[cur]
            if up is None:
                raise ValueError(f"load {rec.name} has no primary bus upstream")
            if el.startswith("transformer.") and self.is_primary(up):
                dss.Transformers.Name(el.split(".", 1)[1])
                dss.Circuit.SetActiveElement(el)
                specs = dss.CktElement.BusNames()
                for w in range(1, dss.Transformers.NumWindings() + 1):
                    if _bus(specs[w - 1]) == up:
                        dss.Transformers.Wdg(w)
                        return Connection(specs[w - 1], dss.CktElement.NumPhases(),
                                          dss.Transformers.kV(),
                                          "delta" if dss.Transformers.IsDelta() else "wye")
            cur = up

    def _index_regulators_and_caps(self):
        """Regulators, and the buses they hold. A bus counts as regulated only
        if regulators cover every phase present there: a three-phase LTC, or a
        set of single-phase regulators on all its phases. A single-phase
        regulator on one phase of a three-phase bus leaves the other phases
        riding on whatever is upstream, so that bus is not a reference."""
        dss = _dss()
        self.regulators = []  # (transformer, winding)
        covered: dict[str, set[int]] = {}
        i = dss.RegControls.First()
        while i:
            xf, w = dss.RegControls.Transformer(), dss.RegControls.Winding()
            self.regulators.append((xf, w))
            dss.Circuit.SetActiveElement(f"transformer.{xf}")
            spec = dss.CktElement.BusNames()[w - 1]
            parts = spec.split(".")
            nodes = {int(x) for x in parts[1:] if x.isdigit() and int(x) > 0}
            if not nodes:
                nodes = set(range(1, dss.CktElement.NumPhases() + 1))
            covered.setdefault(_bus(spec), set()).update(nodes)
            i = dss.RegControls.Next()
        self.regulated_buses = set()
        for b, nodes in covered.items():
            dss.Circuit.SetActiveBus(b)
            present = {n for n in dss.Bus.Nodes() if n > 0}
            if present <= nodes:
                self.regulated_buses.add(b)
        self.partially_regulated_buses = set(covered) - self.regulated_buses
        self.capacitors = list(dss.Capacitors.AllNames()) if dss.Capacitors.Count() else []
        self.capcontrols = list(dss.CapControls.AllNames()) if dss.CapControls.Count() else []

    # ------------------------------------------------------------- inventory
    def three_phase_primary_buses(self) -> list[str]:
        dss = _dss()
        out = []
        for b in sorted(self.buses):
            if not self.is_primary(b):
                continue
            dss.Circuit.SetActiveBus(b)
            if {1, 2, 3} <= set(dss.Bus.Nodes()):
                out.append(b)
        return out

    def inventory(self) -> dict:
        """Structural facts only. Computes no voltage, power or hosting quantity."""
        feeder_loads = [r for r in self.loads if r.in_feeder]
        shapes = {r.shape for r in feeder_loads}
        return {
            "circuit": self.name,
            "feeder_head": self.feeder_head,
            "feeder_buses": len(self.buses),
            "primary_buses": sum(self.is_primary(b) for b in self.buses),
            "three_phase_primary_buses": len(self.three_phase_primary_buses()),
            "feeder_loads": len(feeder_loads),
            "other_loads": len(self.loads) - len(feeder_loads),
            "load_shapes": len(shapes),
            "regulators": len(self.regulators),
            "capacitors": len(self.capacitors),
            "capcontrols": len(self.capcontrols),
            "monitored_elements": int(self.monitored_idx.size),
            "primary_nodes": int(self.primary_node_idx.size),
        }

    # ------------------------------------------------------------ light load
    def shape_multipliers(self) -> dict[str, np.ndarray]:
        dss = _dss()
        out = {}
        for rec in self.loads:
            key = rec.shape.lower()
            if key in out:
                continue
            if not key:
                out[key] = np.ones(1)
                continue
            dss.LoadShape.Name(key)
            out[key] = np.asarray(dss.LoadShape.PMult(), dtype=float)
        return out

    def light_load(self, min_load_frac: float | None = None) -> dict:
        """Peak, and the minimum-daytime-load condition, from the circuit's own
        yearly shapes; or, where the feeder's shapes are flat, from a supplied
        fraction of peak applied to every load.

        Returns the peak (kW, coincident over the feeder's loads, losses
        excluded), the light-load fraction of that peak, the hour chosen, and
        per-load multipliers.
        """
        mults = self.shape_multipliers()
        feeder = [r for r in self.loads if r.in_feeder]
        flat = all(mults[r.shape.lower()].size == 1 for r in feeder)
        base = sum(r.kw for r in feeder)
        if flat:
            if min_load_frac is None:
                raise ValueError(f"{self.name}: flat load shapes need min_load_frac")
            peak = base * max(float(mults[r.shape.lower()][0]) for r in feeder)
            return {"peak_kw": peak, "min_frac": float(min_load_frac), "hour": -1,
                    "flat": True, "mult": {r.name: float(min_load_frac) for r in self.loads}}
        n = max(m.size for m in mults.values())

        def series(rec):
            m = mults[rec.shape.lower()]
            return np.full(n, m[0]) if m.size == 1 else m[:n]

        total = sum(r.kw * series(r) for r in feeder)
        peak = float(total.max())
        hours = np.arange(n)
        day = np.isin(hours % 24, DAY_HOURS)
        h = int(hours[day][np.argmin(total[day])])
        return {"peak_kw": peak, "min_frac": float(total[h] / peak), "hour": h,
                "flat": False, "mult": {r.name: float(series(r)[h]) for r in self.loads}}

    def apply_load_level(self, mult: dict[str, float]):
        dss = _dss()
        for rec in self.loads:
            k = mult[rec.name]
            dss.Text.Command(f"load.{rec.name}.kW={rec.kw * k:.6f} kvar={rec.kvar * k:.6f}")

    def apply_cap_config(self, config: str):
        dss = _dss()
        if config not in CAP_CONFIGS:
            raise ValueError(config)
        if config == "modeled":
            return
        for cc in self.capcontrols:
            dss.Text.Command(f"capcontrol.{cc}.enabled=no")
        for cap in self.capacitors:
            dss.Capacitors.Name(cap)
            if config == "fixed":
                steps = " ".join("1" * dss.Capacitors.NumSteps())
                dss.Text.Command(f"capacitor.{cap}.states=[{steps}]")
                dss.Text.Command(f"close capacitor.{cap} 1")
            else:
                dss.Text.Command(f"capacitor.{cap}.enabled=no")

    # --------------------------------------------------------------- solving
    def settle(self):
        """Solve with controls and record the device state every evaluation
        starts from."""
        dss = _dss()
        dss.Solution.Solve()
        if not dss.Solution.Converged():
            raise RuntimeError(f"{self.name}: base case did not converge")
        self._tap_state = []
        for xf, w in self.regulators:
            dss.Transformers.Name(xf)
            dss.Transformers.Wdg(w)
            self._tap_state.append((xf, w, dss.Transformers.Tap()))
        self._cap_state = []
        for cap in self.capacitors:
            dss.Circuit.SetActiveElement(f"capacitor.{cap}")
            if not dss.CktElement.Enabled():
                continue
            dss.Capacitors.Name(cap)
            self._cap_state.append((cap, list(dss.Capacitors.States()),
                                    bool(dss.CktElement.IsOpen(1, 0))))
        self.base_vmax_pu = self.vmax_pu()

    def restore(self):
        """Put every regulator tap and capacitor back where `settle` found them.

        A capacitor control switches a single-step bank by opening its
        terminal, not by changing its step states, so restoring the states
        alone leaves a bank the control opened out of service while reporting
        it in (a test caught exactly that). Both are restored, through
        commands that force the system matrix to be rebuilt."""
        dss = _dss()
        for xf, w, tap in self._tap_state:
            dss.Text.Command(f"transformer.{xf}.wdg={w} tap={tap!r}")
        for cap, states, was_open in self._cap_state:
            dss.Text.Command(f"capacitor.{cap}.states=[{' '.join(str(int(x)) for x in states)}]")
            dss.Text.Command(f"{'open' if was_open else 'close'} capacitor.{cap} 1")

    def vmax_pu(self) -> float:
        vm = np.asarray(_dss().Circuit.AllBusMagPu())
        return float(vm[self.primary_node_idx].max())

    def node_voltages_pu(self) -> dict[str, float]:
        """Highest primary phase voltage at each watched bus."""
        vm = np.asarray(_dss().Circuit.AllBusMagPu())
        out: dict[str, float] = {}
        for i in self.primary_node_idx:
            b = self.node_bus[i]
            out[b] = max(out.get(b, 0.0), float(vm[i]))
        return out

    def max_loading_pct(self) -> float:
        if self.monitored_idx.size == 0:
            return 0.0
        pct = np.asarray(_dss().PDElements.AllPctNorm())
        return float(pct[self.monitored_idx].max())

    def check(self) -> tuple[bool, str]:
        dss = _dss()
        try:
            dss.Solution.Solve()
        except Exception as exc:
            # DSS-Extensions raises, rather than returning, when the control
            # loop hits its iteration cap; the registered rule counts that as
            # non-convergence (docs/PREREGISTRATION-EPRI.md, amendment).
            if exc.args[:1] != (MAX_CONTROL_ITERATIONS_ERROR,):
                raise
            return False, "nonconvergence"
        if not dss.Solution.Converged():
            return False, "nonconvergence"
        if dss.Solution.ControlIterations() >= dss.Solution.MaxControlIterations():
            return False, "nonconvergence"
        if self.vmax_pu() > V_LIMIT_PU:
            return False, "voltage"
        if self.max_loading_pct() > THERMAL_LIMIT_PCT:
            return False, "thermal"
        return True, "none"

    # ----------------------------------------------------------- generation
    def _new_generator(self, gname: str, c: Connection) -> str:
        self._gen_count = getattr(self, "_gen_count", 0) + 1
        gname = f"{gname}_{self._gen_count}"
        _dss().Text.Command(
            f"new generator.{gname} bus1={c.bus} phases={c.phases} kV={c.kv:.6f} "
            f"conn={c.conn} kW=0 pf=1 model=1 vminpu=0.5 vmaxpu=1.5")
        self._generators.append(gname)
        return gname

    def place_weighted(self, weights: dict[Connection, float]):
        """One generator per attachment, sharing total output by weight."""
        total = sum(weights.values())
        self._gen_weights = []
        for k, (c, w) in enumerate(sorted(weights.items(), key=lambda kv: kv[0].bus)):
            g = self._new_generator(f"hc_d{k}", c)
            self._gen_weights.append((g, w / total))

    def distributed_weights(self) -> dict[Connection, float]:
        """Every customer load's primary attachment, weighted by its kW."""
        groups: dict[Connection, float] = {}
        for rec in self.loads:
            if rec.in_feeder and rec.kw > 0:
                groups[rec.connection] = groups.get(rec.connection, 0.0) + rec.kw
        return groups

    def place_distributed(self):
        """Generation in proportion to connected load, at primary attachments."""
        self.place_weighted(self.distributed_weights())

    def place_nodal(self, bus: str):
        dss = _dss()
        c = Connection(f"{bus}.1.2.3", 3, self.kv_base_ll[bus], "wye")
        poi = getattr(self, "_poi", None)
        if poi is None or poi not in self._generators:
            poi = self._poi = self._new_generator("hc_poi", c)
        else:
            dss.Text.Command(f"generator.{poi}.bus1={c.bus} kV={c.kv:.6f}")
        self._gen_weights = [(poi, 1.0)]

    def set_generation_kw(self, total_kw: float):
        dss = _dss()
        for g, w in self._gen_weights:
            dss.Generators.Name(g)
            dss.Generators.kW(total_kw * w)

    def remove_generators(self):
        dss = _dss()
        for g in self._generators:
            dss.Text.Command(f"generator.{g}.enabled=no")
        self._generators = []
        self._gen_weights = []

    def evaluate(self, total_kw: float) -> tuple[bool, str]:
        self.restore()
        self.set_generation_kw(total_kw)
        return self.check()

    def hosting(self, hi_kw: float, tol_kw: float) -> SearchResult:
        """Largest generation reachable without a violation: bisection, then
        the first-violation scan below it, exactly as `hosting.hosting_capacity`."""
        count = [0]

        def ok(p):
            count[0] += 1
            return self.evaluate(p)

        good0, why0 = ok(0.0)
        if not good0:
            return SearchResult(0.0, "infeasible-at-zero", count[0])
        good, binding = ok(hi_kw)
        if good:
            lo, _, binding = first_violation(ok, hi_kw, hi_kw, "none", tol_kw)
            return SearchResult(lo, binding, count[0])
        lo, hi = 0.0, hi_kw
        while hi - lo > tol_kw:
            mid = 0.5 * (lo + hi)
            g, why = ok(mid)
            if g:
                lo = mid
            else:
                hi, binding = mid, why
        lo, hi, binding = first_violation(ok, lo, hi, binding, tol_kw)
        return SearchResult(lo, binding, count[0])

    # -------------------------------------------- the power-flow-free estimate
    def positive_sequence_r1(self, buses) -> dict[str, float]:
        """Positive-sequence Thevenin resistance at each bus, in ohms at the
        bus's own voltage, from a fault study with every load and capacitor
        disabled, so it is the series path back to the source alone. Leaves
        the circuit unusable for anything else: compile again afterwards."""
        dss = _dss()
        dss.Text.Command("batchedit load..* enabled=no")
        dss.Text.Command("batchedit capacitor..* enabled=no")
        dss.Text.Command("solve mode=faultstudy")
        r1 = {}
        for b in buses:
            dss.Circuit.SetActiveBus(b)
            z = dss.Bus.Zsc1()
            r1[b] = float(z[0]) if len(z) else float("nan")
        dss.Text.Command("set mode=snapshot")
        return r1

    def ancestors(self, bus: str) -> list[str]:
        """Buses from `bus` up to the head, then along the path to the source."""
        out, cur = [], bus
        while cur is not None:
            out.append(cur)
            cur = self.parent[cur][0] if cur in self.parent else None
        return out + [b for b in self.source_path_buses if b not in out]

    def regulating_bus(self, bus: str) -> str | None:
        for b in self.ancestors(bus):
            if b in self.regulated_buses:
                return b
        return None

    def subtree(self, bus: str) -> list[str]:
        out, stack = [], [bus]
        while stack:
            b = stack.pop()
            out.append(b)
            stack.extend(self.children.get(b, []))
        return out


def synthetic_dss(spec, load_scale: float) -> str:
    """A synthetic `FeederSpec` written as an OpenDSS circuit.

    Exists so the harness can be checked against pandapower on feeders where
    both engines must agree: balanced lines (zero-sequence equal to positive,
    so no mutual coupling), constant-power loads, no shunt capacitance, and the
    same two substation models as `feeder.build_feeder`. Bus k here is bus k
    there; the feeder head is line s0, from the substation bus b0 to b1.
    """
    if spec.explicit_source_impedance:
        z = spec.source_impedance_ohm
        x = z / math.hypot(spec.rx_ratio, 1.0)
        r = x * spec.rx_ratio
    else:
        r, x = 0.0, 1e-6
    lines = [
        "clear",
        f"new circuit.synthetic basekv={spec.vn_kv} pu={spec.ltc_setpoint_pu} bus1=b0 "
        f"r1={r} x1={x} r0={r} x0={x}",
    ]
    seg = spec.length_km / (spec.n_buses - 1)
    amps = spec.max_i_ka * 1000.0
    for i in range(spec.n_buses - 1):
        lines.append(
            f"new line.s{i} bus1=b{i} bus2=b{i + 1} phases=3 length={seg} units=km "
            f"r1={spec.r_ohm_per_km} x1={spec.x_ohm_per_km} r0={spec.r_ohm_per_km} "
            f"x0={spec.x_ohm_per_km} c1=0 c0=0 normamps={amps} emergamps={amps}")
    tan_phi = math.tan(math.acos(spec.load_pf))
    for i, p_mw in enumerate(spec.load_profile(), start=1):
        p = p_mw * load_scale * 1000.0
        lines.append(
            f"new load.l{i} bus1=b{i} phases=3 kV={spec.vn_kv} kW={p} kvar={p * tan_phi} "
            f"model=1 vminpu=0.5 vmaxpu=1.5")
    lines += [f"set voltagebases=[{spec.vn_kv}]", "calcvoltagebases"]
    return "\n".join(lines) + "\n"


def fast_track_kw(peak_kw: float) -> float:
    return FAST_TRACK_FRACTION * peak_kw


def headroom_estimate_kw(headroom_pu: float, r_ohm: float, kv_ll: float) -> float:
    """Claim 8's closed form: rise = P R / V^2, so P = headroom V^2 / R.
    kW from MW: V in kV and R in ohms give MW."""
    if r_ohm <= 0:
        return float("inf")
    return 1000.0 * max(headroom_pu, 0.0) * kv_ll**2 / r_ohm
