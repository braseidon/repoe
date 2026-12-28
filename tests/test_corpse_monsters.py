import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO

from RePoE.parser.modules.minions import minions
from tests.test_summoned_monsters import PLAYER_MINION, VARIETY, granted_effect


def effect(effect_id, link_row=None):
    stats, values = ([], []) if link_row is None else (["alternate_minion"], [link_row])
    return {**granted_effect(stats, values), "Id": effect_id}


def monster(monster_id, *effects):
    return {**VARIETY, "Id": monster_id, "GrantedEffectsKeys": list(effects)}


# No monster here is a player minion and no player or mercenary skill links one.
SUMMONED_BY_SUMMONED = monster("Metadata/Monsters/SummonedBySummoned", effect("Melee"))
SUMMONED = monster("Metadata/Monsters/Summoned", effect("Deeper", 2))
CORPSE = monster("Metadata/Monsters/Corpse", effect("Melee"), effect("Curse", 1), effect("Nothing", 3))
UNRELATED = monster("Metadata/Monsters/Unrelated", effect("Melee"))


def export(corpses):
    tables = {
        "MonsterVarieties.dat64": [CORPSE, SUMMONED, SUMMONED_BY_SUMMONED, UNRELATED, PLAYER_MINION],
        "ItemisedCorpse.dat64": [{"MonsterVariety": variety} for variety in corpses],
        "SummonedSpecificMonsters.dat64": [
            {"Id": 1, "MonsterVarietiesKey": SUMMONED},
            {"Id": 2, "MonsterVarietiesKey": SUMMONED_BY_SUMMONED},
            {"Id": 3, "MonsterVarietiesKey": None},
        ],
        "DisplayMinionMonsterType.dat64": [],
        "SkillGems.dat64": [],
        "Mods.dat64": [],
        "PassiveSkills.dat64": [],
        "GrantedEffects.dat64": [],
        "MercenarySkills.dat64": [],
    }
    printed = StringIO()
    with tempfile.TemporaryDirectory() as out, redirect_stdout(printed):
        minions(None, out + os.sep, tables, "English", {}).write()
        with open(os.path.join(out, "minions.json")) as f:
            return json.load(f), printed.getvalue()


class CorpseMonstersTest(unittest.TestCase):
    def test_corpse_monsters_and_what_their_skills_summon(self):
        written, printed = export([CORPSE, CORPSE])
        # The corpse monster and the monster its skill summons, not the one that monster's skill summons.
        self.assertEqual(sorted([CORPSE["Id"], SUMMONED["Id"], PLAYER_MINION["Id"]]), list(written))
        self.assertEqual(["Melee", "Curse", "Nothing"], written[CORPSE["Id"]]["granted_effects"])
        # A link to a row with no monster is reported once, however many corpses share the skill.
        self.assertEqual(1, printed.count("Nothing: alternate_minion 3"))


if __name__ == "__main__":
    unittest.main()
