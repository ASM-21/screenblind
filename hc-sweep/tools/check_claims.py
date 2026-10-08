"""Regenerate every number the README quotes and check the prose against it.

Same guard the carbon-signal-atlas needed after a README claim went stale
without anything failing. Carried here deliberately: this repo's whole purpose
is auditing a claim that lived in prose, so it would be absurd to restate the
findings in prose that nothing checks.

    python tools/check_claims.py           # verify
    python tools/check_claims.py --emit    # print current values
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hcsweep.controlled import partial_correlation  # noqa: E402
from hcsweep.sweep import trend_stats  # noqa: E402

README = ROOT / "README.md"


def compute() -> dict:
    reg = pd.read_csv(ROOT / "sweep_regulated.csv")
    exp = pd.read_csv(ROOT / "sweep_explicit.csv")
    both = pd.concat([reg, exp], ignore_index=True)
    hunt = ROOT / "hunt_minimum.csv"

    out = {
        "n_total": len(both),
        "n_regulated": len(reg),
        "ratio_min": both.ratio.min(),
        "ratio_max": both.ratio.max(),
        "ratio_median": both.ratio.median(),
        "frac_conservative": trend_stats(both)["frac_screen_conservative"],
        "n_below_one": int((both.ratio < 1.0).sum()),
        "corr_end_z_raw": np.corrcoef(reg.end_z_ohm, reg.ratio)[0, 1],
        "corr_end_z_partial": partial_correlation(
            reg, "end_z_ohm", "ratio", "peak_load_mw"
        ),
        "corr_line_z_partial": partial_correlation(
            reg, "line_z_ohm", "ratio", "peak_load_mw"
        ),
        "corr_source_z_partial": partial_correlation(
            reg, "source_z_ohm", "ratio", "peak_load_mw"
        ),
        "corr_peak_load_raw": np.corrcoef(reg.peak_load_mw, reg.ratio)[0, 1],
        "frac_voltage_bound": trend_stats(both)["frac_binding_voltage"],
    }
    if hunt.exists():
        out["hunt_min_ratio"] = pd.read_csv(hunt)["ratio"].iloc[0]

    reg_path = ROOT / "regulator_sweep.csv"
    if reg_path.exists():
        r = pd.read_csv(reg_path)
        q = r.lk_hosting_mw / r.bi_hosting_mw
        out.update(
            reg_n=len(r),
            reg_bi_min=r.bi_ratio.min(),
            reg_lk_min=r.lk_ratio.min(),
            reg_bi_median=r.bi_ratio.median(),
            reg_below_one=int((r.bi_ratio < 1).sum() + (r.lk_ratio < 1).sum()),
            reg_rescued=int((~r.feasible_without_regulator).sum()),
            reg_rescued_pct=100.0 * (~r.feasible_without_regulator).mean(),
            reg_locked_cost_pct=100.0 * (1 - q.median()),
            reg_rescued_len=r.loc[~r.feasible_without_regulator, "length_km"].median(),
        )

    vv_path = ROOT / "voltvar_sweep.csv"
    if vv_path.exists():
        vv = pd.read_csv(vv_path)
        volt = vv[vv.binding_base == "voltage"].uplift
        therm = vv[vv.binding_base == "thermal"].uplift
        out.update(
            vv_n=len(vv),
            vv_volt_median=volt.median(),
            vv_volt_min=volt.min(),
            vv_volt_max=volt.max(),
            vv_therm_max=therm.max(),
            vv_therm_median=therm.median(),
            vv_track2_percentile=100.0 * (volt < 2.41).mean(),
            vv_n_switched=int(vv.switched_binding.sum()),
        )

    os_path = ROOT / "voltvar_oversizing.csv"
    if os_path.exists():
        o = pd.read_csv(os_path)
        out.update(
            vv_uplift_at_unity=o.loc[o.s_over_p == 1.0, "uplift"].iloc[0],
            vv_uplift_peak=o.uplift.max(),
            vv_min_oversizing=1.0 / np.sqrt(1.0 - 0.44**2),
        )
    # Capacitor banks (FINDINGS claim 6), read from the results file.
    cap_path = ROOT / "capbank_sweep.csv"
    if cap_path.exists():
        cb = pd.read_csv(cap_path)
        mis = cb.misapplied_fixed.astype(bool)
        sc = cb[~mis]
        ce = sc[sc.ratio_fixed < 1.0]
        volt_effect = (cb.ratio_voltage / cb.ratio_base - 1.0).abs().max()
        out.update(
            cap_n=len(cb),
            cap_misapplied=int(mis.sum()),
            cap_scored=len(sc),
            cap_ce=len(ce),
            cap_ce_headroom_max_pct=100.0 * float(ce.headroom_fixed_pu.max()),
            cap_fixed_loss_pct=100.0 * (1.0 - float((sc.ratio_fixed / sc.ratio_base).median())),
            cap_voltage_effect_pct=100.0 * float(volt_effect),
            cap_voltage_ce=int((cb.ratio_voltage < 1.0).sum()),
            cap_ce_ltc_min=float(ce.ltc_setpoint_pu.min()),
            **{f"cap_margin_{m}": int((sc[sc.headroom_fixed_pu >= m / 10000.0].ratio_fixed < 1).sum())
               for m in (25, 50, 100)},
            **{f"cap_valid_{m}": int((sc.headroom_fixed_pu >= m / 10000.0).sum())
               for m in (25, 50, 100)},
        )
    # Supplemental review minimum-load screen (FINDINGS claim 7).
    sup_path = ROOT / "supplemental_capbank.csv"
    if sup_path.exists():
        sp = pd.read_csv(sup_path)
        so = sp[~sp.misapplied_fixed.astype(bool)]
        pop = pd.concat([pd.read_csv(ROOT / "sweep_regulated.csv"),
                         pd.read_csv(ROOT / "sweep_explicit.csv")])
        pml = pop.hosting_mw / pop.reverse_power_mw
        out.update(
            sup_pop_n=len(pop), sup_pop_permissive=int((pml < 1).sum()),
            sup_pop_min=float(pml.min()), sup_pop_median=float(pml.median()),
            sup_scored=len(so),
            sup_feeder_fixed=int((so.ml_fixed < 1).sum()),
            sup_sec_fixed=int((so.ml_sec_fixed < 1).sum()),
            sup_fail_headroom_max_pct=100.0 * float(so[so.ml_fixed < 1].headroom_fixed_pu.max()),
            sup_section_factor_median=float(so.section_factor.median()),
            sup_voltage_permissive=int((so.ml_voltage < 1).sum() + (so.ml_sec_voltage < 1).sum()),
            sup_hunt_min=float(pd.read_csv(ROOT / "supplemental_hunt.csv").min_ratio.min()),
            **{f"sup_valid_{m}": int((so.headroom_fixed_pu >= m / 10000.0).sum())
               for m in (50, 100, 150)},
            **{f"sup_sec_{m}": int((so[so.headroom_fixed_pu >= m / 10000.0].ml_sec_fixed < 1).sum())
               for m in (50, 100, 150)},
        )
    # Out-of-sample holdout (docs/PREREGISTRATION.md), read from results files.
    ho_path = ROOT / "capbank_holdout.csv"
    if ho_path.exists():
        hc = pd.read_csv(ho_path)
        hs = pd.read_csv(ROOT / "supplemental_holdout.csv")
        hok = hc[~hc.misapplied_fixed.astype(bool)]
        hso = hs[~hs.misapplied_fixed.astype(bool)]
        ft = hok[hok.ratio_fixed < 1]
        ml = hso[hso.ml_sec_fixed < 1]
        out.update(
            ho_scored=len(hok),
            ho_misapplied=int(hc.misapplied_fixed.astype(bool).sum()),
            ho_ft_ce=len(ft),
            ho_ml_ce=len(ml),
            ho_p1_tested=int((hok.headroom_fixed_pu >= 0.01).sum()),
            ho_p1_violators=int(((hok.headroom_fixed_pu >= 0.01) & (hok.ratio_fixed < 1)).sum()),
            ho_p2_tested=int((hso.headroom_fixed_pu >= 0.015).sum()),
            ho_p2_violators=int(((hso.headroom_fixed_pu >= 0.015) & (hso.ml_sec_fixed < 1)).sum()),
            ho_ft_worst_pct=100.0 * float(ft.headroom_fixed_pu.max()),
            ho_ml_worst_pct=100.0 * float(ml.headroom_fixed_pu.max()),
        )
    # End-of-feeder siting (claim 8; docs/PREREGISTRATION-SITING.md).
    site_path = ROOT / "siting_sweep.csv"
    if site_path.exists():
        from hcsweep.feeder import FeederSpec
        from hcsweep.siting import siting_stats, tail_section_share
        from hcsweep.sweep import RANGES

        def spec_from_hunt(row):
            # Same as tools/run_siting.spec_from_hunt, built from the package
            # alone: the guard must run from a copy that has no tools/ directory.
            return FeederSpec(n_buses=int(row.spec_n_buses),
                              **{k: float(row[f"spec_{k}"]) for k in RANGES})
        df = pd.read_csv(site_path)
        st = siting_stats(df)
        hunt = pd.read_csv(ROOT / "siting_hunt.csv").sort_values("min_ratio").iloc[0]
        hspec = spec_from_hunt(hunt)
        f2 = df["fault_screen_end_k2_mw"] / df.fast_track_mw
        binders = df[f2 < 1]
        nb = pd.read_csv(ROOT / "siting_neighborhood.csv")
        lt = nb[nb.param == "ltc_setpoint_pu"].reset_index(drop=True)
        mf = nb[nb.param == "min_daytime_load_frac"].reset_index(drop=True)
        ex = pd.read_csv(ROOT / "siting_explore.csv")
        exv = ex[ex.binding_end == "voltage"]
        err = exv.hc_end_est_mw / exv.hc_end_mw - 1
        predicted_bad = ex.screen_rise_pu > ex.headroom_end_pu
        actually_bad = ex.hc_end_mw < ex.fast_track_mw
        out.update(
            site_n=st["n"], site_p4=st["end_over_uniform_median"], site_n_voltage=st["n_voltage"],
            site_p5_floor=st["end_ratio_min"], site_end_permissive=st["end_permissive"],
            site_hunt_min=float(hunt.min_ratio),
            site_fault_binds_k2=st["fault_binds_k2"], site_fault_binds_k15=st["fault_binds_k1.5"],
            site_hunt_hc_kw=1000 * float(hunt.hc_end_mw),
            site_hunt_ft_kw=1000 * float(hunt.fast_track_mw),
            site_hunt_k11_kw=1000 * float(hunt["fault_screen_end_k1.1_mw"]),
            site_hunt_k2_kw=1000 * float(hunt["fault_screen_end_k2_mw"]),
            site_hunt_k5_kw=1000 * float(hunt["fault_screen_end_k5_mw"]),
            site_hunt_elig_kw=1000 * float(hunt.eligibility_end_mw),
            site_hunt_sec_kw=1000 * float(hunt.fast_track_mw) * tail_section_share(hspec, 0.5),
            site_hunt_sec50=float(hunt.hc_end_mw / (hunt.fast_track_mw * tail_section_share(hspec, 0.5))),
            site_hunt_sec67=float(hunt.hc_end_mw / (hunt.fast_track_mw * tail_section_share(hspec, 2 / 3))),
            site_pop_sec_floor=min(st["section_ratio_min_0.50"], st["section_ratio_min_0.67"]),
            site_nb_length_max=float(nb[nb.param == "length_km"].end_ratio.max()),
            site_nb_flat_spread=float(max(nb[nb.param == k].end_ratio.max() - nb[nb.param == k].end_ratio.min()
                                          for k in ("length_km", "sc_mva", "max_i_ka"))),
            site_nb_ltc=float(lt.value.iloc[-2]), site_nb_ltc_ratio=float(lt.end_ratio.iloc[-2]),
            site_nb_minfrac=float(mf.value.iloc[2]), site_nb_minfrac_ratio=float(mf.end_ratio.iloc[2]),
            site_cf_n=len(exv), site_cf_median_pct=-100 * float(err.median()),
            site_cf_worst_pct=-100 * float(err.min()), site_cf_max_err=float(err.max()),
            site_cf_sorted=int((predicted_bad == actually_bad).sum()), site_cf_rows=len(ex),
            site_explicit_k2_floor=float(f2[df.tag == "explicit"].min()),
            site_binder_tags=sorted(set(binders.tag)),
            site_binder_hosting=float((binders.hc_end_mw / binders.fast_track_mw).min()),
        )
        sec_path = ROOT / "siting_section_hunt.csv"
        if sec_path.exists():
            sh = pd.read_csv(sec_path)
            out["site_section_hunt_min"] = float(sh.section_ratio.min())
            out["site_section_hunt_spread"] = float(sh.section_ratio.max() - sh.section_ratio.min())
            out["site_section_hunt_share_max"] = float(sh.tail_share.max())
    # Voltage-deviation criteria (claim 9; docs/PREREGISTRATION-DEVIATION.md).
    dev_path = ROOT / "deviation_sweep.csv"
    if dev_path.exists():
        from hcsweep.deviation import deviation_stats
        dv = pd.read_csv(dev_path)
        ds = deviation_stats(dv)
        reg = dv[dv["sample"] == "regulated"]
        rr = np.minimum(reg.bi_hosting_mw, reg.regulator_dev_mw) / reg.fast_track_mw
        needs = ~reg.feasible_without_regulator.astype(bool)
        c1 = dv[dv["sample"] == "claim1"]
        c1r = np.minimum(c1.c1_hosting_mw, c1.c1_primary_dev_mw) / c1.c1_fast_track_mw
        out.update(
            dev_reg_n=ds["reg_n"], dev_p9=ds["reg_regdev_permissive"],
            dev_p9_frac=ds["reg_regdev_permissive_frac"], dev_reg_min=ds["reg_regdev_ratio_min"],
            dev_regdev_binds=ds["reg_regdev_binds"],
            dev_share_median=float((reg.regulator_dev_mw / reg.bi_hosting_mw).median()),
            dev_needs_n=int(needs.sum()), dev_needs_fail=int(((rr < 1) & needs).sum()),
            dev_free_n=int((~needs).sum()), dev_free_fail=int(((rr < 1) & ~needs).sum()),
            dev_p10_permissive=ds["c1_primary_permissive"], dev_p10_floor=ds["c1_primary_ratio_min"],
            dev_p11_permissive=ds["plain_primary_permissive"], dev_p11_floor=ds["plain_primary_ratio_min"],
            dev_plain_n=ds["plain_n"], dev_c1_binds=ds["c1_primary_binds"],
            dev_c1_median=float(c1r.median()),
            dev_c1_floor_unmoved=bool(abs(c1r.min() - (c1.c1_hosting_mw / c1.c1_fast_track_mw).min()) < 1e-12),
        )
    # The bisection audit (docs/METHODS.md), read from its own outputs.
    audit_files = sorted(ROOT.glob("audit_*.csv"))
    audit_files = [f for f in audit_files if f.name != "audit_corrections.csv"]
    if audit_files:
        frames = {f.stem.removeprefix("audit_"): pd.read_csv(f) for f in audit_files}
        corr = ROOT / "audit_corrections.csv"
        cl = pd.read_csv(corr) if corr.exists() else pd.DataFrame(columns=["file", "tag", "draw_index", "config", "column", "old", "new"])
        hc_rows = cl[cl.column.astype(str).str.startswith("hc_")]
        out.update(
            audit_n=int(sum(len(f) for f in frames.values())),
            audit_skipped=int(sum(f.skipped_violation.astype(bool).sum() for f in frames.values())),
            audit_mismatch=int(sum(f.replica_mismatch.astype(bool).sum() for f in frames.values())),
            audit_targets={k: len(v) for k, v in frames.items()},
            audit_corrected=int(len(hc_rows[["file", "tag", "draw_index", "config"]].drop_duplicates())),
            audit_corr_old=float(hc_rows.old.astype(float).iloc[0]) if len(hc_rows) else float("nan"),
            audit_corr_new=float(hc_rows.new.astype(float).iloc[0]) if len(hc_rows) else float("nan"),
        )
    # Sectionalizer arrangements tested against claim 7's own falsifier.
    sect_path = ROOT / "supplemental_sectionalizers.csv"
    if sect_path.exists():
        st = pd.read_csv(sect_path)
        out["sect_table"] = {(r.sample, r.config): int(r.permissive) for r in st.itertuples()}
        out["sect_orig_floor"] = int(st[st["sample"] == "original"].permissive.min())
        out["sect_hold_floor"] = int(st[st["sample"] == "holdout"].permissive.min())
    return out


# quoted text -> (key, tolerance, scale). None tolerance = integer/text match.
CLAIMS: list[tuple[str, str, float | None, float]] = [
    ("fails on **16 of 82** feeders", "sup_sec_fixed", 0.5, 1.0),
    # capacitor banks (claim 6)
    ("permissive on **6 of 82** feeders", "cap_ce", 0.5, 1.0),
    ("on **6 of 82** feeders", "cap_scored", None, 1.0),
    ("under 0.8% of voltage headroom", "cap_ce_headroom_max_pct", 0.05, 1.0),
    ("| 6 of 82 feeders, none with at least 1%", "cap_ce", 0.5, 1.0),
    ("300 of 300 sampled", "n_total", None, 1.0),
    ("300 of 300.**", "n_total", None, 1.0),
    ("2.30x**.", "ratio_min", 0.01, 1.0),
    ("2.30x |", "ratio_min", 0.01, 1.0),
    ("2.30x** to", "ratio_min", 0.01, 1.0),
    ("2.30x,", "ratio_min", 0.01, 1.0),
    ("2.30x unregulated.", "ratio_min", 0.01, 1.0),
    ("41.24x", "ratio_max", 0.01, 1.0),
    ("of **8.03x**", "ratio_median", 0.01, 1.0),
    ("8.03x |", "ratio_median", 0.01, 1.0),
    ("8.03x**.", "ratio_median", 0.01, 1.0),
    ("-0.39**", "corr_end_z_raw", 0.01, 1.0),
    ("-0.39.", "corr_end_z_raw", 0.01, 1.0),
    ("-0.53", "corr_end_z_partial", 0.01, 1.0),
    ("-0.54", "corr_line_z_partial", 0.02, 1.0),
    ("-0.07", "corr_source_z_partial", 0.02, 1.0),
    ("1.43x**.", "hunt_min_ratio", 0.01, 1.0),
    ("1.43x |", "hunt_min_ratio", 0.01, 1.0),
    ("1.43x**,", "hunt_min_ratio", 0.01, 1.0),
    ("1.43x to", "hunt_min_ratio", 0.01, 1.0),
    # volt-var audit
    ("1.485x", "vv_volt_median", 0.01, 1.0),
    ("0.997x", "vv_therm_max", 0.01, 1.0),
    ("95th percentile", "vv_track2_percentile", 1.0, 1.0),
    ("exactly 1.0000", "vv_uplift_at_unity", 1e-4, 1.0),
    ("1.1136", "vv_min_oversizing", 1e-4, 1.0),
    # regulator robustness check
    ("3.34x", "reg_bi_min", 0.01, 1.0),
    ("1.92x", "reg_lk_min", 0.01, 1.0),
    ("20% of the sample", "reg_rescued_pct", 1.0, 1.0),
    ("median 22%,", "reg_locked_cost_pct", 1.0, 1.0),
    ("median 22% of", "reg_locked_cost_pct", 1.0, 1.0),
    # end-of-feeder siting (claim 8)
    ("search, at **0.68x**, with", "site_hunt_min", 0.005, 1.0),
    # the bisection audit
    ("audit covered 1,640 stored results", "audit_n", 0.5, 1.0),
    ("found one of 1,640 that skipped", "audit_n", 0.5, 1.0),
    ("Bisection stored 13.41 MW, thermal-limited; voltage", "audit_corr_old", 0.005, 1.0),
    ("at 6.65 MW. No prediction", "audit_corr_new", 0.005, 1.0),
    # voltage-deviation criteria (claim 9)
    ("screen fails on 11 of the 12 sampled feeders", "dev_needs_fail", 0.5, 1.0),
    ("| 11 of 12 feeders that need their regulator; 3 of 48", "dev_needs_fail", 0.5, 1.0),
    ("regulator; 3 of 48 that do not |", "dev_free_fail", 0.5, 1.0),
]


FINDINGS_CLAIMS = [
    # claim 9, voltage-deviation criteria (pre-registered)
    ("| 14 of 60 (23%) |", "dev_p9", 0.5, 1.0),
    ("(23%) | **failed**", "dev_p9_frac", 0.5, 100.0),
    ("floor 2.30x | held", "dev_p10_floor", 0.005, 1.0),
    ("floor 3.01x | held", "dev_p11_floor", 0.005, 1.0),
    ("a median 19% of what", "dev_share_median", 0.5, 100.0),
    ("on 14 feeders it falls", "dev_p9", 0.5, 1.0),
    ("down to 0.47x.", "dev_reg_min", 0.005, 1.0),
    ("11 of the 12 feeders", "dev_needs_fail", 0.5, 1.0),
    ("the 12 feeders that cannot", "dev_needs_n", 0.5, 1.0),
    ("3 of the 48 that could", "dev_free_fail", 0.5, 1.0),
    ("the 48 that could do without", "dev_free_n", 0.5, 1.0),
    ("on 148 of claim 1's", "dev_c1_binds", 0.5, 1.0),
    ("median ratio to 6.60x", "dev_c1_median", 0.005, 1.0),
    # claim 8, end-of-feeder siting (pre-registered) and its exploratory parts
    ("| 0.589 | held |", "site_p4", 0.0005, 1.0),
    ("floor 1.237x | held", "site_p5_floor", 0.0005, 1.0),
    ("| 0.684x | held |", "site_hunt_min", 0.0005, 1.0),
    ("| 2 of 300, at k = 2.0 |", "site_fault_binds_k2", 0.5, 1.0),
    ("can host **154 kW**", "site_hunt_hc_kw", 0.5, 1.0),
    ("screen admits 225 kW", "site_hunt_ft_kw", 0.5, 1.0),
    ("fault-current screen 250 to", "site_hunt_k5_kw", 0.5, 1.0),
    ("to 1,135 kW depending", "site_hunt_k11_kw", 0.5, 1.0),
    ("eligibility table 2 MW.", "site_hunt_elig_kw", 0.5, 0.001),
    ("allowance is 69 kW", "site_hunt_sec_kw", 0.5, 1.0),
    ("screen holds at 2.22x", "site_hunt_sec50", 0.005, 1.0),
    ("at 3.53x.", "site_hunt_sec67", 0.005, 1.0),
    ("never fell below 3.29x", "site_pop_sec_floor", 0.005, 1.0),
    ("leaves it at 0.684x", "site_nb_length_max", 0.0005, 1.0),
    ("setpoint of 1.044 pu", "site_nb_ltc", 0.0005, 1.0),
    ("restores the screen to 1.24x", "site_nb_ltc_ratio", 0.005, 1.0),
    ("minimum load at 32% of peak", "site_nb_minfrac", 0.5, 100.0),
    ("restores it to 1.07x", "site_nb_minfrac_ratio", 0.005, 1.0),
    ("in 283 voltage-limited", "site_cf_n", 0.5, 1.0),
    ("(median 6.8% below", "site_cf_median_pct", 0.05, 1.0),
    ("worst 30.0% below", "site_cf_worst_pct", 0.05, 1.0),
    ("on 2 of 300 feeders, both under", "site_fault_binds_k2", 0.5, 1.0),
    ("floor 1.45x at k = 2.0), but", "site_explicit_k2_floor", 0.005, 1.0),
    ("each hosts 2.80x its", "site_binder_hosting", 0.005, 1.0),
    ("bottomed out at 1.76x", "site_section_hunt_min", 0.005, 1.0),
    # claim 7, sectionalizer falsifier
    ("below **10 of 82** and", "sect_orig_floor", 0.5, 1.0),
    ("never below **8 of 55**", "sect_hold_floor", 0.5, 1.0),
    # pre-registered holdout (claims 6 and 7)
    ("among the 39 holdout feeders", "ho_p1_tested", 0.5, 1.0),
    ("sitting at 0.442%", "ho_ft_worst_pct", 0.001, 1.0),
    ("too, 5 of 55 against", "ho_ft_ce", 0.5, 1.0),
    ("sat at **1.459%**", "ho_ml_worst_pct", 0.001, 1.0),
    ("replicated: 10 of 55 holdout", "ho_ml_ce", 0.5, 1.0),
    # claim 7, supplemental minimum-load screen
    ("all 300 sampled feeders**, floor", "sup_pop_n", 0.5, 1.0),
    ("**1.231x**, median", "sup_pop_min", 0.001, 1.0),
    ("median 3.480x", "sup_pop_median", 0.001, 1.0),
    ("reached **1.025x** and no", "sup_hunt_min", 0.001, 1.0),
    ("permissive on 23 of 82 feeders**", "sup_feeder_fixed", 0.5, 1.0),
    ("up to 1.57% light-load headroom", "sup_fail_headroom_max_pct", 0.01, 1.0),
    ("(median multiplier 0.774)", "sup_section_factor_median", 0.001, 1.0),
    ("failures fall to **16 of 82**", "sup_sec_fixed", 0.5, 1.0),
    # claim 6, capacitor banks
    ("moves by **under 1%**", "cap_voltage_effect_pct", 1.0, 1.0),
    ("costs a median 39% of hosting", "cap_fixed_loss_pct", 0.5, 1.0),
    ("produced 6 counterexamples among 82", "cap_ce", 0.5, 1.0),
    ("among 82 validly configured", "cap_scored", 0.5, 1.0),
    ("**8 of 90** were excluded", "cap_misapplied", 0.5, 1.0),
    ("had under 0.8% voltage headroom", "cap_ce_headroom_max_pct", 0.05, 1.0),
    ("| none | 82 | 6 |", "cap_scored", 0.5, 1.0),
    ("setpoints of 1.038 pu and above", "cap_ce_ltc_min", 0.0006, 1.0),
    ("ratio 8.03x, minimum", "ratio_median", 0.01, 1.0),
    ("minimum 2.30x, maximum", "ratio_min", 0.01, 1.0),
    ("maximum 41.24x", "ratio_max", 0.01, 1.0),
    ("1.43x, well", "hunt_min_ratio", 0.01, 1.0),
    ("1.43x, below", "hunt_min_ratio", 0.01, 1.0),
    ("~91%", "frac_voltage_bound", 1.0, 100.0),
    ("-0.54", "corr_line_z_partial", 0.02, 1.0),
    ("-0.07", "corr_source_z_partial", 0.02, 1.0),
    ("-0.34", "corr_peak_load_raw", 0.02, 1.0),
    ("1.485x", "vv_volt_median", 0.01, 1.0),
    ("0.997x", "vv_therm_max", 0.01, 1.0),
    ("3.34x", "reg_bi_min", 0.01, 1.0),
    ("1.92x", "reg_lk_min", 0.01, 1.0),
    ("20% of otherwise-infeasible", "reg_rescued_pct", 1.0, 1.0),
    ("22% median", "reg_locked_cost_pct", 1.0, 1.0),
]


PREREG_CLAIMS = [
    ("0 Fast Track counterexamples among 39", "ho_p1_violators", 0.5, 1.0),
    ("counterexamples among 39 feeders", "ho_p1_tested", 0.5, 1.0),
    ("counterexample had 0.442%", "ho_ft_worst_pct", 0.001, 1.0),
    ("0 per-section minimum-load counterexamples among 31", "ho_p2_violators", 0.5, 1.0),
    ("counterexamples among 31 feeders", "ho_p2_tested", 0.5, 1.0),
    ("counterexample had **1.459%**", "ho_ml_worst_pct", 0.001, 1.0),
    ("| 10 minimum-load counterexamples against 5", "ho_ml_ce", 0.5, 1.0),
    ("counterexamples against 5 for Fast Track", "ho_ft_ce", 0.5, 1.0),
    ("5 excluded by the misapplied-bank gate", "ho_misapplied", 0.5, 1.0),
    ("pre-specified; 55 scored", "ho_scored", 0.5, 1.0),
]


PREREG_SITING_CLAIMS = [
    ("median 0.589 of the uniform", "site_p4", 0.0005, 1.0),
    ("on the 272 voltage-limited", "site_n_voltage", 0.5, 1.0),
    ("feeders; floor 1.237x", "site_p5_floor", 0.0005, 1.0),
    ("same feeder, at 0.684x", "site_hunt_min", 0.0005, 1.0),
    ("screen on 2 of 300 feeders |", "site_fault_binds_k2", 0.5, 1.0),
    ("allows 2,000 kW", "site_hunt_elig_kw", 0.5, 1.0),
    ("screen 624 kW at", "site_hunt_k2_kw", 0.5, 1.0),
    ("(250 kW even at", "site_hunt_k5_kw", 0.5, 1.0),
    ("against 154 kW of", "site_hunt_hc_kw", 0.5, 1.0),
    ("(floor 1.45x at", "site_explicit_k2_floor", 0.005, 1.0),
    ("conservative, at 2.80x.", "site_binder_hosting", 0.005, 1.0),
    ("Bisection stored 13.41 MW, thermal-limited; voltage", "audit_corr_old", 0.005, 1.0),
    ("pu at 6.65 MW. The", "audit_corr_new", 0.005, 1.0),
]


PREREG_DEVIATION_CLAIMS = [
    ("permissive on 14 of 60 regulated", "dev_p9", 0.5, 1.0),
    ("feeders, 23%, under", "dev_p9_frac", 0.5, 100.0),
    ("feeders conservative; floor 2.30x", "dev_p10_floor", 0.005, 1.0),
    ("primary deviation; floor 3.01x", "dev_p11_floor", 0.005, 1.0),
    ("What it does reproduce, found after scoring and so exploratory: 11 of the 12", "dev_needs_fail", 0.5, 1.0),
    ("against 3 of the 48", "dev_free_fail", 0.5, 1.0),
]

def check_document(path, claims, vals, label):
    """Check quoted figures in a second prose document against the same values.

    README was guarded from the start, but FINDINGS.md restates many of the same
    numbers and nothing checked it, so a code change could leave the argument
    document stale while the README stayed correct. Same rules, same tolerances.
    """
    import re as _re
    out = []
    if not path.exists():
        return [f"{label}: {path.name} is missing"]
    text = path.read_text()
    flat = " ".join(text.split())
    for quoted, key, tol, scale in claims:
        if key not in vals:
            out.append(f"{label}: {key} not computed")
            continue
        if quoted not in flat:
            out.append(f"{label} no longer contains {quoted!r} ({key})")
            continue
        # A quote must identify exactly one place in the document. Otherwise
        # corrupting one copy of a repeated number passes, because the guard
        # finds the other copy. This hole was found when a FINDINGS edit
        # restated a figure and a drift-injection test stopped failing.
        if flat.count(quoted) > 1:
            out.append(f"{label} quotes {quoted!r} {flat.count(quoted)} times; a drift in one copy would hide behind another. Quote enough surrounding text to make it unique ({key})")
            continue
        actual = vals[key]
        if tol is None:
            if str(actual) not in quoted:
                out.append(f"{label} {key}: says {quoted!r}, code says {actual!r}")
            continue
        claimed = float(_re.findall(r"-?\d[\d,]*\.?\d*", quoted)[0].replace(",", ""))
        if abs(claimed - float(actual) * scale) > tol:
            out.append(f"{label} {key}: says {claimed}, code says "
                       f"{float(actual) * scale:.4f}")
    return out


def _table_rows(text: str, header: str) -> dict[str, tuple[int, int]]:
    """Rows of the markdown table whose header line contains `header`.

    Scoped to one table: FINDINGS.md holds several three-column tables whose
    first column repeats ("none"), so reading every matching row in the file
    would let one table silently overwrite another.
    """
    lines = text.splitlines()
    try:
        i = next(k for k, ln in enumerate(lines) if ln.startswith("|") and header in ln)
    except StopIteration:
        return {}
    out = {}
    for ln in lines[i + 2:]:
        m = re.match(r"^\|\s*(none|[\d.]+%)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*$", ln)
        if not m:
            break
        out[m.group(1)] = (int(m.group(2)), int(m.group(3)))
    return out


def _check_table(text, header, expected, label):
    out, seen = [], _table_rows(text, header)
    for margin, want in expected.items():
        want = (int(want[0]), int(want[1]))
        if margin not in seen:
            out.append(f"{label}: missing the {margin!r} row")
        elif seen[margin] != want:
            out.append(f"{label} {margin}: says {seen[margin]}, code says {want}")
    return out


def check_margin_table(text: str, vals: dict) -> list[str]:
    """Check every cell of both headroom-margin tables in FINDINGS.md.

    Prose quoting reads the first number in a quote, which cannot check a
    table row holding three numbers, so the tables are parsed instead.
    """
    out = []
    if "cap_scored" in vals:
        out += _check_table(text, "| Counterexamples |", {
            "none": (vals["cap_scored"], vals["cap_ce"]),
            "0.25%": (vals["cap_valid_25"], vals["cap_margin_25"]),
            "0.5%": (vals["cap_valid_50"], vals["cap_margin_50"]),
            "1%": (vals["cap_valid_100"], vals["cap_margin_100"]),
        }, "FINDINGS capacitor margin table")
    if "sup_scored" in vals:
        out += _check_table(text, "| Permissive, per section |", {
            "none": (vals["sup_scored"], vals["sup_sec_fixed"]),
            "0.5%": (vals["sup_valid_50"], vals["sup_sec_50"]),
            "1%": (vals["sup_valid_100"], vals["sup_sec_100"]),
            "1.5%": (vals["sup_valid_150"], vals["sup_sec_150"]),
        }, "FINDINGS supplemental margin table")
    return out


def check_siting_structure(vals: dict) -> list[str]:
    """Claim 8 statements that are not a single number.

    "Length and source strength do not matter" is a claim about a whole column
    of the neighborhood scan, "both under the regulated substation model" about
    a set, and "sorts every case" about a classification; each is checked as
    stated rather than through one quoted figure.
    """
    out = []
    if vals["site_nb_flat_spread"] > 1e-6:
        out.append(f"claim 8 says length, source strength and ampacity leave the ratio "
                   f"unchanged; spread is {vals['site_nb_flat_spread']:.6f}")
    if vals["site_binder_tags"] != ["regulated"]:
        out.append(f"claim 8 says both P7 failures are regulated-model; got {vals['site_binder_tags']}")
    if vals["site_fault_binds_k15"] != 0:
        out.append("claim 8 says the fault screen binds only at k = 2.0 within 1.1-2.0")
    if vals["site_cf_sorted"] != vals["site_cf_rows"]:
        out.append(f"claim 8 says the rise-vs-headroom test sorts every case; "
                   f"{vals['site_cf_rows'] - vals['site_cf_sorted']} missorted")
    if vals["site_cf_max_err"] > 0:
        out.append("claim 8 says the closed form never overestimates; it did")
    if vals.get("site_section_hunt_spread", 1.0) > 1e-6:
        out.append("claim 8 says the per-section search bottomed out at the same value from every start")
    if vals.get("site_section_hunt_share_max", 1.0) > 0.5 + 1e-9:
        out.append("claim 8 says the end section never carries more than half the load")
    if "audit_n" in vals:
        if vals["audit_corrected"] != 1:
            out.append(f"the docs say the audit corrected one result; the log has {vals['audit_corrected']}")
        if vals["audit_skipped"] != 0 or vals["audit_mismatch"] != 0:
            out.append(f"the audit files show {vals['audit_skipped']} skipped violations and "
                       f"{vals['audit_mismatch']} replica mismatches; the docs say none remain")
    if "dev_reg_n" in vals:
        if vals["dev_regdev_binds"] != vals["dev_reg_n"]:
            out.append("claim 9 says regulator deviation binds on every regulated feeder")
        if not vals["dev_c1_floor_unmoved"]:
            out.append("claim 9 says primary deviation does not move claim 1's floor")
        if vals["dev_p10_permissive"] != 0 or vals["dev_p11_permissive"] != 0:
            out.append("claim 9 says P10 and P11 held with no permissive feeder")
    if vals["site_end_permissive"] != 0:
        out.append("claim 8 says 300 of 300 sampled feeders stay conservative for an end project")
    return out


SECTIONALIZER_LABELS = {
    "none": "none",
    "one at 1/2": "1@0.50",
    "one at 2/3": "1@0.67",
    "two at 1/3 and 2/3": "2@0.33,0.67",
    "three at 1/4, 1/2, 3/4": "3@0.25,0.50,0.75",
    "one at 0.90": "1@0.90",
}


def check_sectionalizer_table(text: str, vals: dict) -> list[str]:
    """Check every cell of claim 7's sectionalizer table against the results file.

    Scoped to its own header; its first column holds device arrangements, not
    margins, so the margin-table parser cannot read it.
    """
    if "sect_table" not in vals:
        return []
    lines = text.splitlines()
    try:
        i = next(k for k, ln in enumerate(lines) if ln.startswith("| Sectionalizers |"))
    except StopIteration:
        return ["FINDINGS sectionalizer table is missing"]
    seen = {}
    for ln in lines[i + 2:]:
        m = re.match(r"^\|\s*([^|]+?)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*$", ln)
        if not m:
            break
        seen[m.group(1)] = (int(m.group(2)), int(m.group(3)))
    out = []
    for label, config in SECTIONALIZER_LABELS.items():
        want = (vals["sect_table"][("original", config)], vals["sect_table"][("holdout", config)])
        if label not in seen:
            out.append(f"FINDINGS sectionalizer table: missing row {label!r}")
        elif seen[label] != want:
            out.append(f"FINDINGS sectionalizer table {label}: says {seen[label]}, code says {want}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--emit", action="store_true")
    args = ap.parse_args()

    vals = compute()
    if args.emit:
        for k, v in vals.items():
            print(f"{k:24s} {v if isinstance(v, (int, str)) else f'{v:.4f}'}")
        return 0

    text = README.read_text()
    # Long-form method narrative moved out of the README into docs/. Its
    # numbers are still checked, and it is still scanned for overclaims;
    # required caveats must remain in the README itself.
    _methods = ROOT / "docs" / "METHODS.md"
    claims_text = text + "\n" + (_methods.read_text() if _methods.exists() else "")
    # Quotes are matched against whitespace-normalised text, like FINDINGS:
    # rewrapping a paragraph must not make a correct figure look missing.
    flat_claims = " ".join(claims_text.split())
    failures = []

    for quoted, key, tol, scale in CLAIMS:
        if key not in vals:
            failures.append(f"{key}: not computed (missing artifact)")
            continue
        if quoted not in flat_claims:
            failures.append(f"README no longer contains {quoted!r} ({key})")
            continue
        if flat_claims.count(quoted) > 1:
            failures.append(f"README quotes {quoted!r} {flat_claims.count(quoted)} times; a drift in one copy would hide behind another. Quote enough surrounding text to make it unique ({key})")
            continue
        actual = vals[key]
        if tol is None:
            if str(actual) not in quoted:
                failures.append(f"{key}: README says {quoted!r}, code says {actual!r}")
            continue
        # Same parser as FINDINGS: thousands separators belong to the number.
        claimed = float(re.findall(r"-?\d[\d,]*\.?\d*", quoted)[0].replace(",", ""))
        if abs(claimed - float(actual) * scale) > tol:
            failures.append(
                f"{key}: README says {claimed}, code says {float(actual) * scale:.4f}"
            )

    # The central negative result must not be overstated into a proof.
    body = [
        ln for ln in claims_text.splitlines()
        if not ln.lstrip().startswith(">") and not ln.lstrip().startswith("#")
    ]
    OVERCLAIM = ("proves", "no feeder can", "impossible", "always conservative",
                 "guaranteed", "volt-var always helps",
                 "volt-var raises hosting capacity")
    for ln in body:
        for phrase in OVERCLAIM:
            if phrase in ln.lower():
                failures.append(f"overclaim {phrase!r}: {ln.strip()[:70]!r}")

    # A search that found nothing must say so, and say where it looked.
    if vals["n_below_one"] == 0:
        for required in ("no counterexample", "within the sampled ranges"):
            if required not in " ".join(text.split()).lower():  # wrap-tolerant
                failures.append(f"README must scope the null result: {required!r}")


    # The personal-capacity disclaimer is load-bearing, not decoration: this
    # repo analyses a regulated domain the maintainer works in professionally.
    # Removing it would let the work read as employer output. Guarded here so
    # deleting it breaks the build rather than passing review unnoticed.
    # Compared against whitespace-normalised text: the disclaimer is a wrapped
    # blockquote, so the phrases span line breaks and "> " prefixes and would
    # never match the raw file.
    flat = " ".join(text.replace(">", " ").split())
    for required in (
        "Personal project, not employer work",
        "No non-public, proprietary, customer, or utility-internal data",
    ):
        if required not in flat:
            failures.append(f"README must keep the disclaimer: {required!r}")


    # Prior-art attribution is load-bearing. The literature search reduced the
    # claimed contribution in this repo, and the reduction must survive future
    # edits: deleting the attribution would silently restore an overclaim.
    for required in ("is not a new finding", "SGIP Fast Track screen", "LITERATURE.md",):
        # Normalised like every other phrase check here: a required phrase
        # that wraps across a line break is still present.
        if required.lower() not in " ".join(text.split()).lower():
            failures.append(f"README must keep the prior-art framing: {required!r}")

    # Novelty language outside the retraction/scoped blockquotes. The literature
    # search established that the core mechanisms here are already known.
    # Whitespace-normalised: README prose wraps, so a phrase split across a
    # line break would never match a per-line check. This exact bug hid a
    # terminology error until a guard-injection test exposed it.
    flat_body = " ".join(" ".join(body).split())
    for phrase in ("we discovered", "for the first time", "novel finding",):
        if phrase.lower() in flat_body.lower():
            failures.append(f"novelty overclaim: {phrase!r}")

    # No placeholders in anything a reader sees. A marker left for a number
    # that did not exist yet must fail the build, not ship.
    for doc in ("README.md", "FINDINGS.md", "LITERATURE.md", "docs/METHODS.md",
                "docs/PREREGISTRATION.md", "docs/PREREGISTRATION-SITING.md"):
        path = ROOT / doc
        if path.exists():
            for m in re.finditer(r"\b[A-Z]{3,}_[A-Z_]{3,}\b|\bTODO\b|\bTBD\b|\bXXX\b|\bFIXME\b",
                                 path.read_text()):
                failures.append(f"placeholder {m.group(0)!r} in {doc}")

    failures += check_document(ROOT / "FINDINGS.md", FINDINGS_CLAIMS, vals, "FINDINGS")

    if (ROOT / "docs" / "PREREGISTRATION.md").exists() and "ho_scored" in vals:

        failures += check_document(ROOT / "docs" / "PREREGISTRATION.md", PREREG_CLAIMS, vals, "PREREGISTRATION")

    if (ROOT / "docs" / "PREREGISTRATION-DEVIATION.md").exists() and "dev_reg_n" in vals:
        failures += check_document(ROOT / "docs" / "PREREGISTRATION-DEVIATION.md",
                                   PREREG_DEVIATION_CLAIMS, vals, "PREREGISTRATION-DEVIATION")

    if (ROOT / "docs" / "PREREGISTRATION-SITING.md").exists() and "site_n" in vals:
        failures += check_document(ROOT / "docs" / "PREREGISTRATION-SITING.md",
                                   PREREG_SITING_CLAIMS, vals, "PREREGISTRATION-SITING")
        failures += check_siting_structure(vals)

    failures += check_margin_table((ROOT / "FINDINGS.md").read_text(), vals)

    failures += check_sectionalizer_table((ROOT / "FINDINGS.md").read_text(), vals)

    if failures:
        print(f"{len(failures)} claim(s) drifted:\n")
        for f in failures:
            print(f"  - {f}")
        return 1

    print(f"all {len(CLAIMS)} README and {len(FINDINGS_CLAIMS)} FINDINGS claims match the code")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
