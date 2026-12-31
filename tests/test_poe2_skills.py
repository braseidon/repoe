import unittest

from RePoE.parser.poe2.skills import GemConverter

DAMAGE = {"Id": "spell_minimum_base_fire_damage"}
TICK_RATE = {"Id": "fire_djinn_flame_rune_tick_rate_ms"}
COMMANDABLE = {"Id": "is_commandable_skill"}
DAMAGE_VALUE = {"Id": "DamageValue", "Multiplier": 0.25}


class NoTranslations:
    def get_translation(self, *args, **kwargs):
        raise LookupError("no translations in this test")


def stat_set(id, implicit=(), ignored=(), effectiveness=(1.0, 0.0, 0.0)):
    return {
        "Id": id,
        "Label": None,
        "ImplicitStats": list(implicit),
        "ConstantStats": [],
        "ConstantStatsValues": [],
        "IgnoredStats": list(ignored),
        "BaseEffectiveness": effectiveness[0],
        "IncrementalEffectiveness": effectiveness[1],
        "DamageIncrementalEffectiveness": effectiveness[2],
    }


def row(gess, level, actor_level, damage=None, tick_rate=None):
    return {
        "StatSet": gess,
        "GemLevel": level,
        "ActorLevel": actor_level,
        "BaseMultiplier": 0,
        "SpellCritChance": 0,
        "AttackCritChance": 0,
        "FloatStats": [] if damage is None else [DAMAGE],
        "BaseResolvedValues": [] if damage is None else [damage],
        "FloatStatsValues": [] if damage is None else [0.8],
        "InterpolationBases": [] if damage is None else [DAMAGE_VALUE],
        "AdditionalStats": [] if tick_rate is None else [TICK_RATE],
        "AdditionalStatsValues": [] if tick_rate is None else [tick_rate],
        "AdditionalFlags": [],
        "StatInterpolations": ([] if damage is None else [3]) + ([] if tick_rate is None else [2]),
    }


def level_row(level, actor_level):
    return {
        "Level": level,
        "ActorLevel": actor_level,
        "Cooldown": 0,
        "StoredUses": 0,
        "CostMultiplier": 100,
        "CostAmounts": [],
        "AttackSpeedMultiplier": 0,
        "AttackTime": 0,
        "Unknown6": 0,
        "VaalSouls": 0,
        "Reservation": 0,
        "ReservationMultiplier": 100,
    }


def convert(sets, rows, minion_type=None, level_rows=(), is_support=False):
    converter = GemConverter.__new__(GemConverter)
    converter.gepls = {"Skill": list(level_rows)}
    converter.gesspls = {}
    for r in rows:
        converter.gesspls.setdefault(r["StatSet"]["Id"], []).append(r)
    converter.granted_effect_quality_stats = {}
    converter.language = "English"
    converter._get_translation_file = lambda granted_effect, i: ("skill_stat_descriptions.txt", NoTranslations())
    return converter.convert_skill(
        {
            "Id": "Skill",
            "IsSupport": is_support,
            "CostTypes": [],
            "SupportGemLetter": "",
            "SupportsGemsOnly": False,
            "AllowedActiveSkillTypes": [],
            "ExcludedActiveSkillTypes": [],
            "AddedActiveSkillTypes": [],
            "AddedMinionActiveSkillTypes": [],
            "ActiveSkill": None,
            "MinionType": minion_type,
            "StatSet": sets[0],
            "AdditionalStatSets": sets[1:],
            "Data0": [],
            "Flag4": False,
        }
    )


def stats(row):
    return {stat["id"]: stat for stat in row["stats"]}


