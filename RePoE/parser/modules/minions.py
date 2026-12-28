from RePoE.parser import Parser_Module
from RePoE.parser.modules.gems import minion_source_effects
from RePoE.parser.summoned_monsters import link_tables, minion_entry, minion_varieties, print_skipped
from RePoE.parser.util import call_with_default_args, write_json


class minions(Parser_Module):
    """Monsters that fight for the player and the monsters of itemised corpses, from
    MonsterVarieties.dat, keyed by their MonsterVarieties id.

    The file holds every variety whose MonsterTypes row is flagged IsPlayerMinion, the
    monster of every ItemisedCorpse.dat row, plus every variety a link stat
    (display_minion_monster_type, alternate_minion) of a player skill in gems.json, of a
    mercenary skill or of a corpse monster's skill reaches, which brings in monsters whose
    type is not a player minion. A corpse monster is one base_items.json names in an
    ItemisedCorpse's properties.monster_id; no field here marks it, or a monster that only a
    corpse monster's skill summons. Each entry has the fields mercenary_minions.json gives a
    monster: its multipliers and attack time as stored, its MonsterTypes row with that
    row's MonsterResistances, its mods, tags and the ids of the granted effects it uses.
    Those effects are written to gems.json by the gems module, and the skills of gems.json
    that summon a monster list it under minion_monsters.

    A SummonedSpecificMonsters row with no MonsterVarietiesKey summons no single monster:
    each link to one is printed as a warning and adds no monster.
    """

    def write(self) -> None:
        reader = self.relational_reader
        varieties, skipped = minion_varieties(
            reader["MonsterVarieties.dat64"],
            minion_source_effects(reader),
            link_tables(reader),
            reader["ItemisedCorpse.dat64"],
        )
        print_skipped("minions", skipped)
        write_json({key: minion_entry(variety) for key, variety in varieties.items()}, self.data_path, "minions")


if __name__ == "__main__":
    call_with_default_args(minions)
