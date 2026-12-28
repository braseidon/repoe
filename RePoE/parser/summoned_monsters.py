"""The monsters a granted effect summons, named by the value of one of its constant stats,
and the monster rows the minions and mercenaries modules write for them.

display_minion_monster_type is a DisplayMinionMonsterType row id and alternate_minion a
SummonedSpecificMonsters row id; both rows point at MonsterVarieties.
"""

from typing import Any, Dict, Iterable, List, Optional, Tuple

# Constant stats whose value names the monster a skill summons, and the table that value
# is a row id of.
MINION_LINK_STATS = {
    "display_minion_monster_type": "DisplayMinionMonsterType.dat64",
    "alternate_minion": "SummonedSpecificMonsters.dat64",
}

# (granted effect id, link stat id, link row id) for a link row that names no monster.
SkippedLink = Tuple[str, str, int]


def ids(rows: Iterable[Any]) -> List[str]:
    return [row["Id"] for row in rows]


def link_tables(reader: Any) -> Dict[str, Dict[int, Any]]:
    """The rows of each MINION_LINK_STATS table, keyed by their Id column."""
    return {table: {row["Id"]: row for row in reader[table]} for table in MINION_LINK_STATS.values()}


def granted_effect_stat_sets(granted_effect: Any) -> List[Any]:
    return [s for s in [granted_effect["StatSet1"], *(granted_effect["StatSet2"] or [])] if s is not None]


def summoned_varieties(
    granted_effect: Any, links: Dict[str, Dict[int, Any]], skipped: Optional[List[SkippedLink]] = None
) -> List[Tuple[str, int, Any]]:
    """(stat id, stat value, MonsterVarieties row) for each link stat among the granted
    effect's constant stats. A value with no row in its table raises: the link would
    otherwise be lost without a trace. A row with no MonsterVarietiesKey (SummonedSpecificMonsters
    has such rows, which summon no single monster) raises too, unless a skipped list is
    given, which then receives the link instead."""
    found: List[Tuple[str, int, Any]] = []
    for stat_set in granted_effect_stat_sets(granted_effect):
        for stat, value in zip(stat_set["ConstantStats"], stat_set["ConstantStatsValues"]):
            table = MINION_LINK_STATS.get(stat["Id"])
            if table is None:
                continue
            link = links[table].get(value)
            if link is None:
                raise ValueError(f"{granted_effect['Id']}: {stat['Id']} {value} has no {table} row")
            variety = link["MonsterVarietiesKey"]
            if variety is None:
                if skipped is None:
                    raise ValueError(f"{granted_effect['Id']}: {table} row {value} has no MonsterVarietiesKey")
                skipped.append((granted_effect["Id"], stat["Id"], value))
                continue
            found.append((stat["Id"], value, variety))
    return found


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
    granted_effect: Any,
    links: Dict[str, Dict[int, Any]],
    per_level_rows: List[Any],
    skipped: Optional[List[SkippedLink]] = None,
) -> List[Dict[str, Any]]:
    """The monsters a skill summons, reached through the constant stats in
    MINION_LINK_STATS. A link stat outside the constant stats, or a value with no row in
    its table, raises: the link would otherwise be lost without a trace. skipped is passed
    on to summoned_varieties."""
    found = [
        minion_monster_entry(stat, value, variety)
        for stat, value, variety in summoned_varieties(granted_effect, links, skipped)
    ]
    for level_row in per_level_rows:
        for column in ("FloatStats", "AdditionalStats", "AdditionalFlags"):
            for stat in level_row[column]:
                if stat["Id"] in MINION_LINK_STATS:
                    raise ValueError(
                        f"{granted_effect['Id']}: {stat['Id']} is a per-level {column} stat, not a constant"
                    )
    return found


def is_player_minion(variety: Any) -> bool:
    monster_type = variety["MonsterTypesKey"]
    return monster_type is not None and bool(monster_type["IsPlayerMinion"])


def corpse_effects(corpses: Iterable[Any]) -> List[Any]:
    """The granted effects of the monsters of these ItemisedCorpse rows, each once."""
    found: Dict[str, Any] = {}
    for corpse in corpses:
        found.update((effect["Id"], effect) for effect in corpse["MonsterVariety"]["GrantedEffectsKeys"])
    return list(found.values())


def minion_varieties(
    varieties: Iterable[Any],
    effects: Iterable[Any],
    links: Dict[str, Dict[int, Any]],
    corpses: Iterable[Any] = (),
) -> Tuple[Dict[str, Any], List[SkippedLink]]:
    """The MonsterVarieties rows the minions file holds, keyed and sorted by Id: every
    variety whose MonsterTypes row is a player minion, the monster of every ItemisedCorpse
    row in corpses, plus every variety a link stat of one of the effects or of a corpse
    monster's skill reaches. Also returns the links that name no monster.

    What a corpse monster's skill summons is one hop: the summoned monster's own skills are
    not followed."""
    found = {variety["Id"]: variety for variety in varieties if is_player_minion(variety)}
    corpses = list(corpses)
    for corpse in corpses:
        found.setdefault(corpse["MonsterVariety"]["Id"], corpse["MonsterVariety"])
    skipped: List[SkippedLink] = []
    for granted_effect in [*effects, *corpse_effects(corpses)]:
        for _, _, variety in summoned_varieties(granted_effect, links, skipped):
            found.setdefault(variety["Id"], variety)
    return dict(sorted(found.items())), skipped


def print_skipped(module: str, skipped: List[SkippedLink]) -> None:
    for effect_id, stat, value in skipped:
        print(f"{module}: warning: {effect_id}: {stat} {value} names a {MINION_LINK_STATS[stat]} row with no monster")
