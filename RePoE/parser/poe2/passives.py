import os.path
import re
from collections import defaultdict
from typing import Any

from PyPoE.poe.file.dat import DatReader
from PyPoE.poe.file.psg2 import PSGFile
from PyPoE.poe.file.translations import TranslationFileCache

from RePoE.parser import Parser_Module
from RePoE.parser.util import call_with_default_args, write_any_json

PASSIVE_COLS = {
    "Id": "id",
    "PassiveSkillGraphId": "hash",
    "Name": "name",
    "FlavourText": "flavour_text",
    "SkillPointsGranted": "skill_points",
    "IsKeystone": "is_keystone",
    "IsNotable": "is_notable",
    "IsMultipleChoice": "is_multiple_choice",
    "IsMultipleChoiceOption": "is_multiple_choice_option",
    "IsJustIcon": "is_icon_only",
    "IsJewelSocket": "is_jewel_socket",
    "IsAscendancyStartingNode": "is_ascendancy_starting_node",
    "IsRootOfAtlasTree": "is_atlas_root",
    "AtlasnodeGroup": "atlas_group",
    "WeaponPointsGranted": "weapon_set_points",
    "IsFree": "is_free",
    # unnamed in dat-schema: set on the passives the game hides until UnlockedBy is met
    "Flag4": "is_hidden",
}


# per tree title: the file that words its passives, then the one for lines only a list-choice option has
TRANSLATION_FILES = {
    "AtlasSkillTreeTitle": ["atlas_stat_descriptions.txt", "atlas_variant_stat_descriptions.txt"],
    "PassiveTreePanelTitle": ["passive_skill_stat_descriptions.txt", "passive_skill_variant_stat_descriptions.txt"],
}


# the flag that ends an act; the rewards found after the acts wait for the endgame town instead
ACT_FLAG = re.compile(r"Act(\d+)BossCompleteOrInAct\d+Town")
ENDGAME_FLAG = "Visited-G_Endgame_Town"


def quest_reward(row):
    """Where the campaign gives a passive: `act` is None for the ones found after the acts."""
    id, flag = row["PassiveSkill1"]["Id"], row["QuestFlag1"]["Id"]
    act = ACT_FLAG.fullmatch(flag)
    if not act and flag != ENDGAME_FLAG:
        raise ValueError(f"{id}: quest flag {flag} names no known act or stage")
    # both text columns are unnamed in dat-schema
    result = {
        "act": int(act[1]) if act else None,
        "unlock_text": row["Unknown0"],
        "source_text": row["Unknown1"],
    }
    if not result["unlock_text"] or not result["source_text"]:
        raise ValueError(f"{id}: quest reward without its texts")
    return result


def passive(row, translation_files, lang, variants={}, quest_rewards={}):
    result = {k: row[col] for col, k in PASSIVE_COLS.items()}
    if row["PassiveSkillBuffs"]:
        result["buff_definitions"] = [buff["BuffDefinitionsKey"]["Id"] for buff in row["PassiveSkillBuffsKeys"]]
    if row["Ascendancy"]:
        result["ascendancy"] = row["Ascendancy"]["Id"]
    if row["Icon_DDSFile"]:
        result["icon"] = row["Icon_DDSFile"]
    if row["MasteryGroup"]:
        result["mastery_art"] = row["MasteryGroup"]["Art"]["ActiveEffectImage"]
    if row["UnlockedBy"]:
        result["unlocked_by"] = [required["PassiveSkillGraphId"] for required in row["UnlockedBy"]]
    if row["VisibleForAscendancy"]:
        result["visible_for_ascendancy"] = row["VisibleForAscendancy"]["Id"]
    if row["GrantedSkill"]:
        result["granted_skill"] = row["GrantedSkill"]["BaseItemType"]["Id"]
    if row["AtlasSubTree"]:
        result["atlas_subtree"] = atlas_subtree(row["AtlasSubTree"])
    stats = dict(zip([stat["Id"] for stat in row["Stats"]], [row[f"Stat{i}Value"] for i in range(1, 8)]))
    result["stats"] = stats
    if translation_files:
        texts = (tf.get_translation(stats.keys(), stats, lang=lang) for tf in translation_files)
        result["stat_text"] = next((text for text in texts if text), [])
    if row["PassiveSkillGraphId"] in quest_rewards:
        result["quest_reward"] = quest_rewards[row["PassiveSkillGraphId"]]
    if row["VariantType"]:
        result["variants"] = {
            option["PassiveSkillGraphId"]: passive(option, translation_files, lang, quest_rewards=quest_rewards)
            for option in variants.get(row["VariantType"]["Id"], [])
        }
    return result


