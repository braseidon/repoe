import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO

from RePoE.parser.modules.currency_exchange import LAYOUT_AFFINITIES
from RePoE.parser.modules.currency_exchange import currency_exchange as poe1_currency_exchange
from RePoE.parser.poe2.currency_exchange import currency_exchange as poe2_currency_exchange

RITUAL = {"Id": "Ritual", "Name": "Ritual"}
OMENS = {"Id": "Omens", "Name": "Omens"}
ABYSS = {"Id": "Abyss", "Name": "Abyss"}


def item(item_id, name):
    return {"Id": f"Metadata/Items/Currency/{item_id}", "Name": name}


WHITTLING = item("OmenOnChaosLowestLevelMod", "Omen of Whittling")
ECHOES = item("OmenOnAbyssRerollOptions", "Omen of Abyssal Echoes")
SCROLL = item("CurrencyIdentification", "Scroll of Wisdom")


def listed(base, category, sub_category, challenge=True):
    return {
        "Item": base,
        "Category": category,
        "SubCategory": sub_category,
        "EnabledInStandardLeague": True,
        "EnabledInChallengeLeague": challenge,
    }


# The table's order is not the order of the ids, and a row without an item still counts as a row.
ROWS = [listed(WHITTLING, RITUAL, OMENS), listed(None, RITUAL, OMENS), listed(ECHOES, ABYSS, OMENS, challenge=False)]


def exchange_tables(rows):
    return {"CurrencyExchangeCategories.dat64": [RITUAL, OMENS, ABYSS], "CurrencyExchange.dat64": rows}


def poe1_tables(rows):
    return {
        **exchange_tables(rows),
        "StashType.dat64": [{"Id": "NormalStash"}, {"Id": "CurrencyStash"}],
        "StashTabAffinities.dat64": [{"Id": {"Id": "CurrencyItems"}, "Name": "Currency", "Data0": [1]}],
        "StashtabAffinityByItemClassCategory.dat64": [],
        **{table: [] for table in LAYOUT_AFFINITIES},
        "CurrencyStashTabLayout.dat64": [{"StoredItem": WHITTLING}, {"StoredItem": SCROLL}],
        "StashTabAffinityByBaseItemType.dat64": [],
    }


def export(module, tables):
    """The text of the pretty and of the minified file."""
    with tempfile.TemporaryDirectory() as out, redirect_stdout(StringIO()):
        module(None, out + os.sep, tables, "English", {}).write()
        texts = []
        for name in ("currency_exchange.json", "currency_exchange.min.json"):
            with open(os.path.join(out, name)) as f:
                texts.append(f.read())
        return texts


class CurrencyExchangeTest(unittest.TestCase):
    def test_poe1_has_exchange_groups_and_affinities_and_no_row(self):
        pretty, minified = export(poe1_currency_exchange, poe1_tables(ROWS))
        whittling = {
            "name": "Omen of Whittling",
            "exchange": {
                "category": "Ritual",
                "sub_category": "Omens",
                "enabled_in_standard": True,
                "enabled_in_challenge": True,
            },
            "affinities": [{"affinity": "CurrencyItems", "via": "layout:Currency"}],
        }
        self.assertEqual(whittling, json.loads(pretty)["base_items"][WHITTLING["Id"]])
        self.assertEqual(whittling, json.loads(minified)["base_items"][WHITTLING["Id"]])
        self.assertEqual([SCROLL["Id"], ECHOES["Id"], WHITTLING["Id"]], list(json.loads(pretty)["base_items"]))

    def test_poe2_has_the_groups_in_table_order_and_the_row_of_each_item(self):
        for text in export(poe2_currency_exchange, exchange_tables(ROWS)):
            written = json.loads(text)
            self.assertEqual(["Ritual", "Omens", "Abyss"], list(written["exchange_categories"]))
            self.assertEqual({}, written["affinities"])
            self.assertEqual({}, written["item_class_category_affinities"])
            self.assertEqual([ECHOES["Id"], WHITTLING["Id"]], list(written["base_items"]))
            self.assertEqual(
                {
                    "category": "Abyss",
                    "sub_category": "Omens",
                    "enabled_in_standard": True,
                    "enabled_in_challenge": False,
                    "row": 2,
                },
                written["base_items"][ECHOES["Id"]]["exchange"],
            )
            self.assertEqual(0, written["base_items"][WHITTLING["Id"]]["exchange"]["row"])

    def test_two_rows_for_one_item_raise(self):
        twice = [listed(WHITTLING, RITUAL, OMENS), listed(WHITTLING, ABYSS, OMENS)]
        for module, tables in ((poe1_currency_exchange, poe1_tables), (poe2_currency_exchange, exchange_tables)):
            with self.assertRaisesRegex(ValueError, "two rows for Metadata/Items/Currency/OmenOnChaosLowestLevelMod"):
                export(module, tables(twice))


if __name__ == "__main__":
    unittest.main()
