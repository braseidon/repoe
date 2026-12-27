"""Extract curated UI image bundles from the game's sprite IDLs as cropped WebPs.

Reads the IDLs, looks up each curated destination path, slices the source DDS
atlas to that record's bounding box, and saves it as a .webp under the bundle's
output directory. Bundles are defined either as explicit destination lists or
as a path prefix that is expanded against the IDL at runtime.

Two IDLs are read and merged. UIImages1.txt is the general UI atlas index;
UIDivinationImages.txt holds divination card art plus the card frame templates.
Their destination namespaces do not overlap.

Configure paths via env vars:
    POE_GAME_PATH  Path to the Path of Exile install (default: Steam Windows path)
    OUT_ROOT       Root for extracted bundles         (default: ./out/ui-extract)
"""

import os
import re
import sys
from io import BytesIO

from PIL import Image

from PyPoE.poe.file.file_system import FileSystem
from PyPoE.poe.file.idl import IDLFile

GAME_PATH = os.environ.get(
    "POE_GAME_PATH",
    "C:/Program Files (x86)/Steam/steamapps/common/Path of Exile/",
)
OUT_ROOT = os.environ.get("OUT_ROOT", "./out/ui-extract")

IDL_FILES = ("Art/UIImages1.txt", "Art/UIDivinationImages.txt")

_CLASS_ICONS = [
    # attr, ascendancy_suffix or "" for the base class icon
    ("Str", ""), ("Str", "Berserker"), ("Str", "Chieftain"), ("Str", "Juggernaut"),
    ("Dex", ""), ("Dex", "Deadeye"), ("Dex", "Pathfinder"), ("Dex", "Raider"),
    ("Int", ""), ("Int", "Elementalist"), ("Int", "Necromancer"), ("Int", "Occultist"),
    ("StrDex", ""), ("StrDex", "Champion"), ("StrDex", "Gladiator"), ("StrDex", "Slayer"),
    ("StrInt", ""), ("StrInt", "Guardian"), ("StrInt", "Hierophant"), ("StrInt", "Inquisitor"),
    ("DexInt", ""), ("DexInt", "Assassin"), ("DexInt", "Saboteur"), ("DexInt", "Trickster"),
    ("StrDexInt", ""), ("StrDexInt", "Ascendant"), ("StrDexInt", "Reliquarian"),
    ("StrDexInt", "Luminary"),
]


def _icon_dest(prefix: str, attr: str, suffix: str) -> str:
    name = f"Icon{attr}_{suffix}" if suffix else f"Icon{attr}"
    return f"Art/2DArt/UIImages/Common/{prefix}{name}"


# Bundles defined by path prefix — expanded against the IDL at runtime.
PREFIX_BUNDLES: dict[str, str] = {
    "archetype-custom-portraits": "Art/2DArt/UIImages/InGame/ArchetypeSelect/Custom/",
    "archetype-class-icons": "Art/2DArt/UIImages/Common/Archetypes/",
    # The whole Pantheon panel: the Kitava background the god circles are cut
    # out of, the four large + one small cover frames, selection frames and
    # glow pulses. The prefix also picks up the 4K/ variants nested under it.
    # There is no per-god art — the gods are painted into the background, so
    # each circle is a crop of it at that slot's coordinates.
    "pantheon-panel": "Art/2DArt/UIImages/InGame/Pantheon/",
    # Harbinger unique flavour text: FlavourText.dat writes it as <<HBGAa>>
    # codes, one sprite per code, drawn inline by the client.
    "harbinger-glyphs": "Art/2DArt/UIImages/InGame/HarbingerGlyph/",
    # The icons of the Blight towers, all tiers and specialisations.
    "blight-tower-icons": "Art/2DArt/UIImages/InGame/Blight/Tower Icons/",
}