def atlas_subtree(row):
    return {
        "id": row["Id"],
        "image": row["UI_Image"],
        "background": row["UI_Background"],
        "illustration": {
            "x": row["IllustrationX"],
            "y": row["IllustrationY"],
        },
        "counter": {
            "x": row["CounterX"],
            "y": row["CounterY"],
        },
    }


def uiart(row):
    result = {"id": row["Id"], "glow": row["Glow"]}
    for size in ["Small", "Medium", "Large"]:
        for blank in [False, True]:
            result[f"group_bg_{size.lower()}_{"blank" if blank else "normal"}"] = row[
                f"GroupBackground{size}{'Blank' if blank else ''}"
            ]
    for size in ["Passive", "Notable", "Keystone", "Jewel", "AscendancyStart"]:
        result[f"{size.lower()}_frame"] = frame_art(row[size if size == "AscendancyStart" else f"{size}Frame"])
    return result


def get_variants(variants_dat: DatReader) -> defaultdict[Any, list]:
    variants = defaultdict(list)
    for row in variants_dat:
        variants[row["Type"]["Id"]].append(row["Variant"])
    return variants


def frame_art(row):
    if not row:
        return None
    result = {}
    for col, key in [("Normal", "unallocated"), ("Active", "allocated"), ("CanAllocate", "allocatable")]:
        result[key] = row[col]
    return result


class passives(Parser_Module):

    def write(self) -> None:
        all_passives = self.relational_reader["PassiveSkills.dat64"]
        if "PassiveSkillGraphId" not in all_passives.index:
            all_passives.build_index("PassiveSkillGraphId")
        self.index = all_passives.index["PassiveSkillGraphId"]
        # A list-choice node's options are the PassiveSkillVariants rows of its VariantType; no graph places them.
        variants = get_variants(self.relational_reader["PassiveSkillVariants.dat64"])
        quest_rewards = {
            row["PassiveSkill1"]["PassiveSkillGraphId"]: quest_reward(row)
            for row in self.relational_reader["PassiveSkillQuestStaticRewards.dat64"]
        }
        for tree in self.relational_reader["PassiveSkillTrees.dat64"]:
            tf_cache = self.get_cache(TranslationFileCache)
            tfs = [tf_cache[name] for name in TRANSLATION_FILES.get(tree["Name"]["Id"], [])]
            psg = self.psg(tree["PassiveSkillGraph"])
            nodes = {}
            for p in psg.root_passives:
                if p not in nodes:
                    nodes[p] = passive(self.index[p], tfs, self.language, variants, quest_rewards)
            groups = []
            for group in psg.groups:
                groups.append(
                    {
                        "x": group.x,
                        "y": group.y,
                        "flag": group.flag,
                        "passives": [
                            {
                                "hash": n.passive_skill,
                                "radius": n.radius,
                                "position_clockwise": n.position,
                                "connections": n.connections,
                                "splines": n.splines,
                            }
                            for n in group.nodes
                        ],
                    }
                )
                for node in group.nodes:
                    if node.passive_skill not in nodes:
                        nodes[node.passive_skill] = passive(
                            self.index[node.passive_skill], tfs, self.language, variants, quest_rewards
                        )
            # the options of "select one" passives aren't placed on the tree
            for node in list(nodes.values()):
                for variant in node.get("variants", {}):
                    if variant not in nodes:
                        nodes[variant] = passive(self.index[variant], tfs, self.language, variants, quest_rewards)
            write_any_json(
                {
                    "title": tree["Name"]["Text"],
                    "roots": psg.root_passives,
                    "skills_per_orbit": psg.skills_per_orbit,
                    "orbit_radii": [0, 82, 162, 335, 493, 662, 846, 251, 1080, 1332],
                    "groups": groups,
                    "passives": nodes,
                    "art": uiart(tree["UIArt"]),
                },
                os.path.join(self.data_path, "passive_skill_trees"),
                tree["Id"],
            )

    def psg(self, filename):
        psg = PSGFile()
        psg.read(self.file_system.get_file(filename + ".psg"))
        return psg


if __name__ == "__main__":
    call_with_default_args(passives)
