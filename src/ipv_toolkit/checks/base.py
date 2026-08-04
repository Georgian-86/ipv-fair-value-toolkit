"""The reusable check component model.

A check is a small class with one job: look at the IPV context and
return findings. Components register themselves by type name; instances
are declared in config/checks.yml. The analyst workflow for a new rule
is: pick a component, add a YAML entry with parameters, done. Adding a
brand-new component type is one small subclass.
"""
from typing import Callable, Dict, List, Optional

import pandas as pd

REGISTRY: Dict[str, type] = {}


def register(type_name: str) -> Callable[[type], type]:
    def wrap(cls: type) -> type:
        cls.type_name = type_name
        REGISTRY[type_name] = cls
        return cls
    return wrap


class CheckContext:
    """Everything a check may look at for one as-of date."""

    def __init__(self, as_of: str, results: pd.DataFrame,
                 vendor_prices: pd.DataFrame, ipv_cfg: dict,
                 prior_results: Optional[pd.DataFrame] = None):
        self.as_of = as_of
        self.results = results              # this run's ipv_results rows
        self.vendor_prices = vendor_prices  # this run's vendor quotes + age_days
        self.ipv_cfg = ipv_cfg
        self.prior_results = prior_results  # previous run, may be None


class Check:
    """Base component. Subclasses implement run() and return findings as
    dicts with instrument_id (optional) and detail (string)."""

    type_name = "abstract"

    def __init__(self, name: str, severity: float, params: dict,
                 scope: Optional[str] = None):
        self.name = name
        self.severity = float(severity)
        self.params = params or {}
        self.scope = scope

    def scoped(self, results: pd.DataFrame) -> pd.DataFrame:
        if self.scope:
            return results[results["asset_class"] == self.scope]
        return results

    def run(self, ctx: CheckContext) -> List[dict]:  # pragma: no cover
        raise NotImplementedError
