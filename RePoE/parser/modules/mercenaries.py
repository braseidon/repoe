"""Mercenaries of Trarthus: builds, classes, skills, supports and flavour text, from
the Mercenary tables.

Writes five files, each keyed by the row's game id:

- mercenary_builds.json: MercenaryBuilds with their extra stats, weapon item classes
  and cosmetic overrides. Infamous builds are rows of their own, marked is_infamous.
- mercenary_classes.json: MercenaryClasses with their attribute.
- mercenary_skills.json: MercenarySkills keyed by granted effect id, with the granted
  effect converted the way gems.json converts gems. Float stats also carry their
  interpolation inputs (float_value, interpolation, interpolation_base and its
  multiplier), and each skill its stat set's base_effectiveness and
  incremental_effectiveness, so a value can be recomputed at another level.
  minion_monsters lists the monsters a skill summons through display_minion_monster_type
  or alternate_minion, with their name, LifeMultiplier and MonsterTypes.IsPlayerMinion.
  add_buff_to_target skills also carry add_buff_to_target: the buff their
  AddBuffToTargetVarieties row applies, its stats and the row's stat values.
- mercenary_minions.json: each monster a minion_monsters entry names, keyed by its
  MonsterVarieties id (the entry's monster_variety): its multipliers and attack time,
  its MonsterTypes row with that row's MonsterResistances, its mods and the ids of the
  granted effects it uses. Those effects are written to gems.json. Values are the
  table values as stored.
- mercenary_supports.json: MercenarySupports with stat_text rendered through
  mercenary_support_stat_descriptions.txt, which stat_translation_file names.
- mercenary_flavour_text.json: MercenaryFlavourText with its tag weights.

Every row is exported, placeholder rows included, since builds reference them. Builds,
skills and supports carry their HASH16 column as hash, the id the trade and stash APIs
send for them. Unknown and Data columns are not exported.
"""

from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from PyPoE.poe.file.translations import TranslationFileCache

from RePoE.parser import Parser_Module
from RePoE.parser.modules.gems import GemConverter
from RePoE.parser.summoned_monsters import (
    MINION_LINK_STATS,
    granted_effect_stat_sets,
    link_tables,
    summoned_varieties,
)
from RePoE.parser.util import (
    call_with_default_args,
    export_icon,
    get_id_or_none,
    get_stat_translation_file_name,
    write_json,
)

SUPPORT_STAT_DESCRIPTIONS = "mercenary_support_stat_descriptions.txt"
SUPPORT_STAT_TRANSLATION_FILE = get_stat_translation_file_name(SUPPORT_STAT_DESCRIPTIONS)

# The GemConverter.convert(None, granted_effect) fields each skill carries. Top-level and
# active_skill fields are filtered to these; per_level and static are copied whole.
CONVERTED_SKILL_FIELDS = (
    "cast_time",
    "active_skill",
    "stat_translation_file",
    "per_level",
    "static",
    "tooltip_order",
    "base_effectiveness",
    "incremental_effectiveness",
    "stat_set_levels",
)

ACTIVE_SKILL_FIELDS = (
    "id",
    "display_name",
    "description",
    "types",
    "weapon_restrictions",
    "is_skill_totem",
    "is_manually_casted",
    "stat_conversions",
    "skill_totem_life_multiplier",
    "minion_types",
)


def ids(rows: Iterable[Any]) -> List[str]:
    return [row["Id"] for row in rows]


def skill_id(row: Any) -> str:
    granted_effect = row["GrantedEffect"]
    if granted_effect is None:
        raise ValueError(f"MercenarySkills row {row['Name']!r} has no GrantedEffect")
    return granted_effect["Id"]


def skill_pool(count: int, rows: Iterable[Any]) -> Dict[str, Any]:
    return {"count": count, "pool": [skill_id(row) for row in rows]}


