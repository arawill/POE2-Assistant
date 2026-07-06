"""Known Path of Exile 2 currency names used by the calibrator."""

from __future__ import annotations

from collections.abc import Iterable


DEFAULT_CURRENCY_LIST: list[str] = [
    "orb_of_augmentation",
    "greater_orb_of_augmentation",
    "perfect_orb_of_augmentation",
    "orb_of_transmutation",
    "greater_orb_of_transmutation",
    "perfect_orb_of_transmutation",
    "regal_orb",
    "greater_regal_orb",
    "perfect_regal_orb",
    "exalted_orb",
    "greater_exalted_orb",
    "perfect_exalted_orb",
    "chaos_orb",
    "greater_chaos_orb",
    "perfect_chaos_orb",
    "vaal_orb",
    "orb_of_alchemy",
    "divine_orb",
    "orb_of_chance",
    "orb_of_annulment",
    "artificers_orb",
    "fracturing_orb",
    "hinekoras_lock",
    "mirror_of_kalandra",
    "lesser_jewellers_orb",
    "greater_jewellers_orb",
    "perfect_jewellers_orb",
    "transmutation_shard",
    "regal_shard",
    "artificers_shard",
    "chance_shard",
    "armourers_scrap",
    "blacksmith_whetstone",
    "arcanists_etcher",
    "glassblowers_bauble",
    "gemcutters_prism",
    "scroll_of_wisdom",
]


def ordered_currency_names(configured_names: Iterable[str] | None = None) -> list[str]:
    """Return known currencies first, then any custom names from a config file."""

    ordered = list(DEFAULT_CURRENCY_LIST)
    if configured_names is None:
        return ordered

    seen = set(ordered)
    for name in configured_names:
        if name not in seen:
            ordered.append(name)
            seen.add(name)

    return ordered
