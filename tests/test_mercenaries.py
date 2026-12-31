import unittest
from types import SimpleNamespace
from unittest import mock

from PyPoE.poe.file.translations import TranslationFileCache

from RePoE.model import (
    mercenary_builds,
    mercenary_classes,
    mercenary_flavour_text,
    mercenary_minions,
    mercenary_skills,
    mercenary_supports,
)
from RePoE.parser.modules.mercenaries import (
    build_entry,
    class_entry,
    flavour_text_entry,
    keyed,
    mercenaries,
    skill_entry,
    support_entry,
)


def ref(row_id, **columns):
    return dict(columns, Id=row_id)


def skill_row(granted_effect_id, name="Shield Crush", supports=(), band="High", granted_effect=True):
    return {
        "GrantedEffect": (
            ref(
                granted_effect_id,
                ActiveSkill={"Id": "shield_crush", "Icon_DDSFile": f"Art/2DArt/SkillIcons/{granted_effect_id}.dds"},
                StatSet1=None,
                StatSet2=[],
            )
            if granted_effect
            else None
        ),
        "HASH16": 4321,
        "SupportCount": ref(band),
        "PossibleSupports": [ref(s) for s in supports],
        "EncounterGrantedEffect": None,
        "Name": name,
        "Description": "Slams the ground with your shield.",
        "RequiredLevel": 12,
        "SkillFamily": None,
        "HouseIcon": "",
    }


def build_row(build_id="PhysicalDuelistShields", name="Bastion", infamous=False, tags=("mercenary_phys_duelist",)):
    return {
        "Id": build_id,
        "Name": name,
        "HASH16": 1234,
        "Class": ref("PhysicalDuelist"),
        "IsInfamous": infamous,
        "Skills1": [skill_row("ShieldCrushMercenary"), skill_row("ShieldChargeMercenary")],
        "Skills2Count": 2,
        "Skills2": [skill_row("TempestShieldMercenary")],
        "Skills3Count": 2,
        "Skills3": [skill_row("DashMercenary")],
        "Tags": [ref(tag) for tag in tags],
        "WieldableTypes": [{"ItemClass": ref("Shield")}],
        "ExtraStats": [
            {
                "Id": "str0",
                "Stat": ref("base_strength"),
                "Level24": 6,
                "Level68": 21,
                "Level84": 42,
                "Category": ref("Defensive", Name="Defensive"),
            }
        ],
        "Achievements": [],
        "AIFile": "Metadata/Monsters/Mercenaries/MercenaryDuelist/PhysicalDuelistShields.ais",
    }


OVERRIDE = {
    "slot_id": 9,
    "mtx_type": "Metadata/Items/MicrotransactionItemEffects/MasterArmour2Body",
    "dds_file": "Art/x.dds",
}


class OverrideTable:
    """MercenaryBuildVisualOverrides as write() reads it: rows looked up by the build row
    their Id column points at, once build_index("Id") has run."""

    def __init__(self, rows):
        self.rows = rows
        self.index = {}

    def build_index(self, column):
        rows = self.rows

        class ByBuild:
            def __getitem__(self, build):
                return [row for row in rows if row[column]["Id"] == build["Id"]]

        self.index[column] = ByBuild()


def translation(ids_per_line, lines):
    return SimpleNamespace(found_ids=ids_per_line, found_lines=lines)


class BuildEntryTest(unittest.TestCase):
    def test_lists_skills_by_granted_effect_id_with_pick_counts(self):
        entry = build_entry(build_row(), [OVERRIDE])

        self.assertEqual(["ShieldCrushMercenary", "ShieldChargeMercenary"], entry["primary_skills"])
        self.assertEqual({"count": 2, "pool": ["TempestShieldMercenary"]}, entry["secondary_skills"])
        self.assertEqual({"count": 2, "pool": ["DashMercenary"]}, entry["utility_skills"])

    def test_keeps_hash_class_weapon_classes_extra_stats_and_overrides(self):
        entry = build_entry(build_row(), [OVERRIDE])

        self.assertEqual(1234, entry["hash"])
        self.assertEqual("PhysicalDuelist", entry["class_id"])
        self.assertEqual(["Shield"], entry["weapon_item_classes"])
        self.assertEqual(
            [
                {
                    "id": "str0",
                    "stat_id": "base_strength",
                    "level24": 6,
                    "level68": 21,
                    "level84": 42,
                    "category": {"id": "Defensive", "name": "Defensive"},
                }
            ],
            entry["extra_stats"],
        )
        self.assertEqual([OVERRIDE], entry["visual_overrides"])

    def test_the_model_accepts_a_build(self):
        mercenary_builds.Model({"PhysicalDuelistShields": build_entry(build_row(), [OVERRIDE])})


