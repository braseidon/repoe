import dataclasses
import io
import json
import os
import sys
import traceback
from collections.abc import Callable
from importlib import import_module
from io import BytesIO
from typing import Any, Optional

from PIL import Image
from PyPoE.poe.constants import VERSION
from pydantic import BaseModel
import requests
from PyPoE.poe.file.dat import RelationalReader
from PyPoE.poe.file.file_system import FileSystem
from PyPoE.poe.file.specification import load

from RePoE import __DATA_PATH__, __POE2_DATA_PATH__, __TMP_DIR__
from RePoE.parser import Parser_Module
from RePoE.parser.constants import (
    LEGACY_ITEMS,
    STAT_DESCRIPTION_NAMING_EXCEPTIONS,
    UNIQUE_ONLY_ITEMS,
    UNRELEASED_ITEMS,
    ReleaseState,
)


def get_id_or_none(relational_file_cell):
    return None if relational_file_cell is None else relational_file_cell["Id"]


def write_json(root_obj: Any, data_path: str, file_name: str, model_name="") -> None:
    model_name = model_name or file_name.split("/")[0]
    mod = import_module("RePoE.model." + model_name)
    try:
        write_model(mod.Model(root_obj), data_path, file_name)
    except Exception as e:
        e.add_note(f"File: {file_name}")
        e.add_note(f"Model: {model_name}")
        e.add_note(f"Object: {root_obj}")
        raise


def write_model(
    root_obj: BaseModel,
    data_path: str,
    file_name: str,
) -> None:
    os.makedirs(os.path.join(data_path, *file_name.split("/")[:-1]), exist_ok=True)
    path = os.path.abspath(data_path + file_name)
    print("Writing '" + path + ".json' ...", end="", flush=True)
    with io.open(path + ".json", mode="w", newline="\n") as out:
        out.write(root_obj.model_dump_json(indent=2, by_alias=True))
    print(" Done!")
    print("Writing '" + path + ".min.json' ...", end="", flush=True)
    with io.open(path + ".min.json", mode="w", newline="\n") as out:
        out.write(root_obj.model_dump_json(exclude_unset=True, exclude_none=True, by_alias=True))
    print(" Done!")


def write_any_json(
    root_obj: Any,
    data_path: str,
    file_name: str,
) -> None:
    os.makedirs(os.path.join(data_path, *file_name.split("/")[:-1]), exist_ok=True)
    print("Writing '" + str(file_name) + ".json' ...", end="", flush=True)
    json.dump(
        root_obj,
        io.open(os.path.join(data_path, file_name + ".json"), mode="w", newline="\n"),
        indent=2,
        sort_keys=True,
        default=lambda o: o.__dict__,
    )
    print(" Done!")
    print("Writing '" + str(file_name) + ".min.json' ...", end="", flush=True)
    json.dump(
        minimize(root_obj),
        io.open(os.path.join(data_path, file_name + ".min.json"), mode="w", newline="\n"),
        separators=(",", ":"),
        sort_keys=True,
    )
    print(" Done!")


def minimize(value):
    if dataclasses.is_dataclass(value):
        value = dataclasses.asdict(value)
    if isinstance(value, dict):
        return {k: minimize(v) for k, v in value.items() if v is not None}
    elif isinstance(value, list):
        return [minimize(v) for v in value]
    else:
        return value


def write_text(
    text: str,
    data_path: str,
    file_name: str,
) -> None:
    print("Writing '" + str(file_name) + "' ...", end="", flush=True)
    with io.open(data_path + file_name, mode="w", newline="\n") as out:
        out.write(text)
    print(" Done!")


def get_cdn_url(n: int):
    url = requests.get(f"https://ggpk.exposed/version?poe={n}&live").text.strip()
    print("Got cdn url", url)
    return url


def load_file_system(ggpk_path: str, download_cache_dir: str = None) -> FileSystem:
    print("Reading game data from", ggpk_path)
    return FileSystem(ggpk_path, download_cache_dir=download_cache_dir)


def create_relational_reader(file_system: FileSystem, language: str, poe2spec: bool) -> RelationalReader:
    opt = {
        "use_dat_value": False,
        "auto_build_index": True,
        "x64": True,
    }
    return RelationalReader(
        path_or_file_system=file_system,
        specification=load(version=VERSION.POE2 if poe2spec else VERSION.GENERATED),
        read_options=opt,
        language=language,
    )


DEFAULT_GGPK_PATH = "/mnt/c/Program Files (x86)/Grinding Gear Games/Path of Exile"


def call_with_default_args(
    module: type[Parser_Module],
    poe2spec="poe2" in sys.argv[0],
    language="English",
    download_cache_dir: str = __TMP_DIR__,
):
    file_system = load_file_system(get_cdn_url(2 if poe2spec else 1), download_cache_dir=download_cache_dir)
    return module(
        file_system=file_system,
        data_path=__POE2_DATA_PATH__ if poe2spec else __DATA_PATH__,
        relational_reader=create_relational_reader(file_system, language, poe2spec),
        language=language,
        caches={},
        sequel=2 if poe2spec else 1,
        fail_fast=True,
    ).write()


