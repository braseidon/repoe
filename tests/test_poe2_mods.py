import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from PyPoE.poe.poe2constants import MOD_DOMAIN, MOD_GENERATION_TYPE

from RePoE.parser.poe2 import mods as mods_module


class Row(dict):
    """A table row: hashed by its place in the table, as DatRecord is."""

    def __init__(self, rowid, **columns):
        super().__init__(columns)
        self.rowid = rowid

    def __hash__(self):
        return self.rowid


def mod(rowid, mod_id, radius_jewel_type):
    return Row(
        rowid,
        Id=mod_id,
        Domain=MOD_DOMAIN.MISC,
        Level=1,
        Stats=[],
        Name="",
        ModType={"Name": mod_id},
        GenerationType=MOD_GENERATION_TYPE.PREFIX,
        Families=[],
        SpawnWeight_Tags=[],
        SpawnWeight_Values=[],
        GenerationWeight=[],
        GrantedEffectsPerLevel=[],
        Tags=[],
        ImplicitTags=[],
        CraftingItemClassRestrictions=[],
        RadiusJewelType=radius_jewel_type,
    )


def export(*rows):
    """The content of the pretty and of the minified file."""
    tables = {
        "GoldModPrices.dat64": SimpleNamespace(index={"Mod": {}}),
        "ModGrantedSkills.dat64": [],
        "Mods.dat64": rows,
    }
    with (
        tempfile.TemporaryDirectory() as out,
        redirect_stdout(StringIO()),
        patch.object(mods_module, "install_data_dependant_quantifiers"),
        patch.object(mods_module, "get_translation", return_value=SimpleNamespace(lines=["+1 to a stat"])),
        patch.object(mods_module.mods, "get_cache"),
    ):
        mods_module.mods(None, out + os.sep, tables, "English", {}).write()
        contents = []
        for name in ("mods.json", "mods.min.json"):
            with open(os.path.join(out, name), encoding="utf-8") as file:
                contents.append(json.load(file))
        return contents


class RadiusJewelType(unittest.TestCase):
    def test_names_the_passives_that_grant_the_stats(self):
        for content in export(mod(0, "JewelRadiusArmour", 1), mod(1, "JewelRadiusAxeSpeed", 2)):
            self.assertEqual("small", content["JewelRadiusArmour"]["radius_jewel_type"])
            self.assertEqual("notable", content["JewelRadiusAxeSpeed"]["radius_jewel_type"])

    def test_other_mods_have_no_such_field_in_either_file(self):
        for content in export(mod(0, "JewelRadiusMediumSize", 3)):
            self.assertNotIn("radius_jewel_type", content["JewelRadiusMediumSize"])

    def test_an_unknown_value_stops_the_export(self):
        with self.assertRaises(KeyError):
            export(mod(0, "JewelRadiusArmour", 4))


if __name__ == "__main__":
    unittest.main()
