"""Check loading: YAML instances -> registered components -> findings."""
from typing import List

from . import builtin  # noqa: F401  (imports register the built-in types)
from .base import REGISTRY, Check, CheckContext


class UnknownCheckType(ValueError):
    pass


def load_checks(cfg: dict) -> List[Check]:
    checks = []
    for entry in cfg["checks"]:
        type_name = entry["type"]
        cls = REGISTRY.get(type_name)
        if cls is None:
            raise UnknownCheckType(
                "unknown check type %r; registered: %s"
                % (type_name, sorted(REGISTRY)))
        checks.append(cls(name=entry["name"],
                          severity=entry["severity"],
                          params=entry.get("params") or {},
                          scope=entry.get("scope")))
    return checks


def run_checks(checks: List[Check], ctx: CheckContext) -> List[dict]:
    findings = []
    for check in checks:
        for f in check.run(ctx):
            findings.append({
                "check_name": check.name,
                "check_type": check.type_name,
                "severity": check.severity,
                "instrument_id": f.get("instrument_id"),
                "detail": f["detail"],
            })
    return findings
