"""Evidence registry for one agent run.

Every fact a tool returns is registered under a stable reference
(TXN:<id>, IND:<id>, POL:<chunk>, EVD:<chunk>, CUST:<ref>, MET:<name>, WL:<ref>).
The report may only cite references in this registry, which is how
citations are proven to point at data the agent actually retrieved.
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Evidence:
    ref: str
    kind: str                 # transaction | indicator | policy | evidence | customer | metric | watchlist
    label: str
    data: dict[str, Any] = field(default_factory=dict)
    text: str | None = None   # passage text for policy/evidence refs (quotes are checked against it)
    link: dict[str, Any] = field(default_factory=dict)  # how the UI opens it

    def numbers(self) -> list[float]:
        out: list[float] = []

        def walk(v: Any) -> None:
            if isinstance(v, bool):
                return
            if isinstance(v, int | float):
                out.append(float(v))
            elif isinstance(v, dict):
                for x in v.values():
                    walk(x)
            elif isinstance(v, list | tuple):
                for x in v:
                    walk(x)

        walk(self.data)
        return out


class EvidenceRegistry:
    def __init__(self) -> None:
        self.items: dict[str, Evidence] = {}

    def add(self, ev: Evidence) -> str:
        self.items.setdefault(ev.ref, ev)
        return ev.ref

    def get(self, ref: str) -> Evidence | None:
        return self.items.get(ref.strip())

    def __contains__(self, ref: str) -> bool:
        return ref.strip() in self.items

    def __len__(self) -> int:
        return len(self.items)
