from RePoE.parser import Parser_Module
from RePoE.parser.util import call_with_default_args, write_any_json

JEWELS = ("Ruby", "Emerald", "Sapphire", "Diamond")


class liquid_emotions(Parser_Module):
    """
    Which prefix or suffix a Liquid Emotion puts on which jewel. An emotion with `radius_jewel` works
    on the Time-Lost version of the jewel, the others on the plain one.
    """

    def write(self) -> None:
        root = {}
        for row in self.relational_reader["LiquidEmotionOutcomes.dat64"]:
            base_item = row["BaseItemType"]
            root[base_item["Id"]] = {
                "name": base_item["Name"],
                "drop_level": base_item["DropLevel"],
                "radius_jewel": bool(row["RadiusJewel"]),
                "mods": {
                    jewel: {
                        side.lower(): row[jewel + side]["Id"] for side in ("Prefix", "Suffix") if row[jewel + side]
                    }
                    for jewel in JEWELS
                },
            }

        write_any_json(root, self.data_path, "liquid_emotions")


if __name__ == "__main__":
    call_with_default_args(liquid_emotions)
