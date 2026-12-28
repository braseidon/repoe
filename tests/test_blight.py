import json
import os
import tempfile
import unittest

from RePoE.parser.modules.blight import blight

OIL_A = {"Id": "Metadata/Items/Currency/Mushrune1"}
OIL_B = {"Id": "Metadata/Items/Currency/Mushrune2"}


def stat(stat_id):
    return {"Id": stat_id}


def recipe(recipe_id, mod=None, passive=None):
    return {
        "Id": recipe_id,
        "BlightCraftingTypesKey": {"Id": "Ring"},
        "BlightCraftingItemsKeys": [{"Oil": OIL_B}, {"Oil": OIL_A}, {"Oil": OIL_B}],
        "BlightCraftingResultsKey": {"Id": recipe_id, "Mod": mod, "PassiveSkill": passive},
    }


def tower(tower_id, upgrades=(), key=None, keys=(), keys2=()):
    return {
        "Id": tower_id,
        "Name": tower_id,
        "Tier": "I",
        "Description": "",
        "Icon": "",
        "NextUpgradeOptions": [{"Id": upgrade} for upgrade in upgrades],
        "StatsKey": None if key is None else stat(key),
        "StatsKeys": [stat(k) for k in keys],
        "StatsKeys2": [stat(k) for k in keys2],
    }


def export(recipes=(), towers=()):
    tables = {
        "BlightCraftingRecipes.dat64": list(recipes),
        "BlightCraftingItems.dat64": [{"Oil": OIL_A, "Tier": 1, "UseType": 0, "NameShort": "Clear"}],
        "BlightTowers.dat64": list(towers),
    }
    with tempfile.TemporaryDirectory() as out:
        blight(None, out + os.sep, tables, "English", {}).write()
        files = {}
        for name in ("blight_crafting_recipes", "blight_crafting_items", "blight_towers"):
            with open(os.path.join(out, name + ".json")) as f:
                files[name] = json.load(f)
        return files


class TestBlight(unittest.TestCase):
    def test_recipes_keep_oil_order_and_name_one_result(self):
        passive = {"Id": "notable", "PassiveSkillGraphId": 7, "Name": "Notable"}
        files = export(recipes=[recipe("ring", mod={"Id": "Mod1"}), recipe("amulet", passive=passive)])

        ring = files["blight_crafting_recipes"]["ring"]
        self.assertEqual(ring["oils"], [OIL_B["Id"], OIL_A["Id"], OIL_B["Id"]])
        self.assertEqual((ring["mod"], ring["passive"]), ("Mod1", None))
        amulet = files["blight_crafting_recipes"]["amulet"]
        self.assertEqual(
            (amulet["mod"], amulet["passive"]), (None, {"id": "notable", "graph_id": 7, "name": "Notable"})
        )
        self.assertEqual(
            files["blight_crafting_items"], {OIL_A["Id"]: {"tier": 1, "use_type": 0, "name_short": "Clear"}}
        )

    def test_a_result_with_neither_or_both_of_mod_and_passive_fails(self):
        passive = {"Id": "notable", "PassiveSkillGraphId": 7, "Name": "Notable"}
        for row in (recipe("neither"), recipe("both", mod={"Id": "Mod1"}, passive=passive)):
            with self.subTest(row["Id"]), self.assertRaisesRegex(ValueError, "exactly one of Mod and PassiveSkill"):
                export(recipes=[row])

    def test_tower_stats_merge_all_three_columns_once_each_in_order(self):
        files = export(towers=[tower("t1", upgrades=["t2"], key="c", keys=["a", "c"], keys2=["b", "a"]), tower("t2")])

        self.assertEqual(files["blight_towers"]["t1"]["stats"], ["c", "a", "b"])
        self.assertEqual(files["blight_towers"]["t1"]["upgrades"], ["t2"])
        self.assertEqual(files["blight_towers"]["t2"]["stats"], [])


if __name__ == "__main__":
    unittest.main()