class ClassEntryTest(unittest.TestCase):
    def test_nests_the_attribute_and_keeps_icon_paths(self):
        row = {
            "HouseName": "House Azadi",
            "Attribute": ref("StrDex", Name="Str / Dex", Tags=[ref("str_dex_armour")]),
            "MonsterVariety": ref("Metadata/Monsters/Mercenaries/MercenaryDuelist1"),
            "MonsterVarietyAllied": ref("Metadata/Monsters/Mercenaries/MercenaryDuelist1Allied"),
            "TerrainFeature": ref("MercenaryEncounterDuelist1"),
            "HouseSpawnChanceStats": [ref("map_mercenary_house_azadi_chance_+%")],
            "AttributeSpawnChanceStats": [ref("map_mercenary_strength_dexterity_aligned_chance_+%")],
            "ClassIcon": "Art/2DArt/UIImages/InGame/MercenariesofTrarthus/MercClassIconDuelist",
            "HouseIcon": "Art/2DArt/UIImages/InGame/MercenariesofTrarthus/HouseAzadi",
            "HouseBuffIcon": "Art/2DArt/UIImages/InGame/MercenariesofTrarthus/HouseBuffIconAzadi",
        }

        entry = class_entry(row)

        self.assertEqual({"id": "StrDex", "name": "Str / Dex", "tags": ["str_dex_armour"]}, entry["attribute"])
        self.assertEqual(row["ClassIcon"], entry["class_icon"])
        mercenary_classes.Model({"PhysicalDuelist": entry})


class SkillEntryTest(unittest.TestCase):
    CONVERTED = {
        "is_support": False,
        "tags": None,
        "color": "r",
        "cast_time": 1000,
        "active_skill": {
            "id": "shield_crush",
            "display_name": "Shield Crush",
            "description": "Slams the ground with your shield.",
            "icon": "Art/2DArt/SkillIcons/ShieldCrush.dds",
            "types": ["attack"],
            "weapon_restrictions": ["Shield"],
            "is_skill_totem": False,
            "is_manually_casted": True,
            "stat_conversions": {},
        },
        "stat_translation_file": "stat_translations/skill",
        "base_item": None,
        "base_effectiveness": 1.0,
        "incremental_effectiveness": 0.0,
        "projectile_speed": 1000,
        "gem_style": "trarthan",
        "per_level": {
            "1": {"required_level": 12, "stat_text": {"shield_crush_damage": "Deals 5 to 10 Physical Damage"}},
            "40": {"required_level": 100, "stat_text": {"shield_crush_damage": "Deals 50 to 100 Physical Damage"}},
        },
        "static": {"quality_stats": [], "stats": [{"id": "is_area_damage", "value": 1, "type": "implicit"}, None]},
        "tooltip_order": ["shield_crush_damage"],
        "stat_set_levels": {
            "2": {"required_level": 84, "stats": [{"id": "is_area_damage", "value": 1, "type": "additional"}]}
        },
    }

    def model_entry(self, entry):
        """skill_entry's result with minion_monsters, which write() adds and the model requires."""
        return dict(entry, minion_monsters=[])

    def test_keys_by_granted_effect_and_copies_only_the_named_converter_fields(self):
        entry, error = skill_entry(
            skill_row("ShieldCrushMercenary", supports=["WitherOnHitHigh", "LeechLow"]),
            lambda ge: self.CONVERTED,
            False,
        )

        self.assertIsNone(error)
        self.assertEqual(4321, entry["hash"])
        self.assertEqual(["WitherOnHitHigh", "LeechLow"], entry["possible_supports"])
        self.assertEqual("High", entry["support_count"])
        self.assertEqual("Art/2DArt/SkillIcons/ShieldCrushMercenary.dds", entry["icon"])
        self.assertEqual(
            [
                "active_skill",
                "base_effectiveness",
                "cast_time",
                "incremental_effectiveness",
                "per_level",
                "stat_set_levels",
                "stat_translation_file",
                "static",
                "tooltip_order",
            ],
            sorted(set(entry) & set(self.CONVERTED)),
        )
        self.assertNotIn("icon", entry["active_skill"])
        mercenary_skills.Model({"ShieldCrushMercenary": self.model_entry(entry)})

    def test_returns_a_conversion_error_instead_of_raising(self):
        def convert(ge):
            raise KeyError("ToxicRainMercenary")

        entry, error = skill_entry(skill_row("ToxicRainMercenary", "Toxic Rain"), convert, False)

        self.assertEqual("KeyError: 'ToxicRainMercenary'", error)
        self.assertNotIn("per_level", entry)
        mercenary_skills.Model({"ToxicRainMercenary": self.model_entry(entry)})

    def test_raises_on_a_conversion_error_when_fail_fast(self):
        def convert(ge):
            raise KeyError("ToxicRainMercenary")

        with self.assertRaises(KeyError):
            skill_entry(skill_row("ToxicRainMercenary", "Toxic Rain"), convert, True)

    def test_raises_on_a_row_with_no_granted_effect(self):
        with self.assertRaises(ValueError):
            skill_entry(skill_row("x", "Broken", granted_effect=False), lambda ge: {}, False)


