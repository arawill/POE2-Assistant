"""Pretty terminal summaries for currency scans."""

from __future__ import annotations

import time
from pathlib import Path

from .currency import ordered_currency_names


def pretty_currency_name(name: str) -> str:
    return name.replace("_", " ").title()


def format_currency_summary(
    results: dict[str, int],
    previous: dict[str, int] | None = None,
    output_path: str | Path | None = None,
    rescanned: int | None = None,
    reused: int | None = None,
    max_rows: int = 18,
) -> str:
    non_zero = {
        name: amount
        for name, amount in results.items()
        if amount
    }
    changed = _changed_values(results, previous)
    ordered_names = [
        name
        for name in ordered_currency_names(non_zero.keys())
        if name in non_zero
    ]
    ordered_names = sorted(
        ordered_names,
        key=lambda name: (name not in changed, pretty_currency_name(name)),
    )

    lines = [
        "",
        "=" * 64,
        f"{time.strftime('[%H:%M:%S]')} CURRENCIES",
        "-" * 64,
    ]

    stats = []
    if rescanned is not None:
        stats.append(f"OCR {rescanned}")
    if reused is not None:
        stats.append(f"cache {reused}")
    if output_path:
        stats.append(f"guardado en {output_path}")
    if stats:
        lines.append(" | ".join(stats))
        lines.append("-" * 64)

    if not non_zero:
        lines.append("No hay currencies con cantidad > 0.")
    else:
        visible = ordered_names[:max_rows]
        name_width = min(34, max(len(pretty_currency_name(name)) for name in visible))
        for name in visible:
            amount = non_zero[name]
            delta_text = _delta_text(name, amount, previous)
            marker = "*" if name in changed else " "
            lines.append(
                f"{marker} {pretty_currency_name(name):<{name_width}}  {amount:>8}{delta_text}"
            )
        if len(ordered_names) > max_rows:
            lines.append(f"... {len(ordered_names) - max_rows} mas con cantidad > 0")

    lines.append("=" * 64)
    return "\n".join(lines)


def _changed_values(
    results: dict[str, int],
    previous: dict[str, int] | None,
) -> dict[str, tuple[int | None, int]]:
    if previous is None:
        return {name: (None, amount) for name, amount in results.items() if amount}
    changed: dict[str, tuple[int | None, int]] = {}
    for name, amount in results.items():
        old = previous.get(name)
        if old != amount:
            changed[name] = (old, amount)
    return changed


def _delta_text(name: str, amount: int, previous: dict[str, int] | None) -> str:
    if previous is None or name not in previous:
        return "  nuevo"
    delta = amount - previous[name]
    if delta > 0:
        return f"  +{delta}"
    if delta < 0:
        return f"  {delta}"
    return ""
