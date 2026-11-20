import json
import unittest

from RePoE.model import gems, mercenary_minions, minions
from RePoE.parser.summoned_monsters import minion_entry, minion_monsters, minion_varieties, summoned_varieties

RESISTANCES = {
    "Id": "MapBoss",
    "FireNormal": 15,
    "ColdNormal": 15,
    "LightningNormal": 15,
    "ChaosNormal": 7,
    "FireCruel": 30,
    "ColdCruel": 30,
    "LightningCruel": 30,
    "ChaosCruel": 20,
    "FireMerciless": 40,
    "ColdMerciless": 40,
    "LightningMerciless": 40,
    "ChaosMerciless": 25,
}
MONSTER_TYPE = {
    "Id": "SkeletonMapBoss",
    "Accuracy": 100,
    "IsPlayerMinion": False,
    "Armour": 50,
    "Evasion": 0,
    "EnergyShield": 0,
    "DamageSpread": 20,
    "Resistances": RESISTANCES,
    "AltLife1": False,
    "AltLife2": False,
    "BaseDamageIgnoresAttackSpeed": False,
}
VARIETY = {
    "Id": "Metadata/Monsters/Skeletons/MapSkeletonBossMeleeStandalone",
    "Name": "Pagan Bishop of Agony",
    "LifeMultiplier": 400,
    "DamageMultiplier": 187,
    "AttackSpeed": 1605,
    "MonsterTypesKey": MONSTER_TYPE,
    "ModsKeys": [{"Id": "MonsterMapBoss"}],
    "ModsKeys2": [],
    "Special_ModsKeys": [],
    "TagsKeys": [{"Id": "skeleton"}],
    "GrantedEffectsKeys": [{"Id": "Melee"}, {"Id": "CurseNova"}],
}
PLAYER_MINION = {
    **VARIETY,
    "Id": "Metadata/Monsters/BoneGolem/BoneGolem",
    "MonsterTypesKey": {**MONSTER_TYPE, "IsPlayerMinion": True},
}
UNTYPED = {**VARIETY, "Id": "Metadata/Monsters/NoType", "MonsterTypesKey": None}


def granted_effect(stats, values):
    stat_set = {"ConstantStats": [{"Id": s} for s in stats], "ConstantStatsValues": values}
    return {"Id": "SSMPaganBishopMercenary", "StatSet1": stat_set, "StatSet2": []}


class SummonedVarietiesTest(unittest.TestCase):
    links = {
        "DisplayMinionMonsterType.dat64": {},
        "SummonedSpecificMonsters.dat64": {671: {"MonsterVarietiesKey": VARIETY}},
    }

    def test_alternate_minion_resolves_its_variety(self):
        found = summoned_varieties(
            granted_effect(["summon_specific_monsters_in_front_offset", "alternate_minion"], [10, 671]), self.links
        )
        self.assertEqual([("alternate_minion", 671, VARIETY)], found)

    def test_a_value_with_no_row_raises(self):
        with self.assertRaises(ValueError):
            summoned_varieties(granted_effect(["alternate_minion"], [999]), self.links)

    def test_a_row_with_no_monster_raises_without_a_skipped_list(self):
        links = {**self.links, "SummonedSpecificMonsters.dat64": {7: {"MonsterVarietiesKey": None}}}
        with self.assertRaises(ValueError):
            summoned_varieties(granted_effect(["alternate_minion"], [7]), links)

    def test_a_row_with_no_monster_goes_to_the_skipped_list(self):
        links = {**self.links, "SummonedSpecificMonsters.dat64": {7: {"MonsterVarietiesKey": None}}}
        skipped = []
        found = summoned_varieties(granted_effect(["alternate_minion"], [7]), links, skipped)
        self.assertEqual([], found)
        self.assertEqual([("SSMPaganBishopMercenary", "alternate_minion", 7)], skipped)


class MinionVarietiesTest(unittest.TestCase):
    links = {
        "DisplayMinionMonsterType.dat64": {},
        "SummonedSpecificMonsters.dat64": {671: {"MonsterVarietiesKey": VARIETY}, 7: {"MonsterVarietiesKey": None}},
    }

    def test_player_minions_and_link_reached_varieties(self):
        found, skipped = minion_varieties(
            [VARIETY, PLAYER_MINION, UNTYPED],
            [granted_effect(["alternate_minion"], [671]), granted_effect(["alternate_minion"], [7])],
            self.links,
        )
        # VARIETY is not a player minion: a link brings it in. UNTYPED has neither.
        self.assertEqual([PLAYER_MINION["Id"], VARIETY["Id"]], list(found))
        self.assertEqual([("SSMPaganBishopMercenary", "alternate_minion", 7)], skipped)

    def test_a_player_minion_needs_no_link(self):
        found, _ = minion_varieties([VARIETY, PLAYER_MINION], [], self.links)
        self.assertEqual([PLAYER_MINION["Id"]], list(found))
        minions.Model({key: minion_entry(variety) for key, variety in found.items()})


class GemsModelTest(unittest.TestCase):
    links = {"DisplayMinionMonsterType.dat64": {7: {"MonsterVarietiesKey": PLAYER_MINION}}}

    def gem(self, **extra):
        return {
            "color": "r",
            "is_support": False,
            "per_level": {},
            "stat_translation_file": "skill_stat_descriptions.txt",
            "static": {"quality_stats": []},
            **extra,
        }

    def test_minion_monsters_is_written_only_where_set(self):
        effect = granted_effect(["display_minion_monster_type"], [7])
        summoned = minion_monsters(effect, {**self.links, "SummonedSpecificMonsters.dat64": {}}, [])
        dumped = json.loads(
            gems.Model({"Summon": self.gem(minion_monsters=summoned), "Plain": self.gem()}).model_dump_json()
        )
        self.assertEqual(
            [
                {
                    "stat_id": "display_minion_monster_type",
                    "stat_value": 7,
                    "monster_variety": "Metadata/Monsters/BoneGolem/BoneGolem",
                    "name": "Pagan Bishop of Agony",
                    "life_multiplier": 400,
                    "is_player_minion": True,
                }
            ],
            dumped["Summon"]["minion_monsters"],
        )
        self.assertNotIn("minion_monsters", dumped["Plain"])


class MinionEntryTest(unittest.TestCase):
    def test_columns_as_stored(self):
        entry = minion_entry(VARIETY)
        mercenary_minions.Model({VARIETY["Id"]: entry})
        self.assertEqual(
            (400, 187, 1605), (entry["life_multiplier"], entry["damage_multiplier"], entry["attack_speed"])
        )
        self.assertEqual(["MonsterMapBoss"], entry["mods"])
        self.assertEqual(["Melee", "CurseNova"], entry["granted_effects"])
        self.assertEqual(50, entry["monster_type"]["armour"])
        self.assertEqual(20, entry["monster_type"]["damage_spread"])
        resistances = entry["monster_type"]["resistances"]
        self.assertEqual(
            ("MapBoss", 7, 30, 40),
            (
                resistances["id"],
                resistances["chaos_normal"],
                resistances["fire_cruel"],
                resistances["lightning_merciless"],
            ),
        )
        self.assertEqual(25, resistances["chaos_merciless"])


if __name__ == "__main__":
    unittest.main()