class SupportEntryTest(unittest.TestCase):
    def row(self, stats, values):
        return {
            "Id": "WitherOnHitHigh",
            "Name": "Greater Wither on Hit",
            "HASH16": 5678,
            "Tier": 3,
            "SupportFamily": ref("WitherOnHit"),
            "GemIcon": "Art/2DItems/Gems/Support/WitherGemSupport.dds",
            "Stats": [ref(s) for s in stats],
            "StatValues": values,
        }

    def test_renders_stat_text_keyed_by_the_stats_each_line_shows(self):
        def translate(values):
            self.assertEqual({"withered_on_hit_chance_%": 45, "support_withered_base_duration_ms": 2000}, values)
            return translation(
                [["withered_on_hit_chance_%"], ["support_withered_base_duration_ms", "unused_zero_stat"]],
                ["Supported Skills have 45% chance to inflict Withered on Hit", "Withered lasts 2 seconds"],
            )

        entry = support_entry(
            self.row(
                ["withered_on_hit_chance_%", "support_withered_base_duration_ms", "unused_zero_stat"], [45, 2000, 0]
            ),
            translate,
        )

        self.assertEqual(
            {
                "withered_on_hit_chance_%": "Supported Skills have 45% chance to inflict Withered on Hit",
                "support_withered_base_duration_ms": "Withered lasts 2 seconds",
            },
            entry["stat_text"],
        )
        self.assertEqual({"id": "unused_zero_stat", "value": 0}, entry["stats"][2])
        self.assertEqual(("WitherOnHit", 3), (entry["family"], entry["tier"]))
        self.assertEqual(5678, entry["hash"])
        mercenary_supports.Model({"WitherOnHitHigh": entry})

    def test_writes_no_stat_text_for_a_support_with_no_stats_without_translating(self):
        def translate(values):
            raise AssertionError("translate called with no stats")

        self.assertEqual({}, support_entry(self.row([], []), translate)["stat_text"])

    def test_raises_when_stats_and_values_differ(self):
        with self.assertRaises(ValueError):
            support_entry(self.row(["stat_a"], [1, 2]), lambda values: translation([], []))


class FlavourTextTest(unittest.TestCase):
    def test_zips_tags_with_weights(self):
        row = {
            "Id": "NonEleBowRanger1",
            "Description": "Even a lawless land needs rules.",
            "Tags": [ref("mercenary_noble_born"), ref("mercenary_non_ele_ranger")],
            "TagWeight": [0, 1000],
        }

        entry = flavour_text_entry(row)

        self.assertEqual(
            [{"tag": "mercenary_noble_born", "weight": 0}, {"tag": "mercenary_non_ele_ranger", "weight": 1000}],
            entry["tag_weights"],
        )
        mercenary_flavour_text.Model({"NonEleBowRanger1": entry})

    def test_raises_when_tags_and_weights_differ(self):
        with self.assertRaises(ValueError):
            flavour_text_entry({"Id": "x", "Description": "", "Tags": [ref("a")], "TagWeight": []})


