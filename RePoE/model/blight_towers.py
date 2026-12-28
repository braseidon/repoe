from __future__ import annotations

from typing import Dict, List

from pydantic import BaseModel, ConfigDict, RootModel


class BlightTowersSchemaValue(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )
    name: str
    tier: str
    description: str
    icon: str
    upgrades: List[str]
    stats: List[str]


class Model(RootModel[Dict[str, BlightTowersSchemaValue]]):
    root: Dict[str, BlightTowersSchemaValue]
