from RePoE.parser import Parser_Module
from RePoE.parser.util import call_with_default_args, write_json


class blight(Parser_Module):
    """Blight oils, the recipes they make, and the Blight towers.

    blight_crafting_recipes.json has one entry per BlightCraftingRecipes row, keyed by Id:

      BlightCraftingTypesKey        -> BlightCraftingTypes (Id)     `type`
      BlightCraftingItemsKeys[].Oil -> BaseItemTypes (Id)           `oils`, in data order
      BlightCraftingResultsKey      -> BlightCraftingResults
        .Mod                        -> Mods (Id)                    `mod`
        .PassiveSkill               -> PassiveSkills                `passive`

    A result has exactly one of Mod and PassiveSkill; neither or both is a hard error.

    blight_crafting_items.json is BlightCraftingItems keyed by the oil's base item id.

    blight_towers.json is BlightTowers keyed by Id, the empty tower foundation included.
    `upgrades` are the NextUpgradeOptions ids. `stats` are the ids of StatsKey, StatsKeys and
    StatsKeys2 together, in that order and each once: some stats are only in StatsKeys2.
    """

    def write(self) -> None:
        write_json(self._recipes(), self.data_path, "blight_crafting_recipes")
        write_json(self._items(), self.data_path, "blight_crafting_items")
        write_json(self._towers(), self.data_path, "blight_towers")

    def _recipes(self) -> dict:
        root = {}
        for row in self.relational_reader["BlightCraftingRecipes.dat64"]:
            recipe_id = row["Id"]
            if recipe_id in root:
                raise ValueError(f"duplicate BlightCraftingRecipes row for {recipe_id!r}")

            result = row["BlightCraftingResultsKey"]
            mod = result["Mod"]
            passive = result["PassiveSkill"]
            if (mod is None) == (passive is None):
                raise ValueError(f"{recipe_id}: result {result['Id']!r} needs exactly one of Mod and PassiveSkill")

            root[recipe_id] = {
                "type": row["BlightCraftingTypesKey"]["Id"],
                "oils": [item["Oil"]["Id"] for item in row["BlightCraftingItemsKeys"]],
                "mod": None if mod is None else mod["Id"],
                "passive": (
                    None
                    if passive is None
                    else {"id": passive["Id"], "graph_id": passive["PassiveSkillGraphId"], "name": passive["Name"]}
                ),
            }

        return root

    def _items(self) -> dict:
        root = {}
        for row in self.relational_reader["BlightCraftingItems.dat64"]:
            oil_id = row["Oil"]["Id"]
            if oil_id in root:
                raise ValueError(f"duplicate BlightCraftingItems row for {oil_id!r}")

            root[oil_id] = {"tier": row["Tier"], "use_type": row["UseType"], "name_short": row["NameShort"]}

        return root

    def _towers(self) -> dict:
        root = {}
        for row in self.relational_reader["BlightTowers.dat64"]:
            tower_id = row["Id"]
            if tower_id in root:
                raise ValueError(f"duplicate BlightTowers row for {tower_id!r}")

            stats = [row["StatsKey"], *row["StatsKeys"], *row["StatsKeys2"]]
            root[tower_id] = {
                "name": row["Name"],
                "tier": row["Tier"],
                "description": row["Description"],
                "icon": row["Icon"],
                "upgrades": [upgrade["Id"] for upgrade in row["NextUpgradeOptions"]],
                "stats": list(dict.fromkeys(stat["Id"] for stat in stats if stat is not None)),
            }

        return root


if __name__ == "__main__":
    call_with_default_args(blight)
