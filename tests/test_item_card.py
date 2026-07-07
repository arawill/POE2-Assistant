from __future__ import annotations

import copy
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel

from poe2_assistant.overlay.item_card import ItemCard


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def _all_text(widget: ItemCard) -> str:
    return "\n".join(label.text() for label in widget.findChildren(QLabel))


def _sample_report() -> dict:
    return {
        "item": {
            "item_class": "helmet",
            "rarity": "rare",
            "name": "Spirit Glance",
            "base_type": "Ancestral Tiara",
            "item_level": 82,
            "quality": {"value": 20, "augmented": True},
            "requirements": {"level": 75, "str": None, "dex": None, "int": 101},
            "defences": {
                "armour": None,
                "evasion": None,
                "energy_shield": {"value": 227, "augmented": True},
                "block": None,
            },
            "sockets": ["S"],
            "rune_modifiers": [{"text": "5% increased Movement Speed", "source": "rune"}],
            "implicit_modifiers": [{"text": "+10% to all Resistances"}],
            "explicit_modifiers": [
                {
                    "affix_type": "prefix",
                    "source": "normal",
                    "modifier_name": "Seraphim's",
                    "tier": 1,
                    "raw_header": "{ Prefix Modifier \"Seraphim's\" (Tier: 1) }",
                    "lines": [
                        "42(39-42)% increased Energy Shield",
                        "+100(95-136) to Stun Threshold",
                    ],
                    "stats": [
                        {"text": "42% increased Energy Shield"},
                        {"text": "+100 to Stun Threshold"},
                    ],
                },
                {
                    "affix_type": "suffix",
                    "source": "normal",
                    "modifier_name": "of the Ice",
                    "tier": 2,
                    "stats": [{"text": "+40% to Cold Resistance"}],
                },
                {
                    "affix_type": "suffix",
                    "source": "desecrated",
                    "tier": 3,
                    "raw_header": "{ Desecrated Suffix Modifier }",
                    "lines": ["+12% to Fire Resistance"],
                    "stats": [{"text": "+12% to Fire Resistance"}],
                    "unrevealed": False,
                },
            ],
            "desecrated_modifiers": [
                {
                    "affix_type": "suffix",
                    "source": "desecrated",
                    "tier": 3,
                    "raw_header": "{ Desecrated Suffix Modifier }",
                    "lines": ["+12% to Fire Resistance"],
                    "stats": [{"text": "+12% to Fire Resistance"}],
                    "unrevealed": False,
                }
            ],
            "unmatched_modifiers": [{"text": "Unknown local stat"}],
            "parse_warnings": ["example warning"],
            "corrupted": True,
        }
    }


def test_item_card_sections_stats_tiers_and_desecrated() -> None:
    _app()
    card = ItemCard()
    report = _sample_report()

    card.update_item(report)
    text = _all_text(card)

    assert "CABECERA" in text
    assert "RARE HELMET" in text
    assert "Spirit Glance" in text
    assert "Ancestral Tiara" in text
    assert "Item Level: 82" in text
    assert "Required Level: 75" in text
    assert "Energy Shield: 227 augmented" in text
    assert "+10% to all Resistances" in text
    assert "42% increased Energy Shield" in text
    assert "+100 to Stun Threshold (T1)" in text
    assert "+40% to Cold Resistance (T2)" in text
    assert text.count("[DESECRATED] +12% to Fire Resistance (T3)") == 1
    assert "Sockets: S" in text
    assert "Rune: 5% increased Movement Speed" in text
    assert "Sin base local: Unknown local stat" in text
    assert "Warning: example warning" in text
    assert "Seraphim" not in text


def test_item_card_unrevealed_desecrated_and_buttons_do_not_mutate_report() -> None:
    app = _app()
    card = ItemCard()
    report = _sample_report()
    report["item"]["explicit_modifiers"] = []
    report["item"]["desecrated_modifiers"] = [
        {
            "affix_type": "prefix",
            "source": "desecrated",
            "tier": None,
            "lines": [],
            "stats": [],
            "unrevealed": True,
        }
    ]
    original = copy.deepcopy(report)
    prompts = []
    card.ask_clanker_requested.connect(prompts.append)

    card.update_item(report)
    card.copy_summary()
    summary = app.clipboard().text()
    card.copy_json()
    copied_json = app.clipboard().text()
    card.ask_clanker()

    text = _all_text(card)
    assert "[DESECRATED] MOD SIN REVELAR" in text
    assert "(T" not in text
    assert "Spirit Glance" in summary
    assert '"Spirit Glance"' in copied_json
    assert prompts and "Spirit Glance" in prompts[0]
    assert report == original
