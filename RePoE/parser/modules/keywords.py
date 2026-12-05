from RePoE.parser.util import call_with_default_args, write_any_json, write_json
from RePoE.parser import Parser_Module


def _row(row) -> dict:
    """A keyword popup row. A row with no term is a link: `item` names the base item
    (BaseItemTypes id) it opens, `mod` the mod (Mods id). Either key is written only
    when the row has that reference."""
    out = {"term": row["Term"], "definition": row["Definition"]}
    item_ref = row["ItemReference"]
    if item_ref is not None and item_ref["BaseItemType"] is not None:
        out["item"] = item_ref["BaseItemType"]["Id"]
    mod_ref = row["ModReference"]
    if mod_ref is not None and mod_ref["Mod"] is not None:
        out["mod"] = mod_ref["Mod"]["Id"]
    return out


class keywords(Parser_Module):
    def write(self) -> None:
        keywords = {row["Id"]: _row(row) for row in self.relational_reader["KeywordPopups.dat64"]}
        write_any_json(keywords, self.data_path, "keywords")


if __name__ == "__main__":
    call_with_default_args(keywords)
