from collections import defaultdict
from typing import Any, Dict, Optional

from PyPoE.poe.file.dat import DatReader, DatRecord
from PyPoE.poe.file.file_system import FileSystem
from PyPoE.poe.file.idl import IDLFile
from PyPoE.poe.file.it import ITFile, ITFileCache
from PyPoE.poe.poe1constants import MOD_DOMAIN
from RePoE.parser import Parser_Module
from RePoE.parser.util import (
    call_with_default_args,
    crop,
    export_image,
    file_exists,
    get_id_or_none,
    get_release_state,
    write_json,
    write_any_json,
)


def _create_default_dict(relation: DatReader, col="BaseItemTypesKey") -> Dict:
    d = {row[col]["Id"]: row for row in relation if row[col]}
    return defaultdict(lambda: None, d)


def _add_if_greater_zero(value: int, key: str, obj: Dict[str, int]) -> None:
    if value > 0:
        obj[key] = value


def _add_if_not_zero(value: int, key: str, obj: Dict[str, Any]) -> None:
    if value != 0:
        obj[key] = value


def _convert_requirements(attribute_requirements: Optional[DatRecord], drop_level: int) -> Optional[Dict[str, int]]:
    if attribute_requirements is None:
        return None
    return {
        "strength": attribute_requirements["ReqStr"],
        "dexterity": attribute_requirements["ReqDex"],
        "intelligence": attribute_requirements["ReqInt"],
        "level": drop_level,
    }


def _convert_armour_properties(armour_row: Optional[DatRecord], properties: Dict) -> None:
    if armour_row is None:
        return
    _add_min_max(armour_row, "Armour", "armour", properties)
    _add_min_max(armour_row, "Evasion", "evasion", properties)
    _add_min_max(armour_row, "EnergyShield", "energy_shield", properties)
    _add_min_max(armour_row, "Ward", "ward", properties)
    _add_if_not_zero(armour_row["IncreasedMovementSpeed"], "movement_speed", properties)


def _add_min_max(row: DatRecord, row_key_prefix: str, key: str, obj: Dict[str, Dict[str, int]]) -> None:
    if row[row_key_prefix + "Min"] > 0:
        obj[key] = {"min": row[row_key_prefix + "Min"], "max": row[row_key_prefix + "Max"]}


def _convert_shield_properties(shield_row: Optional[DatRecord], properties: Dict[str, Any]) -> None:
    if shield_row is None:
        return
    properties["block"] = shield_row["Block"]


def _convert_flask_properties(flask_row: Optional[DatRecord], properties: Dict[str, Any]) -> None:
    if flask_row is None:
        return
    _add_if_greater_zero(flask_row["LifePerUse"], "life_per_use", properties)
    _add_if_greater_zero(flask_row["ManaPerUse"], "mana_per_use", properties)
    _add_if_greater_zero(flask_row["RecoveryTime"], "duration", properties)


def _convert_flask_buff(flask_row: Optional[DatRecord], item_object: Dict[str, Any]) -> None:
    if flask_row is None or flask_row["BuffDefinitionsKey"] is None:
        return None
    stats_values = zip(flask_row["BuffDefinitionsKey"]["StatsKeys"], flask_row["BuffStatValues"])
    item_object["grants_buff"] = {
        "id": flask_row["BuffDefinitionsKey"]["Id"],
        "stats": {},
    }
    for stat, value in stats_values:
        item_object["grants_buff"]["stats"][stat["Id"]] = value


def _convert_flask_charge_properties(flask_row: Optional[DatRecord], properties: Dict[str, Any]) -> None:
    if flask_row is None:
        return
    properties["charges_max"] = flask_row["MaxCharges"]
    properties["charges_per_use"] = flask_row["PerCharge"]


def _convert_weapon_properties(weapon_row: Optional[DatRecord], properties: Dict[str, Any]) -> None:
    if weapon_row is None:
        return
    properties["critical_strike_chance"] = weapon_row["Critical"]
    properties["attack_time"] = weapon_row["Speed"]
    properties["physical_damage_min"] = weapon_row["DamageMin"]
    properties["physical_damage_max"] = weapon_row["DamageMax"]
    properties["range"] = weapon_row["RangeMax"]


def _convert_currency_properties(currency_row: Optional[DatRecord], properties: Dict[str, Any]) -> None:
    if currency_row is None:
        return
    properties["stack_size"] = currency_row["StackSize"]
    properties["directions"] = currency_row["Directions"]
    if currency_row["FullStack_BaseItemTypesKey"]:
        properties["full_stack_turns_into"] = currency_row["FullStack_BaseItemTypesKey"]["Id"]
    properties["description"] = currency_row["Description"]
    properties["stack_size_currency_tab"] = currency_row["CurrencyTab_StackSize"]


