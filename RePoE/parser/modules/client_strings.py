from RePoE.parser import Parser_Module
from RePoE.parser.util import write_json, call_with_default_args


class client_strings(Parser_Module):
    def write(self) -> None:
        root = {}
        for row in self.relational_reader["ClientStrings.dat64"]:
            if row["Id"] in root:
                print("Duplicate client string id:", row["Id"])
            else:
                root[row["Id"]] = row["Text"]

        write_json(root, self.data_path, "client_strings")


if __name__ == "__main__":
    call_with_default_args(client_strings)