BUNDLES: dict[str, list[str]] = {
    # Allocated (Active) node frames, connection lines and orbit curves behind the
    # atlas passive tree: the AtlasScreen set, plus the passive-tree set it shares
    # art with at 1x and 4K, in white and Blue variants.
    "atlas-allocated-frames": [
        "Art/2DArt/UIImages/InGame/AtlasScreen/PassiveSkillScreenPassiveFrameActive",
        "Art/2DArt/UIImages/InGame/AtlasScreen/AtlasPassiveSkillScreenNotableFrameActive",
        "Art/2DArt/UIImages/InGame/AtlasScreen/AtlasPassiveSkillScreenKeystoneFrameActive",
        "Art/2DArt/UIImages/InGame/AtlasScreen/AtlasWormholeFrameActive",
        "Art/2DArt/UIImages/InGame/AtlasScreen/NodeFrameHighlight",
        "Art/2DArt/UIImages/InGame/AtlasScreen/NotableFrameHighlight",
        "Art/2DArt/UIImages/InGame/PassiveSkillScreenPassiveFrameActive",
        "Art/2DArt/UIImages/InGame/PassiveSkillScreenPassiveFrameActiveBlue",
        "Art/2DArt/UIImages/InGame/PassiveSkillScreenNotableFrameActive",
        "Art/2DArt/UIImages/InGame/PassiveSkillScreenNotableFrameActiveBlue",
        "Art/2DArt/UIImages/InGame/PassiveSkillScreenKeystoneFrameActive",
        "Art/2DArt/UIImages/InGame/PassiveSkillScreenKeystoneFrameActiveBlue",
        "Art/2DArt/UIImages/InGame/PassiveSkillScreenLineActive",
        "Art/2DArt/UIImages/InGame/PassiveSkillScreenLineActiveBlue",
        "Art/2DArt/UIImages/InGame/PassiveSkillScreenCurvesActive",
        "Art/2DArt/UIImages/InGame/PassiveSkillScreenCurvesActiveBlue",
        "Art/2DArt/UIImages/InGame/4K/PassiveSkillScreenPassiveFrameActive",
        "Art/2DArt/UIImages/InGame/4K/PassiveSkillScreenPassiveFrameActiveBlue",
        "Art/2DArt/UIImages/InGame/4K/PassiveSkillScreenNotableFrameActive",
        "Art/2DArt/UIImages/InGame/4K/PassiveSkillScreenNotableFrameActiveBlue",
        "Art/2DArt/UIImages/InGame/4K/PassiveSkillScreenKeystoneFrameActive",
        "Art/2DArt/UIImages/InGame/4K/PassiveSkillScreenKeystoneFrameActiveBlue",
        "Art/2DArt/UIImages/InGame/4K/PassiveSkillScreenLineActive",
        "Art/2DArt/UIImages/InGame/4K/PassiveSkillScreenLineActiveBlue",
        "Art/2DArt/UIImages/InGame/4K/PassiveSkillScreenCurvesActive",
        "Art/2DArt/UIImages/InGame/4K/PassiveSkillScreenCurvesActiveBlue",
        "Art/2DArt/UIImages/InGame/AtlasRegions/AtlasTrees/AtlasAscendancyCurvesActive",
    ],
    "ascendancy-icons": [_icon_dest("", a, s) for a, s in _CLASS_ICONS],
    "ascendancy-icons-4k": [_icon_dest("4K/", a, s) for a, s in _CLASS_ICONS],
    # Bestiary menu pictures of single beasts.
    "bestiary-beasts": [
        "Art/2DArt/UIImages/InGame/Bestiary/ItemIcons/BlueNessaCrabTier3",
        "Art/2DArt/UIImages/InGame/Bestiary/ItemIcons/BlueRhexLargeTier3",
    ],
    "corpse-eaters": [
        "Art/2DArt/UIImages/InGame/Azmeri/CorpseEaterConstruct",
        "Art/2DArt/UIImages/InGame/Azmeri/CorpseEaterBeasts",
        "Art/2DArt/UIImages/InGame/Azmeri/CorpseEaterDemon",
        "Art/2DArt/UIImages/InGame/Azmeri/CorpseEaterEldritch",
        "Art/2DArt/UIImages/InGame/Azmeri/CorpseEaterHumanoid",
        "Art/2DArt/UIImages/InGame/Azmeri/CorpseEaterUndead",
    ],
    "class-portraits": [
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/Str/MarauderBG",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/Str/Berserker",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/Str/Chieftain",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/Str/Juggernaut",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/Dex/RangerBG",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/Dex/Deadeye",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/Dex/Pathfinder",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/Dex/Raider",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/Int/WitchBG",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/Int/Elementalist",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/Int/Necromancer",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/Int/Occulist",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/StrDex/DuelistBG",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/StrDex/Gladiator",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/StrDex/Champion",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/StrDex/Slayer",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/StrInt/TemplarBG",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/StrInt/Hierophant",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/StrInt/Inquisitor",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/StrInt/Guardian",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/DexInt/ShadowBG",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/DexInt/Trickster",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/DexInt/Assasin",
        "Art/2DArt/UIImages/InGame/ArchetypeSelect/DexInt/Saboteur",
    ],
    "tree-backgrounds": [
        # Generic art; Reliquarian and Luminary ship no background of their own (3.29.3.3)
        "Art/2DArt/UIImages/InGame/Classes/CustomAscendancy/PassiveSkillScreenBackground",
        "Art/2DArt/UIImages/InGame/Classes/Dex/Deadeye/PassiveSkillScreenBackground",
        "Art/2DArt/UIImages/InGame/Classes/Dex/Pathfinder/PassiveSkillScreenBackground",
        "Art/2DArt/UIImages/InGame/Classes/Dex/Raider/PassiveSkillScreenBackground",
        "Art/2DArt/UIImages/InGame/Classes/Dex/PassiveSkillScreenStartNodeBackground",
        "Art/2DArt/UIImages/InGame/Classes/DexInt/Assassin/PassiveSkillScreenBackground",
        "Art/2DArt/UIImages/InGame/Classes/DexInt/Saboteur/PassiveSkillScreenBackground",
        "Art/2DArt/UIImages/InGame/Classes/DexInt/Trickster/PassiveSkillScreenBackground",
        "Art/2DArt/UIImages/InGame/Classes/DexInt/PassiveSkillScreenStartNodeBackground",
        "Art/2DArt/UIImages/InGame/Classes/Int/Elementalist/PassiveSkillScreenBackground",
        "Art/2DArt/UIImages/InGame/Classes/Int/Necromancer/PassiveSkillScreenBackground",
        "Art/2DArt/UIImages/InGame/Classes/Int/Occultist/PassiveSkillScreenBackground",
        "Art/2DArt/UIImages/InGame/Classes/Int/PassiveSkillScreenStartNodeBackground",
        "Art/2DArt/UIImages/InGame/Classes/Str/Berserker/PassiveSkillScreenBackground",
        "Art/2DArt/UIImages/InGame/Classes/Str/Chieftain/PassiveSkillScreenBackground",
        "Art/2DArt/UIImages/InGame/Classes/Str/Juggernaut/PassiveSkillScreenBackground",
        "Art/2DArt/UIImages/InGame/Classes/Str/PassiveSkillScreenStartNodeBackground",
        "Art/2DArt/UIImages/InGame/Classes/StrDex/Champion/PassiveSkillScreenBackground",
        "Art/2DArt/UIImages/InGame/Classes/StrDex/Gladiator/PassiveSkillScreenBackground",
        "Art/2DArt/UIImages/InGame/Classes/StrDex/Slayer/PassiveSkillScreenBackground",
        "Art/2DArt/UIImages/InGame/Classes/StrDex/PassiveSkillScreenStartNodeBackground",
        "Art/2DArt/UIImages/InGame/Classes/StrDexInt/Ascendant/PassiveSkillScreenBackground",
        "Art/2DArt/UIImages/InGame/Classes/StrDexInt/PassiveSkillScreenStartNodeBackground",
        "Art/2DArt/UIImages/InGame/Classes/StrInt/Guardian/PassiveSkillScreenBackground",
        "Art/2DArt/UIImages/InGame/Classes/StrInt/Hierophant/PassiveSkillScreenBackground",
        "Art/2DArt/UIImages/InGame/Classes/StrInt/Inquisitor/PassiveSkillScreenBackground",
        "Art/2DArt/UIImages/InGame/Classes/StrInt/PassiveSkillScreenStartNodeBackground",
    ],
    "divination-card-frames": [
        # The card face itself and its alternate skin, plus the divider that separates
        # reward text from flavour text. These live in UIDivinationImages.txt, not UIImages1.
        "Art/2DItems/Divination/Images/DivinationCard",
        "Art/2DItems/Divination/Images/DivinationCardBottledFuture",
        "Art/2DItems/Divination/Images/DivinationCardDivider",
        # Divination Card Stash tab furniture (MTX). NOT the card face: CardBackground is
        # a fully opaque slot plate and StackCompleteFrame is a border overlay.
        "Art/2DArt/UIImages/InGame/MTX/DivinationCardStash/CardBackground",
        "Art/2DArt/UIImages/InGame/MTX/DivinationCardStash/StackCompleteFrame",
        "Art/2DArt/UIImages/InGame/ItemsSeparatorDivinationCardFrame",
        "Art/2DArt/UIImages/InGame/MTX/DivinationCardStash/4K/CardBackground",
        "Art/2DArt/UIImages/InGame/MTX/DivinationCardStash/4K/StackCompleteFrame",
        "Art/2DArt/UIImages/InGame/4K/ItemsSeparatorDivinationCardFrame",
    ],
    "tree-node-highlights": [
        "Art/2DArt/UIImages/InGame/AtlasScreen/AtlasPassiveMasteryIconHighlight",
        "Art/2DArt/UIImages/InGame/AtlasScreen/NotableFrameHighlight",
        "Art/2DArt/UIImages/InGame/AtlasScreen/NodeFrameHighlight",
    ],
    "item-symbols": [
        "Art/2DArt/UIImages/InGame/ShaperItemSymbol",
        "Art/2DArt/UIImages/InGame/ElderItemSymbol",
        "Art/2DArt/UIImages/InGame/CrusaderItemSymbol",
        "Art/2DArt/UIImages/InGame/EyrieItemSymbol",
        "Art/2DArt/UIImages/InGame/BasiliskItemSymbol",
        "Art/2DArt/UIImages/InGame/JudicatorItemSymbol",
        "Art/2DArt/UIImages/InGame/CleansingFireItemSymbol",
        "Art/2DArt/UIImages/InGame/TangledItemSymbol",
        "Art/2DArt/UIImages/InGame/VeiledItemSymbol",
        "Art/2DArt/UIImages/InGame/SynthesisedItemSymbol",
        "Art/2DArt/UIImages/InGame/FracturedItemSymbol",
        "Art/2DArt/UIImages/InGame/BreachItemSymbol",
        "Art/2DArt/UIImages/InGame/ArchnemesisItemSymbol",
        "Art/2DArt/UIImages/InGame/RosePetalInfluencedItemSymbol",
        "Art/2DArt/UIImages/InGame/ExperimentedUniqueSymbol",
        "Art/2DArt/UIImages/InGame/VestigialUniqueItemsIcons",
        "Art/2DArt/UIImages/InGame/Heist/StolenItemSymbol",
        "Art/2DArt/UIImages/InGame/4K/BreachItemSymbol",
        "Art/2DArt/UIImages/InGame/4K/VestigialUniqueItemsIcons",
        "Art/2DArt/UIImages/Misc/ShaperItemMask",
        "Art/2DArt/UIImages/Misc/ElderItemBackground",
    ],
    "memory-strands": [
        "Art/2DArt/UIImages/InGame/MemeoryStrandsDisplayBacking",
        "Art/2DArt/UIImages/InGame/MemeoryStrandsIcon",
        "Art/2DArt/UIImages/InGame/RosePetalInfluencedItemSymbol",
        "Art/2DArt/UIImages/InGame/ZanaPetalsIcon",
    ],
    "thaumaturgic-dust": [
        "Art/2DArt/UIImages/InGame/Village/Disenchanting/ThaumaturgicDust",
        "Art/2DArt/UIImages/InGame/Village/RecombinateCrafting/ThaumaturgicDustDisplay",
    ],
    # Mercenary UI art: the 4K crops of the art MercenaryClasses names
    # (ClassIcon, HouseIcon, HouseBuffIcon name the non-4K destinations; the same
    # basename sits under 4k/) plus the support tier badges I to V. The data's tiers
    # stop at 3 (3.29.3.3); badges IV and V exist as art with no support using them.
    "mercenaries-4k": [
        *[
            f"Art/2DArt/UIImages/InGame/MercenariesofTrarthus/4k/{kind}{house}"
            for kind in ("House", "HouseBuffIcon")
            for house in ("Azadi", "Bardiya", "Cyaxan", "Keita")
        ],
        *[
            f"Art/2DArt/UIImages/InGame/MercenariesofTrarthus/4k/MercClassIcon{cls}"
            for cls in ("Duelist", "Marauder", "Ranger", "Scion", "Shadow", "Templar", "Witch")
        ],
        *[f"Art/2DArt/UIImages/InGame/MercenariesofTrarthus/4k/MercSupportTier{t}" for t in (1, 2, 3, 4, 5)],
    ],
    # Support-gem socket icons: the coloured sockets drawn beside a socketed
    # support gem (Red, Green, Blue, White) and the highlight overlay, at 1x and 4K.
    "support-sockets": [
        *[
            f"Art/2DArt/UIImages/InGame/{scale}ItemsSupportSocketed{colour}"
            for scale in ("", "4K/")
            for colour in ("Red", "Green", "Blue", "White")
        ],
        "Art/2DArt/UIImages/InGame/ItemsSupportSocketHighlight",
        "Art/2DArt/UIImages/InGame/4K/ItemsSupportSocketHighlight",
    ],
    # Item-socket sprites (inventory sockets, Delve socketed, highlight, active-gem
    # sockets) at 1x and 4K, plus small sprites added in 3.30 that could be the icon
    # drawn before an imbued support's name in a gem tooltip. Candidates for a
    # comparison sheet; none confirmed in-game.
    "item-sockets": [
        *[
            f"Art/2DArt/UIImages/InGame/{scale}ItemsSocket{colour}"
            for scale in ("", "4K/")
            for colour in ("Red", "Green", "Blue", "White")
        ],
        *[
            f"Art/2DArt/UIImages/InGame/{scale}ItemsActiveSocketed{colour}"
            for scale in ("", "4K/")
            for colour in ("Red", "Green", "Blue", "White")
        ],
        "Art/2DArt/UIImages/InGame/ItemsDelveSocketed",  # no 4K variant exists
        "Art/2DArt/UIImages/InGame/ItemSocketHighlight",
        "Art/2DArt/UIImages/InGame/4K/ItemSocketHighlight",
        # 3.30 additions drawn at about 20-65px (names do not say socket or imbue).
        *[
            f"Art/2DArt/UIImages/InGame/Augury/{scale}{name}"
            for scale in ("", "4k/")
            for name in (
                "CardTier1", "CardTier2", "CardTier3", "RewardIconCircleFrame",
                "AuguryRewardIconGems", "AuguryRewardIconExceptionalGems",
            )
        ],
        "Art/2DArt/UIImages/Common/FourDropPanelBox",
        "Art/2DArt/UIImages/InGame/AtlasScreen/AtlasMultinodeNumberFrame",
        "Art/2DArt/UIImages/InGame/AtlasScreen/AtlasMultinodeNumberFrameActive",
    ],
}

