import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from RePoE.parser.poe2 import augments as augments_module
from RePoE.parser.poe2 import base_items as base_items_module
from RePoE.parser.poe2 import get_poe2_modules


class Row(dict):
    """A table row: hashed by its place in the table, as DatRecord is."""

    def __init__(self, rowid, **columns):
        super().__init__(columns)
        self.rowid = rowid

    def __hash__(self):
        return self.rowid


class Table(list):
    """A table with an index on one column, its rows in table order."""

    def __init__(self, column, rows):
        super().__init__(rows)
        self.index = {column: {}}
        for row in rows:
            self.index[column].setdefault(row[column], []).append(row)


def written(module_class, tables, name):
    """The content of the pretty and of the minified file."""
    with tempfile.TemporaryDirectory() as out, redirect_stdout(StringIO()):
        module = module_class(None, out + os.sep, tables, "French", {})
        module.write()
        contents = []
        for extension in (".json", ".min.json"):
            with open(os.path.join(out, name + extension), encoding="utf-8") as file:
                contents.append(json.load(file))
        return contents


def base_item(rowid, item_id, flavour=None):
    return Row(
        rowid,
        Id=item_id,
        InheritsFrom="Currency",
        ModDomain=None,
        ItemClass={"Id": "StackableCurrency"},
        ItemVisualIdentity={"Id": "Art", "DDSFile": "", "Composition": 0},
        Name=item_id,
        Width=1,
        Height=1,
        DropLevel=1,
        FlavourText=flavour,
        Implicit_ModsKeys=[],
        TagsKeys=[],
    )


def export_bases(items, **tables):
    empty = (
        "AttributeRequirements ArmourTypes ShieldTypes Flasks ComponentCharges WeaponTypes CurrencyItems "
        "ItemInherentSkills CharacterSkillDisplayMods ItemSpirit TieredCurrency AbyssBenchTicketTypes "
        "ConquerorsCurrencyTypes"
    ).split()
    rows = {name + ".dat64": tables.get(name, []) for name in empty}
    rows["BaseItemTypes.dat64"] = items
    with patch.object(base_items_module.base_items, "get_cache", return_value={"Currency.it": {"Base": {"tag": []}}}):
        return written(base_items_module.base_items, rows, "base_items")


class BaseItemTexts(unittest.TestCase):
    def test_level_limits_come_from_each_of_the_three_tables(self):
        items = [base_item(i, item_id) for i, item_id in enumerate(("Greater", "Gnawed", "Ancient", "Iron"))]
        contents = export_bases(
            items,
            TieredCurrency=[Row(0, BaseItemType=items[0], MinimumModLevel=44)],
            AbyssBenchTicketTypes=[
                Row(0, BaseItemType=items[1], MinimumModLevel=0, MaximumItemLevel=64),
                Row(1, BaseItemType=items[2], MinimumModLevel=40, MaximumItemLevel=0),
            ],
            ConquerorsCurrencyTypes=[Row(0, BaseItemType=items[3], MinimumModLevel=0, MaximumItemLevel=35)],
        )
        found = {item_id: item["properties"] for item_id, item in contents[1].items()}
        self.assertEqual(
            {
                "Greater": {"modifier_level_min": 44},
                "Gnawed": {"item_level_max": 64},
                "Ancient": {"modifier_level_min": 40},
                "Iron": {"item_level_max": 35},
            },
            found,
        )

    def test_an_item_without_a_limit_has_no_such_field_in_either_file(self):
        for content in export_bases([base_item(0, "Plain")]):
            self.assertNotIn("modifier_level_min", content["Plain"]["properties"])
            self.assertNotIn("item_level_max", content["Plain"]["properties"])

    def test_names_the_flavour_text(self):
        pretty, _ = export_bases([base_item(0, "Shard", flavour={"Id": "ShardFlavour"}), base_item(1, "Plain")])
        self.assertEqual("ShardFlavour", pretty["Shard"]["flavour_text_id"])
        self.assertIsNone(pretty["Plain"]["flavour_text_id"])


def soul_core(rowid, item_id, description=None, socket_bound=False, extra=None):
    return Row(
        rowid,
        BaseItemType={"Id": item_id},
        RequiredLevel=0,
        Type=None,
        Limit=None,
        Description=description,
        IsSocketBound=socket_bound,
        ExtraDescription=extra,
    )


def export_augments(cores, lines):
    stats = Table(
        "SoulCore",
        [
            Row(
                i,
                SoulCore=core,
                StatCategory={"Id": category, "Display": category},
                Stats=[],
                StatsValues=[],
                BondedStats=[],
                BondedStatsValues=[],
            )
            for i, (core, category) in enumerate(lines)
        ],
    )
    tables = {"SoulCores.dat64": cores, "SoulCoreStats.dat64": stats}
    translations = {"stat_descriptions.txt": SimpleNamespace()}
    with patch.object(augments_module.augments, "get_cache", return_value=translations):
        return written(augments_module.augments, tables, "augments")


class AugmentTexts(unittest.TestCase):
    def test_category_order_is_the_order_of_the_table(self):
        core = soul_core(0, "Rune")
        for content in export_augments([core], [(core, "Weapon"), (core, "Caster"), (core, "Armour")]):
            self.assertEqual(["Weapon", "Caster", "Armour"], content["Rune"]["category_order"])
            self.assertEqual(["Armour", "Caster", "Weapon"], list(content["Rune"]["categories"]))

    def test_description_and_socket_bound_only_where_the_game_has_them(self):
        cores = [soul_core(0, "Gaze", description={"Text": "Place into"}), soul_core(1, "Shard", socket_bound=True)]
        for content in export_augments(cores, []):
            self.assertEqual("Place into", content["Gaze"]["description"])
            self.assertNotIn("is_socket_bound", content["Gaze"])
            self.assertIs(True, content["Shard"]["is_socket_bound"])
            self.assertNotIn("description", content["Shard"])

    def test_extra_description_only_where_the_game_has_one(self):
        cores = [soul_core(0, "Aldur", extra={"Text": "Forged by"}), soul_core(1, "Shard")]
        for content in export_augments(cores, []):
            self.assertEqual("Forged by", content["Aldur"]["extra_description"])
            self.assertNotIn("extra_description", content["Shard"])


class ClientStrings(unittest.TestCase):
    def test_the_poe2_modules_write_the_client_strings_by_id(self):
        module = next(m for m in get_poe2_modules() if m.__name__ == "client_strings")
        rows = [{"Id": "ItemDisplayStackSize", "Text": "Stack Size"}, {"Id": "Empty", "Text": ""}]
        for content in written(module, {"ClientStrings.dat64": rows}, "client_strings"):
            self.assertEqual({"ItemDisplayStackSize": "Stack Size", "Empty": ""}, content)


if __name__ == "__main__":
    unittest.main()