class ConvertSkillTest(unittest.TestCase):
    def test_a_later_set_keeps_rows_the_first_set_lacks(self):
        first = stat_set("First")
        later = stat_set("Later")
        skill = convert(
            [first, later], [row(first, 1, 1.0, 4), row(later, 1, 1.0, None, 700), row(later, 2, 100.0, None, 510)]
        )

        rows = skill["stat_sets"][1]["per_level"]
        self.assertEqual([1, 2], list(rows))
        self.assertEqual(510, stats(rows[2])[TICK_RATE["Id"]]["value"])
        self.assertEqual(4, stats(rows[2])[DAMAGE["Id"]]["value"])

    def test_no_set_has_rows_when_the_first_set_has_none(self):
        first = stat_set("First")
        later = stat_set("Later")
        skill = convert([first, later], [row(later, 1, 1.0, None, 700)])

        self.assertEqual([{}, {}], [s["per_level"] for s in skill["stat_sets"]])

    def test_a_commandable_skill_has_what_its_values_are_computed_from(self):
        first = stat_set("First", [COMMANDABLE], (), (2.5, 0.25, 0.04))
        skill = convert([first], [row(first, 1, 1.0, 4, 700)])["stat_sets"][0]

        self.assertEqual(
            (2.5, 0.25, 0.04),
            (
                skill["base_effectiveness"],
                skill["incremental_effectiveness"],
                skill["damage_incremental_effectiveness"],
            ),
        )
        self.assertEqual(1.0, skill["per_level"][1]["actor_level"])
        self.assertNotIn("first_set_stats", skill["per_level"][1])
        converted = stats(skill["per_level"][1])
        self.assertEqual(
            {
                "id": DAMAGE["Id"],
                "value": 4,
                "type": "float",
                "float_value": 0.8,
                "interpolation": 3,
                "interpolation_base": "DamageValue",
                "interpolation_base_multiplier": 0.25,
            },
            converted[DAMAGE["Id"]],
        )
        self.assertEqual(2, converted[TICK_RATE["Id"]]["interpolation"])

    def test_first_set_stats_names_what_a_later_set_takes_from_the_first(self):
        first = stat_set("First", [COMMANDABLE])
        takes = stat_set("Takes")
        ignores = stat_set("Ignores", ignored=[DAMAGE])
        skill = convert([first, takes, ignores], [row(first, 1, 1.0, 4), row(takes, 1, 1.0), row(ignores, 1, 1.0, 9)])

        taken = skill["stat_sets"][1]["per_level"][1]
        self.assertEqual([DAMAGE["Id"]], taken["first_set_stats"])
        self.assertNotIn("float_value", stats(taken)[DAMAGE["Id"]])
        self.assertNotIn("first_set_stats", skill["stat_sets"][2]["per_level"][1])

    def test_other_skills_get_none_of_it(self):
        first = stat_set("First")
        skill = convert([first], [row(first, 1, 1.0, 4)])

        self.assertNotIn("minion_type", skill)
        self.assertEqual({"id", "per_level", "translation_file", "label"}, set(skill["stat_sets"][0]))
        self.assertEqual({"stats"}, set(skill["stat_sets"][0]["per_level"][1]))
        self.assertEqual({"id", "value", "type"}, set(skill["stat_sets"][0]["per_level"][1]["stats"][0]))

    def test_optional_texts_only_on_a_skill_that_has_them(self):
        def convert_active_skill(short_description, weapon_requirement=None):
            converter = GemConverter.__new__(GemConverter)
            converter._skill_totem_life_multipliers = {}
            return converter._convert_active_skill(
                {
                    "Id": "barrage",
                    "DisplayedName": "Barrage",
                    "Description": "Ready a volley.",
                    "ShortDescription": short_description,
                    "ActiveSkillTypes": [],
                    "MinionActiveSkillTypes": [],
                    "Input_Stats": [],
                    "Output_Stats": [],
                    "SkillTotemId": None,
                    "WeaponRequirements": weapon_requirement,
                    "IsManuallyCasted": True,
                }
            )

        self.assertEqual("[Empower] an attack.", convert_active_skill("[Empower] an attack.")["short_description"])
        self.assertNotIn("short_description", convert_active_skill(""))

        bow = {"WieldableClasses": [{"ItemClass": {"Id": "Bow"}}], "String": {"Text": "[Bow]"}}
        self.assertEqual("[Bow]", convert_active_skill("", bow)["weapon_requirement_text"])
        self.assertNotIn("weapon_requirement_text", convert_active_skill("", {**bow, "String": None}))
        self.assertNotIn("weapon_requirement_text", convert_active_skill(""))

    def test_effect_actor_level_comes_from_the_level_rows_not_the_stat_set_rows(self):
        first = stat_set("First", [COMMANDABLE])
        for is_support in (False, True):
            with self.subTest(is_support=is_support):
                skill = convert(
                    [first],
                    [row(first, 1, 7.0)],
                    level_rows=[level_row(2, 67.5), level_row(1, 65.0)],
                    is_support=is_support,
                )

                levels = {level: r["effect_actor_level"] for level, r in skill["per_level"].items()}
                self.assertEqual({"1": 65, "2": 67.5}, levels)
                self.assertIsInstance(levels["1"], int)
                self.assertEqual(7.0, skill["stat_sets"][0]["per_level"][1]["actor_level"])

    def test_minion_type(self):
        first = stat_set("First")
        self.assertEqual("DjinnWater", convert([first], [row(first, 1, 1.0)], {"Id": "DjinnWater"})["minion_type"])


if __name__ == "__main__":
    unittest.main()
