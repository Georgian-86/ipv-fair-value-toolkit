"""Built-in check components. Each is deliberately small: the value is
in the shared model (registry + YAML instances), not in any one check."""
from typing import List

from .base import Check, CheckContext, register


@register("stale_quote")
class StaleQuote(Check):
    """A vendor quote older than its asset class staleness window was
    excluded from consensus. Surfaced so a dead feed is never silent."""

    def run(self, ctx: CheckContext) -> List[dict]:
        out = []
        max_age = ctx.ipv_cfg["staleness"]["max_age_days"]
        klass_by_iid = dict(zip(ctx.results["instrument_id"],
                                ctx.results["asset_class"]))
        for row in ctx.vendor_prices.itertuples(index=False):
            klass = klass_by_iid.get(row.instrument_id)
            if klass is None:
                continue
            if self.scope and klass != self.scope:
                continue
            if row.age_days > max_age[klass]:
                out.append({
                    "instrument_id": row.instrument_id,
                    "detail": "%s quote from %s is %d days old (window %d); "
                              "excluded from consensus"
                              % (row.source, row.quote_date,
                                 int(row.age_days), max_age[klass]),
                })
        return out


@register("deviation_vs_consensus")
class DeviationVsConsensus(Check):
    """Desk mark beyond the IPV tolerance: the headline variance check."""

    def run(self, ctx: CheckContext) -> List[dict]:
        out = []
        for row in self.scoped(ctx.results).itertuples(index=False):
            if row.breach:
                out.append({
                    "instrument_id": row.instrument_id,
                    "detail": "mark %.4f vs consensus %.4f: deviation %+.1f bps "
                              "breaches %.0f bps; IPV adjustment %.2f USD"
                              % (row.desk_mark, row.consensus,
                                 row.deviation_bps, row.tolerance_bps,
                                 row.ipv_adjustment_usd),
                })
        return out


@register("dispersion_limit")
class DispersionLimit(Check):
    """Vendors disagree with each other beyond the configured limit; a
    consensus built on a shouting match deserves scrutiny."""

    def run(self, ctx: CheckContext) -> List[dict]:
        limit = float(self.params["max_dispersion_bps"])
        out = []
        for row in self.scoped(ctx.results).itertuples(index=False):
            if row.dispersion_bps is not None and row.dispersion_bps > limit:
                out.append({
                    "instrument_id": row.instrument_id,
                    "detail": "vendor dispersion %.0f bps exceeds %.0f bps "
                              "across %d fresh sources"
                              % (row.dispersion_bps, limit, row.fresh_sources),
                })
        return out


@register("single_source")
class SingleSource(Check):
    """Fewer fresh sources than the floor: the price is barely observable
    and the instrument is a Level 3 candidate by construction."""

    def run(self, ctx: CheckContext) -> List[dict]:
        floor = int(self.params.get("min_sources", 2))
        out = []
        for row in self.scoped(ctx.results).itertuples(index=False):
            if row.fresh_sources < floor:
                out.append({
                    "instrument_id": row.instrument_id,
                    "detail": "%d fresh source(s) against a floor of %d; "
                              "classified Level %d"
                              % (row.fresh_sources, floor, row.level),
                })
        return out


@register("level_migration")
class LevelMigration(Check):
    """Instrument changed fair value hierarchy level since the prior run.
    Migrations are disclosure events and should never pass unnoticed."""

    def run(self, ctx: CheckContext) -> List[dict]:
        if ctx.prior_results is None or ctx.prior_results.empty:
            return []
        prev = dict(zip(ctx.prior_results["instrument_id"],
                        ctx.prior_results["level"]))
        out = []
        for row in self.scoped(ctx.results).itertuples(index=False):
            before = prev.get(row.instrument_id)
            if before is not None and int(before) != int(row.level):
                out.append({
                    "instrument_id": row.instrument_id,
                    "detail": "fair value hierarchy migration Level %d -> "
                              "Level %d since prior run" % (before, row.level),
                })
        return out