class ExportIconsTest(unittest.TestCase):
    SKILLS = {
        "ShieldCrushMercenary": {
            "icon": "Art/2DArt/SkillIcons/ShieldCrush.dds",
            "house_icon": "Art/2DArt/SkillIcons/HouseAzadiSkill.dds",
        },
        "DoLiterallyNothing": {"icon": "", "house_icon": ""},
        "FireAegisMercenary": {"icon": "Art/2DArt/BuffIcons/FireAegis.dds", "house_icon": ""},
    }
    SUPPORTS = {
        "WitherOnHitHigh": {"icon": "Art/2DItems/Gems/Support/WitherGemSupport.dds"},
        "SparkSpecificNovaHigh": {"icon": "Art/2DItems/Gems/Support/MercGoldSupportGem.dds"},
        "LightningDamageMid": {"icon": "Art/2DItems/Gems/Support/MercGoldSupportGem.dds"},
    }
    ICONS = [
        "Art/2DArt/BuffIcons/FireAegis.dds",
        "Art/2DArt/SkillIcons/HouseAzadiSkill.dds",
        "Art/2DArt/SkillIcons/ShieldCrush.dds",
        "Art/2DItems/Gems/Support/MercGoldSupportGem.dds",
        "Art/2DItems/Gems/Support/WitherGemSupport.dds",
    ]

    def export(self, found, ships_4k=False):
        """The export_image calls and the printed lines of one _export_icons run, against a
        client that has a 4K copy of every icon when ships_4k is set and of none otherwise."""
        module = mercenaries(SimpleNamespace(), "out/", None, "English", {})
        with mock.patch("RePoE.parser.util.export_image", side_effect=found) as export_image:
            with mock.patch("RePoE.parser.util.file_exists", return_value=ships_4k):
                with mock.patch("builtins.print") as printed:
                    module._export_icons(self.SKILLS, self.SUPPORTS)
        return export_image, [call.args[0] for call in printed.call_args_list]

    def test_exports_every_skill_and_support_icon_once_and_skips_empty_paths(self):
        export_image, _ = self.export(lambda path, data_path, file_system: True)

        self.assertEqual(self.ICONS, sorted(call.args[0] for call in export_image.call_args_list))
        self.assertEqual({"out/"}, {call.args[1] for call in export_image.call_args_list})

    def test_also_exports_the_4k_copy_of_skill_and_buff_icons(self):
        export_image, _ = self.export(lambda path, data_path, file_system: True, ships_4k=True)

        self.assertEqual(
            sorted(
                self.ICONS
                + [
                    "Art/2DArt/BuffIcons/4K/FireAegis.dds",
                    "Art/2DArt/SkillIcons/4K/HouseAzadiSkill.dds",
                    "Art/2DArt/SkillIcons/4K/ShieldCrush.dds",
                ]
            ),
            sorted(call.args[0] for call in export_image.call_args_list),
        )

    def test_reports_the_icons_the_client_does_not_have(self):
        _, lines = self.export(lambda path, data_path, file_system: "Wither" not in path)

        self.assertEqual(
            ["mercenaries: 1 of 5 icons not found", "  Art/2DItems/Gems/Support/WitherGemSupport.dds"], lines
        )


