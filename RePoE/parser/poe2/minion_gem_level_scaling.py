from RePoE.parser import Parser_Module
from RePoE.parser.util import call_with_default_args, write_any_json


class minion_gem_level_scaling(Parser_Module):
    """The level of a minion by the level of the gem that summons it, keyed by gem level."""

    def write(self) -> None:
        root = {row["GemLevel"]: row["MinionLevel"] for row in self.relational_reader["MinionGemLevelScaling.dat64"]}
        write_any_json(root, self.data_path, "minion_gem_level_scaling")


if __name__ == "__main__":
    call_with_default_args(minion_gem_level_scaling)
