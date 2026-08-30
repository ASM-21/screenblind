"""Command-line interface.

    tarifflab regimes --sector residential --rate rate_res_flat.json
    tarifflab breakeven --offset 1.0
    tarifflab decompose --sector commercial --rate rate_gs_demand.json
    tarifflab storage --offset 1.0
    tarifflab search-rates --utility "PPL Electric Utilities"
    tarifflab fetch-rate --label <urdb-label>
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import typer

from .billing import Regime
from .scenarios import (
    breakeven_export_rate,
    demand_decomposition,
    load_case,
    regime_sweep,
    storage_sweep,
    utility_revenue_view,
)

app = typer.Typer(add_completion=False, help="DER tariff and net-metering bill simulator.")

COLUMNS = {
    "regimes": [
        "offset",
        "pv_kw",
        "regime",
        "total",
        "savings",
        "savings_pct",
        "self_consumption_frac",
        "trueup_credit",
    ],
}


def _emit(df: pd.DataFrame, out: Path | None, cols: list[str] | None = None) -> None:
    view = df[cols] if cols else df
    typer.echo(view.round(3).to_string(index=False))
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out, index=False)
        typer.echo(f"\nwrote {out}")


@app.command()
def regimes(
    sector: str = "residential",
    rate: str = "rate_res_flat.json",
    export_rate: float = 0.045,
    out: Path | None = None,
) -> None:
    """Annual bill across PV offsets x export compensation regimes."""
    site, schedule = load_case(sector, rate)
    df = regime_sweep(site, schedule, export_rate=export_rate)
    _emit(df, out, COLUMNS["regimes"])


@app.command()
def breakeven(
    sector: str = "residential",
    rate: str = "rate_res_flat.json",
    offset: float = 1.0,
    reference: str = Regime.ANNUAL_TRUEUP_PTC.value,
) -> None:
    """Export price under net billing that leaves the customer whole."""
    site, schedule = load_case(sector, rate)
    x = breakeven_export_rate(site, schedule, offset, reference=Regime(reference))
    typer.echo(f"break-even export rate: ${x:.4f}/kWh")
    typer.echo(f"blended retail:         ${schedule.blended_energy_rate():.4f}/kWh")
    typer.echo(f"price to compare:       ${schedule.effective_price_to_compare():.4f}/kWh")


@app.command()
def decompose(
    sector: str = "commercial",
    rate: str = "rate_gs_demand.json",
    out: Path | None = None,
) -> None:
    """Which bill components PV actually removes."""
    site, schedule = load_case(sector, rate)
    if not schedule.has_demand_charges():
        typer.secho(
            f"note: {schedule.label} has no demand charges, so the demand column is zero",
            fg=typer.colors.YELLOW,
        )
    _emit(demand_decomposition(site, schedule), out)


@app.command()
def storage(
    sector: str = "commercial",
    rate: str = "rate_gs_demand.json",
    offset: float = 1.0,
    mode: str = "peak_shave",
    out: Path | None = None,
) -> None:
    """Bill impact of a behind-the-meter battery."""
    site, schedule = load_case(sector, rate)
    _emit(storage_sweep(site, schedule, offset=offset, mode=mode), out)


@app.command()
def revenue(
    sector: str = "commercial",
    rate: str = "rate_gs_demand.json",
    offset: float = 1.0,
    out: Path | None = None,
) -> None:
    """Utility revenue by regime. A revenue view, not a cost-shift estimate."""
    site, schedule = load_case(sector, rate)
    _emit(utility_revenue_view(site, schedule, offset), out)


@app.command("search-rates")
def search_rates_cmd(
    utility: str,
    sector: str = "Residential",
    limit: int = 25,
    api_key: str | None = None,
) -> None:
    """Look up real tariffs in the OpenEI URDB. Requires network + API key."""
    from .urdb import UrdbError, search_rates

    try:
        items = search_rates(utility, sector=sector, limit=limit, api_key=api_key)
    except UrdbError as exc:
        typer.secho(str(exc), fg=typer.colors.RED)
        raise typer.Exit(1)
    for it in items:
        typer.echo(f"{it.get('label','?'):<28} {it.get('name','')}")


@app.command("fetch-rate")
def fetch_rate_cmd(
    label: str,
    price_to_compare: float | None = None,
    api_key: str | None = None,
) -> None:
    """Fetch and parse one URDB tariff by label. Requires network + API key."""
    from .urdb import UrdbError, fetch_rate

    try:
        schedule = fetch_rate(label, api_key=api_key, price_to_compare=price_to_compare)
    except UrdbError as exc:
        typer.secho(str(exc), fg=typer.colors.RED)
        raise typer.Exit(1)
    typer.echo(f"{schedule.utility} / {schedule.name}")
    typer.echo(f"  fixed        ${schedule.fixed_monthly:.2f}/mo")
    typer.echo(f"  blended rate ${schedule.blended_energy_rate():.4f}/kWh")
    typer.echo(f"  demand       {schedule.has_demand_charges()}")
    if schedule.unsupported:
        typer.secho("  not modeled:", fg=typer.colors.YELLOW)
        for u in schedule.unsupported:
            typer.secho(f"    - {u}", fg=typer.colors.YELLOW)


if __name__ == "__main__":
    app()
