from typing import Dict, Optional

from pydantic import RootModel

from RePoE.model.currency_exchange import BaseItem, CurrencyExchangeSchema, Exchange
from RePoE.parser import Parser_Module
from RePoE.parser.modules.currency_exchange import exchange_categories, exchange_items
from RePoE.parser.util import call_with_default_args, write_model


# The PoE1 schema plus `row`. An optional field on the PoE1 classes would print as null in PoE1's own file.
class ExchangeWithRow(Exchange):
    row: int


class BaseItemWithRow(BaseItem):
    exchange: Optional[ExchangeWithRow] = None


class CurrencyExchangeWithRows(CurrencyExchangeSchema):
    base_items: Dict[str, BaseItemWithRow]


class currency_exchange(Parser_Module):
    """The in-game Currency Exchange groups per base item, in the shape of PoE1's module of the same name.

    `exchange.row` is the item's row in CurrencyExchange.dat, since `base_items` is sorted by id.
    A sub-group's id repeats under several groups (Omens under three), so the pair is the key.
    The affinities stay empty: PoE2's stash affinity tables have other columns.
    """

    def write(self) -> None:
        reader = self.relational_reader
        items = exchange_items(reader)
        for index, row in enumerate(reader["CurrencyExchange.dat64"]):
            if row["Item"] is not None:
                items[row["Item"]["Id"]]["exchange"]["row"] = index

        root = {
            "exchange_categories": exchange_categories(reader),
            "affinities": {},
            "item_class_category_affinities": {},
            "base_items": dict(sorted(items.items())),
        }
        write_model(RootModel[CurrencyExchangeWithRows](root), self.data_path, "currency_exchange")


if __name__ == "__main__":
    call_with_default_args(currency_exchange)
