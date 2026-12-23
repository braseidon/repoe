from typing import Any, Dict, Iterable, List

from RePoE.parser import Parser_Module
from RePoE.parser.util import call_with_default_args, write_any_json


def _ids(rows: Iterable[Any]) -> List[str]:
    return [row["Id"] for row in rows or []]


class monsters(Parser_Module):
    """
    Every MonsterVarieties row with the skills it uses, keys of skills.json. Numbers are the columns
    as stored: multipliers in percent of the monster's type, attack_time in milliseconds.

    `spectre` is the variety SpectreOverrides names in place of this one, null when it names none.
    """

    def write(self) -> None:
        spectres = {
            row["Monster"]["Id"]: row["Spectre"]["Id"]
            for row in self.relational_reader["SpectreOverrides.dat64"]
            if row["Spectre"]
        }

        root: Dict[str, Any] = {}
        for monster in self.relational_reader["MonsterVarieties.dat64"]:
            category = monster["MonsterCategory"]
            monster_type = monster["MonsterType"]
            root[monster["Id"]] = {
                "name": monster["Name"],
                "category": category["Name"] if category else None,
                "type": monster_type["Id"],
                "is_summoned": bool(monster_type["IsSummoned"]),
                "is_boss": bool(monster["BossHealthBar"]),
                "not_spectre": bool(monster["NotSpectre"]),
                "spectre": spectres.get(monster["Id"]),
                "ai_script": monster["AISFile"],
                "experience_multiplier": monster["ExperienceMultiplier"],
                "life_multiplier": monster["LifeMultiplier"],
                "damage_multiplier": monster["DamageMultiplier"],
                "attack_time": monster["AttackSpeed"],
                "granted_effects": _ids(monster["GrantedEffects"]),
                "mods": _ids(monster["Mods"]),
                "mods2": _ids(monster["Mods2"]),
                "special_mods": _ids(monster["Special_Mods"]),
                "tags": _ids(monster["Tags"]),
            }

        write_any_json(root, self.data_path, "monsters")


if __name__ == "__main__":
    call_with_default_args(monsters)
