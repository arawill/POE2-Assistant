from pathlib import Path

from poe2_assistant.item_clipboard_parser import debug_parse_clipboard_item, parse_clipboard_item


FIXTURES = Path(__file__).parent / "fixtures" / "items"


def read_fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_normal_rare_item_keeps_grouped_modifiers() -> None:
    item = parse_clipboard_item(read_fixture("normal_rare.txt"))

    assert item["item_class_raw"] == "Boots"
    assert item["rarity"] == "rare"
    assert item["name"] == "Empyrean League"
    assert item["base_type"] == "Sandsworn Sandals"
    assert item["quality"] == {"value": 20, "augmented": True}
    assert item["requirements"]["level"] == 75  # type: ignore[index]
    assert item["requirements"]["int"] == 101  # type: ignore[index]

    modifiers = item["explicit_modifiers"]
    assert len(modifiers) == 2
    assert modifiers[0]["modifier_name"] == "Seraphim's"  # type: ignore[index]
    assert len(modifiers[0]["stats"]) == 2  # type: ignore[index]
    assert modifiers[0]["stats"][0]["values"][0] == {"value": 42, "min": 39, "max": 42}  # type: ignore[index]


def test_rune_modifier_is_separate_from_explicit_modifiers() -> None:
    item = parse_clipboard_item(read_fixture("rune_item.txt"))

    assert item["rune_modifiers"] == [
        {
            "raw_text": "5% increased Movement Speed (rune)",
            "text": "5% increased Movement Speed",
            "source": "rune",
        }
    ]
    assert len(item["explicit_modifiers"]) == 1  # type: ignore[arg-type]


def test_revealed_desecrated_modifier_is_preserved() -> None:
    item = parse_clipboard_item(read_fixture("desecrated_revealed.txt"))

    assert item["has_desecrated_modifier"] is True
    assert item["unrevealed_desecrated_modifier"] is False
    assert len(item["desecrated_modifiers"]) == 1  # type: ignore[arg-type]
    desecrated = item["desecrated_modifiers"][0]  # type: ignore[index]
    assert desecrated["source"] == "desecrated"
    assert desecrated["affix_type"] == "prefix"
    assert desecrated["tier"] == 3
    assert desecrated["raw_header"].startswith("{ Desecrated Prefix Modifier")
    assert desecrated["stats"][0]["database_match"] is False
    assert desecrated["stats"][0]["stat_id"] is None


def test_unrevealed_desecrated_modifier_sets_flag() -> None:
    item = parse_clipboard_item(read_fixture("desecrated_unrevealed.txt"))

    assert item["has_desecrated_modifier"] is True
    assert item["unrevealed_desecrated_modifier"] is True
    assert any(
        modifier["modifier_name"] == "Unrevealed Desecrated Modifier"
        for modifier in item["desecrated_modifiers"]  # type: ignore[union-attr]
    )


def test_unknown_desecrated_modifier_keeps_lines_even_without_database_match() -> None:
    item = parse_clipboard_item(read_fixture("desecrated_unknown.txt"))

    modifier = item["desecrated_modifiers"][0]  # type: ignore[index]
    assert modifier["modifier_name"] == "Unknown Local Horror"
    assert modifier["lines"] == ["Cannot be Frozen", "10% increased Rarity of Items found"]
    assert modifier["stats"][0]["text"] == "Cannot be Frozen"
    assert modifier["stats"][0]["database_match"] is False


def test_multiline_modifier_keeps_all_stats() -> None:
    item = parse_clipboard_item(read_fixture("multiline_modifier.txt"))
    modifier = item["explicit_modifiers"][0]  # type: ignore[index]

    assert modifier["lines"] == [
        "42(39-42)% increased Energy Shield",
        "+100(95-136) to Stun Threshold",
    ]
    assert len(modifier["stats"]) == 2


def test_unknown_header_is_conserved() -> None:
    item = parse_clipboard_item(read_fixture("unknown_header.txt"))
    modifier = item["explicit_modifiers"][0]  # type: ignore[index]

    assert modifier["source"] == "unknown"
    assert modifier["affix_type"] == "unknown"
    assert modifier["raw_header"] == '{ Experimental Modifier "Unmapped Shape" }'
    assert modifier["lines"] == ["+12(10-15) to Strength"]


def test_debug_payload_contains_classification_and_result() -> None:
    diagnostic = debug_parse_clipboard_item(read_fixture("desecrated_revealed.txt"))

    assert diagnostic["headers_detected"]
    assert diagnostic["line_classifications"]
    assert diagnostic["result"]["has_desecrated_modifier"] is True  # type: ignore[index]
