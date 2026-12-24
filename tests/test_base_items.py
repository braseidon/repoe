import unittest

from PyPoE.poe.file.file_system import FileSystem

from RePoE.parser.modules.base_items import base_items

PARENT = "Metadata/Items/MapFragments/AbstractMapFragment"
ITEM = "Metadata/Items/MapFragments/Item"
STRINGS = {"Inherited": "Can be used in a personal Map Device.", "Own": "Its gaze is fixed"}


class Files(FileSystem):
    def __init__(self, files):
        self.index = None
        self.files = files

    def get_file(self, path):
        if path not in self.files:
            raise FileNotFoundError(path)
        return self.files[path].encode("utf-16")


def it_file(extends, base=""):
    return f'version 3\r\nextends "{extends}"\r\n\r\nBase\r\n{{\r\n{base}\r\n}}\r\n'


def directions(item_file, properties=None):
    files = {PARENT + ".it": it_file("nothing", '\tdescription_text = "Inherited"')}
    if item_file is not None:
        files[ITEM + ".it"] = item_file
    module = base_items(Files(files), "", None, "English", {})
    properties = {} if properties is None else properties
    module._add_own_directions(ITEM, STRINGS, properties)
    return properties


class OwnDirectionsTest(unittest.TestCase):
    def test_reads_the_text_the_items_own_file_names(self):
        own = it_file(PARENT, '\tdescription_text = "Own"')

        self.assertEqual({"directions": "Its gaze is fixed"}, directions(own))

    def test_leaves_out_a_text_only_the_inherited_file_names(self):
        self.assertEqual({}, directions(it_file(PARENT, '\ttag = "map"')))
        self.assertEqual({}, directions(None))

    def test_a_currency_text_wins_and_a_blank_one_does_not(self):
        own = it_file(PARENT, '\tdescription_text = "Own"')

        self.assertEqual({"directions": "Right click"}, directions(own, {"directions": "Right click"}))
        self.assertEqual({"directions": "Its gaze is fixed"}, directions(own, {"directions": ""}))

    def test_an_id_without_a_client_string_adds_nothing(self):
        self.assertEqual({}, directions(it_file(PARENT, '\tdescription_text = "Gone"')))


if __name__ == "__main__":
    unittest.main()
