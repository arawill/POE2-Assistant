import json

from poe2_assistant.mod_database import ModDatabase


def test_mod_database_loads_old_and_desecrated_json(tmp_path) -> None:
    mods_dir = tmp_path / "mods"
    mods_dir.mkdir()
    (mods_dir / "mods.json").write_text(
        json.dumps(
            {
                "stats": [
                    {
                        "id": "explicit.stat_fire_resistance",
                        "canonical_name": "fire_resistance",
                        "trade_stat_id": None,
                        "patterns": ["+#% to Fire Resistance"],
                        "item_classes": ["ring"],
                        "affix_type": "suffix",
                        "value_count": 1,
                        "tiers": [],
                    },
                    {
                        "id": "desecrated.stat_fire_resistance",
                        "canonical_name": "desecrated_fire_resistance",
                        "trade_stat_id": None,
                        "patterns": ["+#% to Fire Resistance"],
                        "item_classes": ["ring"],
                        "source": "desecrated",
                        "is_desecrated": True,
                        "affix_type": None,
                        "value_count": 1,
                        "tiers": [],
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    database = ModDatabase.load(mods_dir)
    normal = database.match("+36% to Fire Resistance", item_class="ring")
    desecrated = database.match("+36% to Fire Resistance", item_class="ring", source="desecrated")

    assert normal is not None
    assert normal[0].id == "explicit.stat_fire_resistance"
    assert desecrated is not None
    assert desecrated[0].id == "desecrated.stat_fire_resistance"
