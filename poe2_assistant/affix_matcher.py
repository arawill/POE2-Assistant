"""Match parsed modifier lines against local stat patterns."""

from __future__ import annotations

from .item_normalizer import canonicalize_mod_text
from .mod_database import ModDatabase, tier_for_value


def match_modifiers(
    modifier_lines: list[str],
    mod_database: ModDatabase,
    item_class: str | None = None,
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    matched: list[dict[str, object]] = []
    unmatched: list[dict[str, object]] = []

    for raw_text in modifier_lines:
        normalized_text = canonicalize_mod_text(raw_text)
        match = mod_database.match(normalized_text, item_class=item_class)
        if match is None:
            unmatched.append(
                {
                    "raw_text": raw_text,
                    "normalized_text": normalized_text,
                    "reason": "no_matching_stat_pattern",
                }
            )
            continue

        stat, values = match
        primary_value = values[0] if values else None
        matched.append(
            {
                "raw_text": raw_text,
                "normalized_text": normalized_text,
                "stat_id": stat.id,
                "trade_stat_id": stat.trade_stat_id,
                "canonical_name": stat.canonical_name,
                "values": [int(value) if float(value).is_integer() else value for value in values],
                "affix_type": stat.affix_type,
                "tier": tier_for_value(stat, primary_value),
                "confidence": 0.84,
            }
        )

    return matched, unmatched
