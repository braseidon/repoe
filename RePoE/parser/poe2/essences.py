from RePoE.parser import Parser_Module
from RePoE.parser.util import call_with_default_args, write_any_json


def _mod_id(mod):
    return mod["Id"] if mod else None


class essences(Parser_Module):
    """
    Which mod an essence puts on which item class. EssenceMods also holds the Verisium alloys, which
    work the same way.

    A row either names the one mod granted (`mod`) or lists several (`outcome_mods`), of which the
    item gets one: the one that fits it (the Essence of Enhancement mods), or the one the player or
    `outcome_mod_weights` picks. Such a row can name a `display_mod`, whose text only sums the
    outcomes up on the essence and never appears on an item, or carry that `text` itself.
    """

    def write(self) -> None:
        root = {}
        for row in self.relational_reader["EssenceMods.dat64"]:
            essence = row["Essence"]
            base_item = essence["BaseItemType"]
            category = row["TargetItemCategory"]
            entry = root.setdefault(
                base_item["Id"],
                {
                    "name": base_item["Name"],
                    "drop_level": essence["DropLevel"],
                    "tier": essence["Tier"],
                    "is_perfect": essence["Perfect"],
                    "mods": [],
                },
            )
            entry["mods"].append(
                {
                    "target": category["Id"],
                    "target_text": category["Text"],
                    "item_classes": [item_class["Id"] for item_class in category["ItemClasses"]],
                    "mod": _mod_id(row["Mod"]),
                    "display_mod": _mod_id(row["DisplayMod"]),
                    "text": row["Text"] or None,
                    "outcome_mods": [mod["Id"] for mod in row["OutcomeMods"]],
                    "outcome_mod_weights": row["OutcomeModWeights"],
                }
            )

        write_any_json(root, self.data_path, "essences")


if __name__ == "__main__":
    call_with_default_args(essences)
