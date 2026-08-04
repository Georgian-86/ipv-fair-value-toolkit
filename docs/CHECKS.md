# The citizen-developer check framework

## The idea

Valuation control rules change far more often than code should. The
framework splits the two: engineers ship a small library of reusable
check components; analysts compose and tune actual rules in
`config/checks.yml`. Adding a rule, retiring one, tightening a
threshold, or scoping a rule to one asset class is a YAML edit, not a
deployment.

```yaml
- name: vendor-dispersion-bonds     # analyst-chosen rule name
  type: dispersion_limit            # which component runs
  severity: 70                      # score its findings carry
  scope: CORP_BOND                  # optional asset class filter
  params:
    max_dispersion_bps: 200         # component parameters
```

## How it works

- Components subclass `Check` and self-register under a type name
  (`src/ipv_toolkit/checks/base.py`). Registration is a one-line
  decorator; the registry is the single catalogue of what exists.
- `load_checks()` turns YAML entries into component instances and fails
  loudly on an unknown type, listing what is available.
- Every component receives the same `CheckContext` (this run's results,
  the aged vendor quotes, the methodology config, the prior run) and
  returns findings; the runner attaches severity bands and persists to
  the findings table, ranked by `v_findings_ranked`.

## Built-in components

| type | question it asks |
|---|---|
| `stale_quote` | did a vendor feed go quiet, and was it excluded? |
| `deviation_vs_consensus` | is the desk marked away beyond tolerance? |
| `dispersion_limit` | do the vendors even agree with each other? |
| `single_source` | is the price observable at all? |
| `level_migration` | did the instrument move between IFRS 13 levels? |

## Adding a new component (engineer path)

```python
from .base import Check, CheckContext, register

@register("adjustment_size")
class AdjustmentSize(Check):
    """Flag any single-instrument adjustment beyond a cap."""
    def run(self, ctx: CheckContext):
        cap = float(self.params["max_abs_usd"])
        return [
            {"instrument_id": r.instrument_id,
             "detail": "adjustment %.0f USD exceeds cap %.0f"
                       % (r.ipv_adjustment_usd, cap)}
            for r in ctx.results.itertuples(index=False)
            if abs(r.ipv_adjustment_usd) > cap
        ]
```

Register it, and every analyst can now instantiate it from YAML with
their own caps and scopes. That composition boundary is the whole
point: code defines capability, configuration defines policy.