# Bundles saved as lossless WebP (the rest use quality 95).
LOSSLESS_BUNDLES = {"support-sockets", "item-sockets", "atlas-allocated-frames"}

# Path of Exile 2 bundles, selected with POE_GAME=2 (point POE_GAME_PATH at the PoE2
# client and OUT_ROOT at a folder of its own: many destination names match PoE1's).
# Regexes over the IDL destination below Art/2DArt/UIImages/, ignoring case.
# All are saved lossless.
_P2 = r"InGame/(4K/)?"
POE2_BUNDLES: dict[str, str] = {
    "item-headers": _P2 + r"(Runic)?ItemsHeader[^/]*",
    "item-headers-hardmode": _P2 + r"HardmodeItemsHeader[^/]*",
    "item-separators": _P2 + r"(ItemsSeparator[^/]*|Separator)",
    "item-symbols": _P2 + r"([^/]*ItemSymbol|ExperimentedUniqueSymbol|VaalItemIcon|TradeableMicroIcon)",
    "gem-popup-titles": _P2 + r"[^/]*GemItemPopupTitleBackground",
    "sockets": _P2 + r"([^/]*Socket(Filled|Empty)[^/]*|Items[^/]*Socket[^/]*|ItemSocketHighlight)",
    "passive-headers": _P2 + r"((Oracle)?(Normal|Notable|Keystone|Ascendancy|Jewel)PassiveHeader[^/]*|PassiveSkillScreenPassivePopupSeparator)",
    # No sprite is named for the keyword popup: these are candidates, unconfirmed.
    "keyword-popup-candidates": r"(Common/(4K/)?PopUpFrame|Misc/(4K/)?Tooltip[^/]*)",
    # The skill panel's support sockets and gem popup, and the socket rings the
    # per-gem lineage art sits in (the per-gem Backing/Item pairs are left out).
    "skill-panel": r"InGame/SkillPanel/((4K/)?(SupportSocket|SkillPanelSocketSupport)[^/]*|SkillPanelPopup/(4K/)?[^/]*|Lineage/(4K/)?(Ring(Str|Dex|Int)|UniqueSocket))",
    # The campaign reward passives around the middle of the tree: icons, their frames
    # and the ring behind them. PassiveSkillQuestStaticRewards.dat names each icon.
    "passive-tree-bonuses": r"InGame/PassiveTree/(BonusIcons/[^/]*|BonusBg[^/]*|PassiveTreeMainCircle[^/]*)",
    # The art drawn behind an allocated passive or mastery. PassiveSkillTreeMasteryArt.dat
    # ActiveEffectImage names each one.
    "passive-mastery-patterns": r"InGame/PassiveMastery/MasteryBackgroundGraphic/[^/]*",
    # Sinister Jewel Socket frame, and the blighted notable frames.
    "passive-special-frames": _P2 + r"(Delirium/VoicesJewel/(4k/)?VoicesJewelFrame|PassiveSkillScreenBlightedNotableFrame[^/]*)",
    # Class and ascendancy portraits, 182x142. PoE2's names carry `Four` (`b` = the
    # second class of an attribute pair); the names without it are PoE1 leftovers.
    "class-icons-4k": r"Common/4K/Icon(Str|Dex|Int|StrDex|StrInt|DexInt)Fourb?(_[^/]+)?",
    # The twelve weapon and skill-group icons of the Gemcutting window:
    # SkillCraftingData.ConsoleIcon at 4K (87x110, the art is the middle 87x87), larger
    # than its Icon (68x68). `Mercenery` and `Soreress` are GGG's spellings.
    "gem-group-icons": r"InGame/ConsoleNew/GemCrafting/4k/C(Assassin|Druid|Gladiator|Huntress|Marauder|Mercenery|Monk|Ranger|Soreress|Templar|Warrior|Witch)",
}