def keyed(pairs: Iterable[Tuple[str, Dict[str, Any]]], table: str, fail_fast: bool) -> Dict[str, Dict[str, Any]]:
    """Entries keyed by id. A duplicate id keeps the first row and is printed, or raises
    when fail_fast is set."""
    out: Dict[str, Dict[str, Any]] = {}
    for key, entry in pairs:
        if key in out:
            if fail_fast:
                raise ValueError(f"{table}: duplicate id {key}")
            print(f"{table}: duplicate id {key}, keeping the first row")
            continue
        out[key] = entry
    return out


def extra_stat_entry(row: Any) -> Dict[str, Any]:
    category = row["Category"]
    return {
        "id": row["Id"],
        "stat_id": row["Stat"]["Id"],
        "level24": row["Level24"],
        "level68": row["Level68"],
        "level84": row["Level84"],
        "category": None if category is None else {"id": category["Id"], "name": category["Name"]},
    }


def visual_override_entry(row: Any) -> Dict[str, Any]:
    mtx = row["MtxGameSpecific"]
    return {
        "slot_id": row["SlotId"],
        "mtx_type": None if mtx is None else get_id_or_none(mtx["Type"]),
        "dds_file": None if mtx is None else mtx["DDSFile"],
    }


def build_entry(row: Any, visual_overrides: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {
        "name": row["Name"],
        "hash": row["HASH16"],
        "class_id": row["Class"]["Id"],
        "is_infamous": bool(row["IsInfamous"]),
        "primary_skills": [skill_id(skill) for skill in row["Skills1"]],
        "secondary_skills": skill_pool(row["Skills2Count"], row["Skills2"]),
        "utility_skills": skill_pool(row["Skills3Count"], row["Skills3"]),
        "tags": ids(row["Tags"]),
        "weapon_item_classes": [wieldable["ItemClass"]["Id"] for wieldable in row["WieldableTypes"]],
        "extra_stats": [extra_stat_entry(extra) for extra in row["ExtraStats"]],
        "achievements": ids(row["Achievements"]),
        "visual_overrides": visual_overrides,
        "ai_file": row["AIFile"],
    }


def class_entry(row: Any) -> Dict[str, Any]:
    attribute = row["Attribute"]
    return {
        "house_name": row["HouseName"],
        "attribute": {"id": attribute["Id"], "name": attribute["Name"], "tags": ids(attribute["Tags"])},
        "monster_variety": get_id_or_none(row["MonsterVariety"]),
        "monster_variety_allied": get_id_or_none(row["MonsterVarietyAllied"]),
        "terrain_feature": get_id_or_none(row["TerrainFeature"]),
        "house_spawn_chance_stats": ids(row["HouseSpawnChanceStats"]),
        "attribute_spawn_chance_stats": ids(row["AttributeSpawnChanceStats"]),
        "class_icon": row["ClassIcon"],
        "house_icon": row["HouseIcon"],
        "house_buff_icon": row["HouseBuffIcon"],
    }


def copy_converted(converted: Dict[str, Any]) -> Dict[str, Any]:
    out = {field: converted[field] for field in CONVERTED_SKILL_FIELDS if field in converted}
    if out.get("active_skill") is not None:
        out["active_skill"] = {
            field: out["active_skill"][field] for field in ACTIVE_SKILL_FIELDS if field in out["active_skill"]
        }
    return out


def resistances_entry(row: Any) -> Dict[str, Any]:
    return {
        "id": row["Id"],
        **{
            f"{element.lower()}_{difficulty.lower()}": row[f"{element}{difficulty}"]
            for difficulty in ("Normal", "Cruel", "Merciless")
            for element in ("Fire", "Cold", "Lightning", "Chaos")
        },
    }


def monster_type_entry(row: Any) -> Dict[str, Any]:
    resistances = row["Resistances"]
    return {
        "id": row["Id"],
        "accuracy": row["Accuracy"],
        "is_player_minion": bool(row["IsPlayerMinion"]),
        "armour": row["Armour"],
        "evasion": row["Evasion"],
        "energy_shield": row["EnergyShield"],
        "damage_spread": row["DamageSpread"],
        "resistances": None if resistances is None else resistances_entry(resistances),
        "alt_life1": bool(row["AltLife1"]),
        "alt_life2": bool(row["AltLife2"]),
        "base_damage_ignores_attack_speed": bool(row["BaseDamageIgnoresAttackSpeed"]),
    }


def minion_entry(variety: Any) -> Dict[str, Any]:
    """A summoned monster: MonsterVarieties columns as stored (AttackSpeed is the attack
    time in milliseconds) and its MonsterTypes row."""
    monster_type = variety["MonsterTypesKey"]
    if monster_type is None:
        raise ValueError(f"MonsterVarieties {variety['Id']} has no MonsterTypesKey")
    return {
        "name": variety["Name"],
        "life_multiplier": variety["LifeMultiplier"],
        "damage_multiplier": variety["DamageMultiplier"],
        "attack_speed": variety["AttackSpeed"],
        "monster_type": monster_type_entry(monster_type),
        "mods": ids(variety["ModsKeys"]),
        "mods2": ids(variety["ModsKeys2"]),
        "special_mods": ids(variety["Special_ModsKeys"]),
        "tags": ids(variety["TagsKeys"]),
        "granted_effects": ids(variety["GrantedEffectsKeys"]),
    }


def minion_monster_entry(stat: str, value: int, variety: Any) -> Dict[str, Any]:
    monster_type = variety["MonsterTypesKey"]
    if monster_type is None:
        raise ValueError(f"MonsterVarieties {variety['Id']} has no MonsterTypesKey")
    return {
        "stat_id": stat,
        "stat_value": value,
        "monster_variety": variety["Id"],
        "name": variety["Name"],
        "life_multiplier": variety["LifeMultiplier"],
        "is_player_minion": bool(monster_type["IsPlayerMinion"]),
    }


def minion_monsters(
    granted_effect: Any, links: Dict[str, Dict[int, Any]], per_level_rows: List[Any]
) -> List[Dict[str, Any]]:
    """The monsters a skill summons, reached through the constant stats in
    MINION_LINK_STATS. A link stat outside the constant stats, or a value with no row in
    its table, raises: the link would otherwise be lost without a trace."""
    found = [
        minion_monster_entry(stat, value, variety) for stat, value, variety in summoned_varieties(granted_effect, links)
    ]
    for level_row in per_level_rows:
        for column in ("FloatStats", "AdditionalStats", "AdditionalFlags"):
            for stat in level_row[column]:
                if stat["Id"] in MINION_LINK_STATS:
                    raise ValueError(
                        f"{granted_effect['Id']}: {stat['Id']} is a per-level {column} stat, not a constant"
                    )
    return found


ADD_BUFF_TO_TARGET = "add_buff_to_target"


def add_buff_to_target_entry(granted_effect: Any, varieties: Any) -> Optional[Dict[str, Any]]:
    """The buff an add_buff_to_target skill applies, or None for any other skill. No column
    keys into AddBuffToTargetVarieties: the granted effect's SkillID is the row index. A
    SkillID with no row, or a row with no buff, raises."""
    active_skill = granted_effect["ActiveSkill"]
    if active_skill is None or active_skill["Id"] != ADD_BUFF_TO_TARGET:
        return None
    index = granted_effect["SkillID"]
    if not 0 <= index < len(varieties.table_data):
        raise ValueError(f"{granted_effect['Id']}: SkillID {index} has no AddBuffToTargetVarieties row")
    variety = varieties[index]
    buff = variety["BuffDefinitions"]
    if buff is None:
        raise ValueError(f"{granted_effect['Id']}: AddBuffToTargetVarieties row {index} has no BuffDefinitions")
    return {
        "buff_id": buff["Id"],
        "buff_name": buff["Name"],
        "buff_description": buff["Description"],
        "buff_stats": ids(buff["StatsKeys"]),
        # Data0 is unnamed in the spec. Read as the buff stat values in buff_stats order: on 19
        # rows its length equals the buff's stat count, on 61 it is empty and the row's own
        # StatsKeys is set instead, on 5 it is shorter than the stat list.
        "stat_values": list(variety["Data0"]),
        # Stats whose value the buff takes from the skill's own stat set.
        "skill_stats": ids(variety["StatsKeys"]),
    }


def skill_entry(
    row: Any, convert: Callable[[Any], Dict[str, Any]], fail_fast: bool
) -> Tuple[Dict[str, Any], Optional[str]]:
    """The skill and, when its granted effect converts, the converted fields. A granted
    effect the converter cannot handle comes back as an error string so one skill does
    not stop the other files, unless fail_fast is set, in which case it raises."""
    skill_id(row)
    granted_effect = row["GrantedEffect"]
    active_skill = granted_effect["ActiveSkill"]
    entry = {
        "name": row["Name"],
        "hash": row["HASH16"],
        "description": row["Description"],
        "required_level": row["RequiredLevel"],
        "support_count": get_id_or_none(row["SupportCount"]),
        "possible_supports": ids(row["PossibleSupports"]),
        "family": get_id_or_none(row["SkillFamily"]),
        "encounter_granted_effect": get_id_or_none(row["EncounterGrantedEffect"]),
        "house_icon": row["HouseIcon"],
        "icon": None if active_skill is None else active_skill["Icon_DDSFile"],
    }
    try:
        converted = convert(granted_effect)
    except Exception as error:
        if fail_fast:
            raise
        return entry, f"{type(error).__name__}: {error}"
    entry.update(copy_converted(converted))
    return entry, None


def stat_text(stats: List[Dict[str, Any]], translate: Callable[[Dict[str, int]], Any]) -> Dict[str, str]:
    """Rendered lines keyed by the ids of the stats each line shows, joined by a newline:
    the shape gems.json gives stat_text."""
    values: Dict[str, int] = {}
    for stat in stats:
        if stat["value"]:
            values[stat["id"]] = values.get(stat["id"], 0) + stat["value"]
    if not values:
        return {}
    result = translate(values)
    text = {}
    for i, found in enumerate(result.found_ids):
        text["\n".join(stat for stat in found if values.get(stat))] = result.found_lines[i]
    return text


def support_entry(row: Any, translate: Callable[[Dict[str, int]], Any]) -> Dict[str, Any]:
    stat_ids = ids(row["Stats"])
    values = list(row["StatValues"])
    if len(stat_ids) != len(values):
        raise ValueError(f"MercenarySupports {row['Id']}: {len(stat_ids)} stats but {len(values)} values")
    stats = [{"id": stat, "value": value} for stat, value in zip(stat_ids, values)]
    return {
        "name": row["Name"],
        "hash": row["HASH16"],
        "tier": row["Tier"],
        "family": get_id_or_none(row["SupportFamily"]),
        "icon": row["GemIcon"],
        "stat_translation_file": SUPPORT_STAT_TRANSLATION_FILE,
        "stats": stats,
        "stat_text": stat_text(stats, translate),
    }


def flavour_text_entry(row: Any) -> Dict[str, Any]:
    tags = ids(row["Tags"])
    weights = list(row["TagWeight"])
    if len(tags) != len(weights):
        raise ValueError(f"MercenaryFlavourText {row['Id']}: {len(tags)} tags but {len(weights)} weights")
    return {"text": row["Description"], "tag_weights": [{"tag": t, "weight": w} for t, w in zip(tags, weights)]}


class mercenaries(Parser_Module):
    def write(self) -> None:
        reader = self.relational_reader
        translations = self.get_cache(TranslationFileCache)
        support_stats = translations[SUPPORT_STAT_DESCRIPTIONS]
        converter = GemConverter(self.file_system, reader, translations, self.language, export_interpolation=True)
        links = link_tables(reader)
        buff_varieties = reader["AddBuffToTargetVarieties.dat64"]

        def translate(values: Dict[str, int]) -> Any:
            return support_stats.get_translation(values.keys(), values, full_result=True, lang=self.language)

        def convert(granted_effect: Any) -> Dict[str, Any]:
            converted = converter.convert(None, granted_effect)
            converted["stat_set_levels"] = converter.stat_set_levels(granted_effect)
            return converted

        overrides = reader["MercenaryBuildVisualOverrides.dat64"]
        overrides.build_index("Id")

        builds = keyed(
            (
                (row["Id"], build_entry(row, [visual_override_entry(o) for o in overrides.index["Id"][row]]))
                for row in reader["MercenaryBuilds.dat64"]
            ),
            "MercenaryBuilds",
            self.fail_fast,
        )

        skill_rows: List[Tuple[str, Dict[str, Any]]] = []
        minions: Dict[str, Dict[str, Any]] = {}
        failed: List[Tuple[str, str]] = []
        for row in reader["MercenarySkills.dat64"]:
            entry, error = skill_entry(row, convert, self.fail_fast)
            granted_effect = row["GrantedEffect"]
            per_level_rows = [
                level_row
                for stat_set in granted_effect_stat_sets(granted_effect)
                for level_row in converter.gesspls.get(stat_set["Id"], [])
            ]
            entry["minion_monsters"] = minion_monsters(granted_effect, links, per_level_rows)
            buff = add_buff_to_target_entry(granted_effect, buff_varieties)
            if buff is not None:
                entry["add_buff_to_target"] = buff
            for _, _, variety in summoned_varieties(granted_effect, links):
                if variety["Id"] not in minions:
                    minions[variety["Id"]] = minion_entry(variety)
            skill_rows.append((skill_id(row), entry))
            if error is not None:
                failed.append((skill_id(row), error))
        skills = keyed(skill_rows, "MercenarySkills", self.fail_fast)
        print(f"mercenaries: {len(failed)} of {len(skills)} granted effects did not convert")
        for key, error in failed:
            print(f"  {key}: {error}")

        supports = keyed(
            ((row["Id"], support_entry(row, translate)) for row in reader["MercenarySupports.dat64"]),
            "MercenarySupports",
            self.fail_fast,
        )
        classes = keyed(
            ((row["Id"], class_entry(row)) for row in reader["MercenaryClasses.dat64"]),
            "MercenaryClasses",
            self.fail_fast,
        )
        flavour_text = keyed(
            ((row["Id"], flavour_text_entry(row)) for row in reader["MercenaryFlavourText.dat64"]),
            "MercenaryFlavourText",
            self.fail_fast,
        )

        if self.language == "English":
            self._export_icons(skills, supports)

        write_json(builds, self.data_path, "mercenary_builds")
        write_json(classes, self.data_path, "mercenary_classes")
        write_json(skills, self.data_path, "mercenary_skills")
        write_json(dict(sorted(minions.items())), self.data_path, "mercenary_minions")
        write_json(supports, self.data_path, "mercenary_supports")
        write_json(flavour_text, self.data_path, "mercenary_flavour_text")

    def _export_icons(self, skills: Dict[str, Dict[str, Any]], supports: Dict[str, Dict[str, Any]]) -> None:
        paths = {path for skill in skills.values() for path in (skill["icon"], skill["house_icon"]) if path}
        paths |= {support["icon"] for support in supports.values() if support["icon"]}
        # export_icon adds the 88x88 4K copy of a SkillIcons/ or BuffIcons/ icon when one exists.
        missing = sorted(path for path in paths if not export_icon(path, self.data_path, self.file_system))
        print(f"mercenaries: {len(missing)} of {len(paths)} icons not found")
        for path in missing:
            print(f"  {path}")


if __name__ == "__main__":
    call_with_default_args(mercenaries)