def _convert_tincture_properties(tincture_row: Optional[DatRecord], properties: Dict[str, Any]) -> None:
    if tincture_row is None:
        return
    properties["mana_burn_ms"] = tincture_row["DebuffInterval"]
    properties["cooldown_ms"] = tincture_row["Cooldown"]


def _convert_corpse_properties(corpse_row: Optional[DatRecord], properties: Dict[str, Any]) -> None:
    if corpse_row is None:
        return
    properties["monster_id"] = corpse_row["MonsterVariety"]["Id"]
    properties["monster_ability_text"] = corpse_row["MonsterAbilities"]
    properties["monster_category"] = corpse_row["MonsterCategory"]["Name"]


ITEM_CLASS_BLACKLIST = {
    "LabyrinthTrinket",
    "MiscMapItem",
    "Leaguestone",
    "LabyrinthItem",
    "PantheonSoul",
    "IncursionItem",
    "MetamorphosisDNA",
    "HideoutDoodad",
    "LabyrinthMapItem",
    "Incubator",
    "Microtransaction",
    "HarvestInfrastructure",
    "HarvestSeed",
    "HarvestPlantBooster",
    "HeistObjective",
    "HiddenItem",
    "ArchnemesisMod",
}

# Single bases exported although their item class is blacklisted. MiscMapItem holds 36 bases,
# 19 of them sharing a name with a base exported under another item class, so the class stays
# blacklisted: these are the Chronicle of Atzoatl and the four Invitations sold on the market
# (the Quest* copies of the Invitations are class QuestItem and already exported).
ITEM_ID_ALLOWLIST = {
    "Metadata/Items/Incursion/ItemisedTemple",
    "Metadata/Items/MapFragments/Primordial/CurrencyTangleKey",
    "Metadata/Items/MapFragments/Primordial/CurrencyTangleBossKey",
    "Metadata/Items/MapFragments/Primordial/CurrencyCleansingFireKey",
    "Metadata/Items/MapFragments/Primordial/CurrencyCleansingFireBossKey",
}

# Item classes where entries without type-specific data are dead/template entries.
# These exist in BaseItemTypes.dat64 but lack rows in their type table (e.g. Tinctures.dat64),
# meaning they have no usable properties. Skip them to avoid duplicates.
ITEM_CLASS_REQUIRES_TYPE_DATA = {
    "Tincture": "tincture",
}

# DivinationCardArt.ArtFile is a virtual path ("Art/2DItems/Divination/Images/TheDoctor"):
# nothing lives there in the bundle index. It is a DESTINATION in this IDL, which maps it to
# the real texture plus a crop box. Do not derive the texture path from the virtual one by
# string rewriting: 469 of 470 happen to share a basename, but Abandoned Wealth's art is
# "Images/3.dds". The crop matters too — the sources carry 6x4 of padding the game never draws.
DIVINATION_CARD_ART_IDL = "Art/UIDivinationImages.txt"


def _card_art_dds_file(card_art_row: Optional[DatRecord]) -> Optional[str]:
    if card_art_row is None:
        return None
    return card_art_row["ArtFile"] + ".dds"


class _OwnITFile(ITFile):
    """An .it file holding only the keys it states itself, none from the file it extends."""

    def merge(self, other: ITFile) -> None:
        pass


def _own_description_text_id(file_system: FileSystem, item_id: str) -> Optional[str]:
    """The ClientStrings id an item's own .it file names, or None: most items have no .it file of their own.

    A text only the inherited file names is not returned. Whole classes (gems, flasks, maps, jewels)
    inherit one generic line that way.
    """
    path = item_id + ".it"
    if not file_exists(file_system, path):
        return None
    itfile = _OwnITFile(parent_or_file_system=file_system)
    itfile.read(file_system.get_file(path))
    return itfile["Base"].get("description_text")