def extract_record(fs: FileSystem, record, out_path: str, lossless: bool = False) -> None:
    dds_bytes = fs.extract_dds(fs.get_file(record.source))
    if not dds_bytes or dds_bytes[:4] != b"DDS ":
        print(f"  SKIP (not a DDS): {record.source}")
        return
    with Image.open(BytesIO(dds_bytes)) as img:
        cropped = img.crop((record.x1, record.y1, record.x2 + 1, record.y2 + 1))
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        if lossless:
            cropped.save(out_path + ".webp", "WEBP", lossless=True, method=6)
        else:
            cropped.save(out_path + ".webp", "WEBP", quality=95, method=6)


def main() -> None:
    fs = FileSystem(GAME_PATH)
    # index by destination for O(1) lookup
    by_dest = {}
    poe2 = os.environ.get("POE_GAME") == "2"
    for idl_path in IDL_FILES:
        try:
            raw = fs.get_file(idl_path)
        except Exception as error:  # noqa: BLE001 - PoE2 may lack the divination IDL
            if not poe2:
                raise
            print(f"  no {idl_path}: {error}")
            continue
        idl = IDLFile()
        idl.read(file_path_or_raw=raw)
        by_dest.update({r.destination: r for r in idl})

    # Expand prefix and regex bundles into explicit destination lists.
    if poe2:
        bundles = {}
        for bundle_name, pattern in POE2_BUNDLES.items():
            regex = re.compile("Art/2DArt/UIImages/" + pattern, re.IGNORECASE)
            bundles[bundle_name] = sorted(d for d in by_dest if regex.fullmatch(d))
    else:
        bundles = dict(BUNDLES)
        for bundle_name, prefix in PREFIX_BUNDLES.items():
            bundles[bundle_name] = sorted(d for d in by_dest if d.startswith(prefix))

    # Optional argv filter: `extract_ui_bundles.py memory-strands item-symbols`
    if len(sys.argv) > 1:
        unknown = [n for n in sys.argv[1:] if n not in bundles]
        if unknown:
            raise SystemExit(f"unknown bundle(s): {unknown}; known: {sorted(bundles)}")
        bundles = {n: bundles[n] for n in sys.argv[1:]}

    total = 0
    missing: list[str] = []
    for bundle_name, destinations in bundles.items():
        print(f"\n== {bundle_name} ({len(destinations)} targets) ==")
        for dest in destinations:
            record = by_dest.get(dest)
            if record is None:
                print(f"  MISSING: {dest}")
                missing.append(dest)
                continue
            # Use the tail of the destination (after InGame/ or Misc/) as the filename
            # but keep class attribute subdir structure for readability.
            tail = dest.split("/InGame/", 1)[-1]
            if tail == dest:
                tail = dest.split("/UIImages/", 1)[-1]
            if tail == dest:
                # Not a UIImages path at all (e.g. the UIDivinationImages card frames).
                tail = dest.rsplit("/", 1)[-1]
            out_path = os.path.join(OUT_ROOT, bundle_name, tail)
            extract_record(fs, record, out_path, lossless=poe2 or bundle_name in LOSSLESS_BUNDLES)
            total += 1
            print(f"  OK  {tail}.webp  ({record.x2 - record.x1 + 1}x{record.y2 - record.y1 + 1})")
    print(f"\nExtracted {total} images to {OUT_ROOT}")
    if missing:
        print(f"Missing {len(missing)} entries — check spelling of destination paths.")


if __name__ == "__main__":
    main()
