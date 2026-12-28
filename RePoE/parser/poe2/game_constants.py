from RePoE.parser import Parser_Module
from RePoE.parser.util import call_with_default_args, write_any_json


class game_constants(Parser_Module):
    """The game's named constants, each divided out: SkillDamageBaseEffectiveness is 3.885209."""

    def write(self) -> None:
        root = {row["Id"]: row["Value"] / row["Divisor"] for row in self.relational_reader["GameConstants.dat64"]}
        write_any_json(root, self.data_path, "game_constants")


if __name__ == "__main__":
    call_with_default_args(game_constants)
