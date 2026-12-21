"""Untrusted display labels. Never use these rules for credentials or routing."""
import re
import unicodedata as ud
from collections import defaultdict


def display(value, uid):
    """Accept Unicode display text, preserving internal spaces and shaping."""
    if isinstance(value, str):
        name = value.strip()
        if (0 < len(name) <= 254
                and any(ud.category(c)[0] in "LNPS" for c in name)
                and all(c in "\u200c\u200d" or ud.category(c)[0] not in "C"
                        and ud.category(c) not in ("Zl", "Zp") for c in name)):
            return name, False
    family = "Tag Manager" if uid.startswith("manager-") else "Wireless Tag"
    return f"{family} · {uid[-6:]}", True


def distinctions(*inventories):
    """Short stable codes only for ambiguous names across the whole comparison."""
    groups = defaultdict(set)
    for inventory in inventories:
        for uid, name in inventory.items():
            key = ud.normalize("NFC", " ".join(name.split()).casefold())
            groups[key].add(uid)
    ambiguous = set().union(*(ids for ids in groups.values() if len(ids) > 1))
    codes = {}
    for uid in ambiguous:
        for size in range(6, 65, 2):
            code = uid[-size:]
            if all(other == uid or other[-size:] != code for other in ambiguous):
                codes[uid] = code
                break
        else:
            codes[uid] = uid
    return codes


def isolate(text):
    """Keep RTL runs from moving adjacent punctuation and identifying codes."""
    if any(ud.bidirectional(c) in ("R", "AL", "AN") for c in text):
        return "\u2068" + text + "\u2069"
    return text


def literal(text):
    """Use a Markdown code span longer than any backtick run in the name."""
    if "_" not in text and re.fullmatch(r"[\w ]+", text):
        return isolate(text)
    fence = chr(96) * (1 + max(map(len, re.findall(r"\x60+", text)), default=0))
    return fence + " " + isolate(text) + " " + fence


def label(name, uid, codes):
    value = literal(name)
    return f"{value} · {codes[uid]}" if uid in codes else value
