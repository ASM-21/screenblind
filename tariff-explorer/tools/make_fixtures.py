"""Write the URDB-shaped fixture tariffs.

Numbers are synthetic but sit in the range of eastern-PA bundled residential
and small-commercial tariffs circa 2025. The JSON *shape* is the real URDB
record shape so the parser is exercised on the production path.

Run: python tools/make_fixtures.py
"""

from __future__ import annotations

import json
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
SUMMER = {5, 6, 7, 8}  # 0-based Jun-Sep


def flat_schedule(period: int = 0) -> list[list[int]]:
    return [[period] * 24 for _ in range(12)]


def tou_schedule(on_peak_hours: range, weekday: bool) -> list[list[int]]:
    rows = []
    for _ in range(12):
        row = [0] * 24
        if weekday:
            for h in on_peak_hours:
                row[h] = 1
        rows.append(row)
    return rows


def residential_flat() -> dict:
    return {
        "label": "fixture-res-flat",
        "utility": "Fixture Electric (PA)",
        "name": "Residential Service - Single Rate",
        "sector": "Residential",
        "fixedchargefirstmeter": 16.00,
        "fixedchargeunits": "$/month",
        "energyratestructure": [[{"rate": 0.1620, "adj": 0.0130, "unit": "kWh"}]],
        "energyweekdayschedule": flat_schedule(),
        "energyweekendschedule": flat_schedule(),
    }


def residential_tiered() -> dict:
    """Two-block inclining tariff on monthly kWh, single period.

    Synthetic, in the shape of inclining-block residential tariffs: a
    baseline block up to 600 kWh a month and a higher block above it. The
    threshold sits inside the synthetic customer's monthly range (roughly 690
    to 1,220 kWh), so every month bills some energy in the top block.
    """
    return {
        "label": "fixture-res-tiered",
        "utility": "Fixture Electric (synthetic)",
        "name": "Residential Service - Inclining Block",
        "sector": "Residential",
        "fixedchargefirstmeter": 16.00,
        "fixedchargeunits": "$/month",
        "energyratestructure": [[
            {"rate": 0.1220, "adj": 0.0130, "max": 600, "unit": "kWh"},
            {"rate": 0.2320, "adj": 0.0130, "unit": "kWh"},
        ]],
        "energyweekdayschedule": flat_schedule(),
        "energyweekendschedule": flat_schedule(),
    }


def residential_tou() -> dict:
    on_peak = range(14, 20)
    return {
        "label": "fixture-res-tou",
        "utility": "Fixture Electric (PA)",
        "name": "Residential Service - Time of Use",
        "sector": "Residential",
        "fixedchargefirstmeter": 16.00,
        "fixedchargeunits": "$/month",
        "energyratestructure": [
            [{"rate": 0.1220, "adj": 0.0130, "unit": "kWh"}],
            [{"rate": 0.2720, "adj": 0.0130, "unit": "kWh"}],
        ],
        "energyweekdayschedule": tou_schedule(on_peak, weekday=True),
        "energyweekendschedule": tou_schedule(on_peak, weekday=False),
    }


def small_commercial_demand() -> dict:
    flat_months = [1 if m not in SUMMER else 0 for m in range(12)]
    return {
        "label": "fixture-gs-demand",
        "utility": "Fixture Electric (PA)",
        "name": "General Service - Small, Demand Metered",
        "sector": "Commercial",
        "fixedchargefirstmeter": 38.00,
        "fixedchargeunits": "$/month",
        "mincharge": 45.00,
        "minchargeunits": "$/month",
        "energyratestructure": [[{"rate": 0.0980, "adj": 0.0120, "unit": "kWh"}]],
        "energyweekdayschedule": flat_schedule(),
        "energyweekendschedule": flat_schedule(),
        "flatdemandstructure": [
            [{"rate": 14.50}],  # summer
            [{"rate": 11.00}],  # non-summer
        ],
        "flatdemandmonths": flat_months,
        "flatdemandunit": "kW",
    }


def main() -> None:
    FIXTURES.mkdir(parents=True, exist_ok=True)
    for name, builder in [
        ("rate_res_flat.json", residential_flat),
        ("rate_res_tou.json", residential_tou),
        ("rate_res_tiered.json", residential_tiered),
        ("rate_gs_demand.json", small_commercial_demand),
    ]:
        (FIXTURES / name).write_text(json.dumps(builder(), indent=2) + "\n")
        print(f"wrote fixtures/{name}")


if __name__ == "__main__":
    main()
