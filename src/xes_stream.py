"""Stream traces from an XES event log with the standard library.

Shared by data_summary.py and xes_to_table.py, so both read the log the same way.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Iterator


def _local(tag: str) -> str:
    """Drop the XML namespace: '{http://www.xes-standard.org/}event' -> 'event'."""
    return tag.rsplit("}", 1)[-1]


def _attributes(elem: ET.Element) -> dict:
    """Key/value attributes directly under a trace or event; nested events are skipped.

    Values stay the raw strings from the file; callers convert types.
    """
    return {
        child.get("key"): child.get("value")
        for child in elem
        if _local(child.tag) != "event" and child.get("key") is not None
    }


def iter_traces(path: Path) -> Iterator[tuple[dict, list[dict]]]:
    """Yield (trace attributes, [event attributes, ...]) for each trace, in file order.

    Attribute defaults declared in <global> blocks are not traces or events and are never yielded.
    Each finished trace is dropped from memory, so the whole log is never held at once.
    """
    context = ET.iterparse(path, events=("start", "end"))
    _, root = next(context)  # the <log> element
    for kind, elem in context:
        if kind == "end" and _local(elem.tag) == "trace":
            events = [_attributes(child) for child in elem if _local(child.tag) == "event"]
            yield _attributes(elem), events
            root.clear()