def get_release_state(item_id: str) -> ReleaseState:
    if item_id in UNRELEASED_ITEMS:
        return ReleaseState.unreleased
    if item_id in LEGACY_ITEMS:
        return ReleaseState.legacy
    if item_id in UNIQUE_ONLY_ITEMS:
        return ReleaseState.unique_only
    return ReleaseState.released


def get_stat_translation_file_name(game_file: str) -> Optional[str]:
    # 3.30.0 renamed the stat description files .txt -> .csd; output names keep following the .txt form
    if game_file.endswith(".csd"):
        game_file = game_file[: -len(".csd")] + ".txt"
    if game_file in STAT_DESCRIPTION_NAMING_EXCEPTIONS:
        return f"stat_translations{STAT_DESCRIPTION_NAMING_EXCEPTIONS[game_file]}"
    elif game_file.endswith("_stat_descriptions.txt"):
        suffix_length = len("_stat_descriptions.txt")
        return f"stat_translations/{game_file[:-suffix_length]}"
    elif game_file.endswith("descriptions.txt"):
        raise ValueError(
            f"The following stat description file name is not accounted for: {game_file},"
            + " please add it to STAT_DESCRIPTION_NAMING_EXCEPTIONS in constants.py or add a generalized case to"
            + " util.py::get_stat_translation_file_name"
        )
    else:
        return None


exported_images = set()


def crop(x1, y1, x2, y2):
    return lambda image: image.crop((x1, y1, x2, y2))


def compose_flask(img: Image):
    width, height = img.size
    w = width // 3
    left = img.crop((0, 0, w, height))
    middle = img.crop((w, 0, w * 2, height))
    right = img.crop((w * 2, 0, w * 3, height))
    return Image.alpha_composite(middle, Image.alpha_composite(right, left))


# Pillow's default is 80. 85 keeps fine edges noticeably cleaner for about
# 10% more bytes on item art.
WEBP_QUALITY = 85


def export_image(
    ddsfile: str,
    data_path: str,
    file_system: FileSystem,
    outfile: str | None = None,
    extensions=[".png", ".webp"],
    compose: Callable[[Image], Image] | None = None,
) -> bool:
    dest = os.path.join(data_path, os.path.splitext(outfile or ddsfile)[0])
    if dest in exported_images:
        return True
    exported_images.add(dest)
    os.makedirs(os.path.dirname(dest), exist_ok=True)

    try:
        bytes = file_system.extract_dds(file_system.get_file(ddsfile))
    except Exception:
        print(f"Failed to extract {ddsfile}")
        traceback.print_exc()
        return False
    if not bytes:
        print(f"dds file not found {ddsfile}")
        return False
    if bytes[:4] != b"DDS ":
        print(f"{ddsfile} was not a dds file")
        return False

    with Image.open(BytesIO(bytes)) as image:
        if compose:
            image = compose(image)
        for ext in extensions:
            # PNG is the lossless master for anything that composites or
            # re-encodes; WebP is one lossy pass, ready to serve as is.
            options = {"quality": WEBP_QUALITY} if ext == ".webp" else {}
            image.save(dest + ext, **options)
    return True


# Icon folders whose files the client also ships as a 4K copy: the same art drawn
# at 88x88 instead of 64x64, in a "4K" folder beside the file
# (Art/2DArt/SkillIcons/4K/Fireball.dds, Art/2DArt/SkillIcons/Vaal Skill Icons/4K/...,
# Art/2DArt/BuffIcons/4K/...). Passive tree art under SkillIcons/passives/ is left out.
_ICON_ROOTS_WITH_4K = ("art/2dart/skillicons/", "art/2dart/bufficons/")


def icon_4k_path(ddsfile: str) -> str | None:
    """The 4K copy's path for a skill or buff icon, or None for any other file."""
    lower = ddsfile.lower()
    if not lower.startswith(_ICON_ROOTS_WITH_4K) or lower.startswith("art/2dart/skillicons/passives/"):
        return None
    directory, name = ddsfile.rsplit("/", 1)
    if directory.lower().endswith("/4k"):
        return None
    return f"{directory}/4K/{name}"


def file_exists(file_system: FileSystem, path: str) -> bool:
    if file_system.index:
        try:
            file_system.index.get_file_record(path)
            return True
        except FileNotFoundError:
            pass
    try:
        file_system.get_file(path)
        return True
    except FileNotFoundError:
        return False


def export_icon(ddsfile: str, data_path: str, file_system: FileSystem) -> bool:
    """export_image, plus the 4K copy of a skill or buff icon when the client ships one.

    Returns whether the regular icon was exported; a missing 4K copy is normal.
    """
    exported = export_image(ddsfile, data_path, file_system)
    path_4k = icon_4k_path(ddsfile)
    if path_4k and file_exists(file_system, path_4k):
        export_image(path_4k, data_path, file_system)
    return exported