class WriteTest(unittest.TestCase):
    def reader(self):
        class_row = {
            "Id": "PhysicalDuelist",
            "HouseName": "House Azadi",
            "Attribute": ref("StrDex", Name="Str / Dex", Tags=[]),
            "MonsterVariety": None,
            "MonsterVarietyAllied": None,
            "TerrainFeature": None,
            "HouseSpawnChanceStats": [],
            "AttributeSpawnChanceStats": [],
            "ClassIcon": "",
            "HouseIcon": "",
            "HouseBuffIcon": "",
        }
        support_row = {
            "Id": "WitherOnHitHigh",
            "Name": "Greater Wither on Hit",
            "HASH16": 5678,
            "Tier": 3,
            "SupportFamily": None,
            "GemIcon": "",
            "Stats": [],
            "StatValues": [],
        }
        flavour_row = {"Id": "NonEleBowRanger1", "Description": "", "Tags": [], "TagWeight": []}
        return {
            "MercenaryBuildVisualOverrides.dat64": OverrideTable([]),
            "MercenaryBuilds.dat64": [build_row()],
            "MercenarySkills.dat64": [skill_row("ShieldCrushMercenary")],
            "MercenarySupports.dat64": [support_row],
            "MercenaryClasses.dat64": [class_row],
            "MercenaryFlavourText.dat64": [flavour_row],
            "DisplayMinionMonsterType.dat64": [],
            "SummonedSpecificMonsters.dat64": [],
            "AddBuffToTargetVarieties.dat64": [],
        }

    def write(self):
        """Runs mercenaries.write() against the fake reader and a translation cache
        whose only key is mercenary_support_stat_descriptions.txt, and returns the
        written files keyed by name."""
        translations = {"mercenary_support_stat_descriptions.txt": object()}
        module = mercenaries(SimpleNamespace(), "out/", self.reader(), "French", {TranslationFileCache: translations})
        written = {}
        with mock.patch("RePoE.parser.modules.mercenaries.GemConverter") as gem_converter:
            gem_converter.return_value.convert.return_value = {}
            gem_converter.return_value.stat_set_levels.return_value = {}
            with mock.patch(
                "RePoE.parser.modules.mercenaries.write_json",
                side_effect=lambda data, path, name: written.__setitem__(name, data),
            ):
                with mock.patch("builtins.print"):
                    module.write()
        return written

    def test_writes_six_files_their_models_accept(self):
        written = self.write()

        models = {
            "mercenary_builds": mercenary_builds,
            "mercenary_classes": mercenary_classes,
            "mercenary_skills": mercenary_skills,
            "mercenary_minions": mercenary_minions,
            "mercenary_supports": mercenary_supports,
            "mercenary_flavour_text": mercenary_flavour_text,
        }
        self.assertEqual(sorted(models), sorted(written))
        for name, model in models.items():
            model.Model(written[name])

    def test_writes_an_infamous_build_as_its_own_entry_with_its_own_overrides(self):
        reader = self.reader()
        infamous = build_row("PhysicalDuelistShieldsNoble", "Infamous Bastion", True)
        reader["MercenaryBuilds.dat64"].append(infamous)
        reader["MercenaryBuildVisualOverrides.dat64"] = OverrideTable(
            [{"Id": infamous, "SlotId": 9, "MtxGameSpecific": None}]
        )
        self.reader = lambda: reader

        builds = self.write()["mercenary_builds"]

        self.assertEqual(
            {
                "PhysicalDuelistShields": ("Bastion", False, []),
                "PhysicalDuelistShieldsNoble": (
                    "Infamous Bastion",
                    True,
                    [{"slot_id": 9, "mtx_type": None, "dds_file": None}],
                ),
            },
            {
                build_id: (build["name"], build["is_infamous"], build["visual_overrides"])
                for build_id, build in builds.items()
            },
        )

    def test_keys_skills_by_granted_effect_id(self):
        written = self.write()

        self.assertEqual(["ShieldCrushMercenary"], list(written["mercenary_skills"]))

    def test_every_support_names_its_stat_translation_file(self):
        reader = self.reader()
        second = dict(reader["MercenarySupports.dat64"][0], Id="WitherOnHitLow", Tier=1)
        reader["MercenarySupports.dat64"].append(second)
        self.reader = lambda: reader

        supports = self.write()["mercenary_supports"]

        self.assertEqual(
            {
                "WitherOnHitHigh": "stat_translations/mercenary_support",
                "WitherOnHitLow": "stat_translations/mercenary_support",
            },
            {support_id: support.get("stat_translation_file") for support_id, support in supports.items()},
        )
        mercenary_supports.Model(supports)

    def test_raises_when_the_support_translation_file_is_missing(self):
        translations = {"gem_stat_descriptions.txt": object()}
        module = mercenaries(SimpleNamespace(), "out/", self.reader(), "French", {TranslationFileCache: translations})

        with self.assertRaises(KeyError):
            with mock.patch("RePoE.parser.modules.mercenaries.GemConverter"):
                with mock.patch("RePoE.parser.modules.mercenaries.write_json"):
                    with mock.patch("builtins.print"):
                        module.write()


class KeyedTest(unittest.TestCase):
    PAIRS = [("a", {"name": "first"}), ("a", {"name": "second"})]

    def test_keeps_the_first_row_of_a_duplicate_id_and_prints_it(self):
        with mock.patch("builtins.print") as printed:
            out = keyed(self.PAIRS, "MercenarySupports", False)

        self.assertEqual({"a": {"name": "first"}}, out)
        printed.assert_called_once_with("MercenarySupports: duplicate id a, keeping the first row")

    def test_raises_on_a_duplicate_id_when_fail_fast(self):
        with self.assertRaises(ValueError):
            keyed(self.PAIRS, "MercenarySupports", True)


if __name__ == "__main__":
    unittest.main()