class base_items(Parser_Module):
    def _add_own_directions(self, item_id: str, client_strings: Dict[str, str], properties: Dict[str, Any]) -> None:
        # CurrencyItems.Directions wins; its row can also be there with a blank text.
        if properties.get("directions"):
            return
        text_id = _own_description_text_id(self.file_system, item_id)
        if text_id is None:
            return
        if text_id not in client_strings:
            print(f"No ClientStrings row {text_id}, the description_text of {item_id}")
            return
        properties["directions"] = client_strings[text_id]

    def write(self) -> None:
        relational_reader = self.relational_reader
        client_strings = {row["Id"]: row["Text"] for row in relational_reader["ClientStrings.dat64"]}
        attribute_requirements = _create_default_dict(relational_reader["ComponentAttributeRequirements.dat64"])
        armour_types = _create_default_dict(relational_reader["ArmourTypes.dat64"])
        shield_types = _create_default_dict(relational_reader["ShieldTypes.dat64"])
        flask_types = _create_default_dict(relational_reader["Flasks.dat64"])
        flask_charges = _create_default_dict(relational_reader["ComponentCharges.dat64"])
        weapon_types = _create_default_dict(relational_reader["WeaponTypes.dat64"])
        currency_type = _create_default_dict(relational_reader["CurrencyItems.dat64"])
        tincture_type = _create_default_dict(relational_reader["Tinctures.dat64"], "BaseItem")
        corpse_type = _create_default_dict(relational_reader["ItemisedCorpse.dat64"], "BaseItem")
        card_art = _create_default_dict(relational_reader["DivinationCardArt.dat64"])
        card_art_idl = IDLFile()
        card_art_idl.read(file_path_or_raw=self.file_system.get_file(DIVINATION_CARD_ART_IDL))
        card_art_sprites = {record.destination: record for record in card_art_idl}
        # Not covered here: SkillGems.dat64 (see gems.py), Essences.dat64 (see essences.py)

        root = {}
        itfiles = {}
        skipped_item_classes = set()
        for item in relational_reader["BaseItemTypes.dat64"]:
            if item["ItemClassesKey"]["Id"] in ITEM_CLASS_BLACKLIST and item["Id"] not in ITEM_ID_ALLOWLIST:
                skipped_item_classes.add(item["ItemClassesKey"]["Id"])
                continue

            # Skip template/dead entries for item classes that require type-specific data
            item_class_id = item["ItemClassesKey"]["Id"]
            if item_class_id in ITEM_CLASS_REQUIRES_TYPE_DATA:
                type_key = ITEM_CLASS_REQUIRES_TYPE_DATA[item_class_id]
                type_lookup = {"tincture": tincture_type}[type_key]
                if type_lookup[item["Id"]] is None:
                    continue

            it_path = item["InheritsFrom"]
            itfile = self.get_cache(ITFileCache)[it_path + ".it"]
            itfiles[it_path] = itfile
            inherited_tags = list(itfile["Base"]["tag"])
            mod_domain = item["ModDomain"]
            mod_domain = MOD_DOMAIN(mod_domain) if mod_domain and mod_domain in MOD_DOMAIN else None
            item_id = item["Id"]
            properties: Dict = {}
            _convert_armour_properties(armour_types[item_id], properties)
            _convert_shield_properties(shield_types[item_id], properties)
            _convert_flask_properties(flask_types[item_id], properties)
            _convert_flask_charge_properties(flask_charges[item_id], properties)
            _convert_weapon_properties(weapon_types[item_id], properties)
            _convert_currency_properties(currency_type[item_id], properties)
            _convert_tincture_properties(tincture_type[item_id], properties)
            _convert_corpse_properties(corpse_type[item_id], properties)
            self._add_own_directions(item_id, client_strings, properties)
            root[item_id] = {
                "name": item["Name"],
                "item_class": item["ItemClassesKey"]["Id"],
                "inherits_from": it_path,
                "inventory_width": item["Width"],
                "inventory_height": item["Height"],
                "drop_level": item["DropLevel"],
                "flavour_text_id": get_id_or_none(item["FlavourTextKey"]),
                "card_art_file": _card_art_dds_file(card_art[item_id]),
                "implicits": [mod["Id"] for mod in item["Implicit_ModsKeys"]],
                "tags": [tag["Id"] for tag in item["TagsKeys"]] + inherited_tags,
                "visual_identity": {
                    "id": item["ItemVisualIdentity"]["Id"],
                    "dds_file": item["ItemVisualIdentity"]["DDSFile"],
                },
                "requirements": _convert_requirements(attribute_requirements[item_id], item["DropLevel"]),
                "properties": properties,
                "release_state": get_release_state(item_id).name,
                "domain": (mod_domain.name.lower() if mod_domain else "undefined"),
            }
            _convert_flask_buff(flask_types[item_id], root[item_id])

            if self.language == "English" and item["ItemVisualIdentity"]["DDSFile"]:
                export_image(item["ItemVisualIdentity"]["DDSFile"], self.data_path, self.file_system)

            card_art_file = root[item_id]["card_art_file"]
            if self.language == "English" and card_art_file:
                sprite = card_art_sprites.get(card_art[item_id]["ArtFile"])
                if sprite is None:
                    print(f"No {DIVINATION_CARD_ART_IDL} record for {card_art_file}")
                else:
                    export_image(
                        sprite.source,
                        self.data_path,
                        self.file_system,
                        outfile=card_art_file,
                        compose=crop(sprite.x1, sprite.y1, sprite.x2 + 1, sprite.y2 + 1),
                    )

        print(f"Skipped the following item classes for base_items {skipped_item_classes}")
        write_json(root, self.data_path, "base_items")
        if self.language == "English":
            for k, v in itfiles.items():
                write_any_json(v, self.data_path, k)


if __name__ == "__main__":
    call_with_default_args(base_items)
