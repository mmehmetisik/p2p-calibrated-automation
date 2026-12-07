"""Download the BPI Challenge 2019 event log and verify it against the publisher's checksum.

Source: 4TU.ResearchData, https://doi.org/10.4121/uuid:d06aff4b-79f0-45e6-8ec8-e19730c248f1
License: CC BY 4.0 (author: Boudewijn van Dongen)

Usage:
    python src/download_data.py

The file goes to data/raw/ and is never committed (see .gitignore). Standard library only.
"""

from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

URL = (
    "https://data.4tu.nl/file/"
    "35ed7122-966a-484e-a0e1-749b64e3366d/864493d1-3a58-47f6-ad6f-27f95f995828"
)
FILENAME = "BPI_Challenge_2019.xes"
# Published on the dataset page (checked 2026-12-06).
EXPECTED_SIZE = 728_558_522
EXPECTED_MD5 = "4eb909242351193a61e1c15b9c3cc814"

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "data" / "raw" / FILENAME
CHUNK = 1024 * 1024


def file_digests(path: Path) -> tuple[str, str, int]:
    """Return (md5, sha256, size) of a file, reading it in chunks."""
    md5, sha256, size = hashlib.md5(), hashlib.sha256(), 0
    with path.open("rb") as fh:
        while chunk := fh.read(CHUNK):
            md5.update(chunk)
            sha256.update(chunk)
            size += len(chunk)
    return md5.hexdigest(), sha256.hexdigest(), size


def verify(path: Path) -> str:
    """Check size and MD5 against the publisher and return the SHA-256.

    Fails closed: any mismatch raises, so a corrupted or different file is never used silently.
    """
    md5, sha256, size = file_digests(path)
    if size != EXPECTED_SIZE:
        raise ValueError(f"size mismatch: got {size:,} bytes, expected {EXPECTED_SIZE:,}")
    if md5 != EXPECTED_MD5:
        raise ValueError(f"MD5 mismatch: got {md5}, expected {EXPECTED_MD5}")
    return sha256


def download(url: str, dest: Path) -> None:
    """Stream to <dest>.part and rename at the end, so an interrupted run never leaves a
    half-written file under the final name."""
    part = dest.with_name(dest.name + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": "p2p-calibrated-automation/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as out:
        total = int(response.headers.get("Content-Length") or EXPECTED_SIZE)
        done, next_report = 0, 0
        while chunk := response.read(CHUNK):
            out.write(chunk)
            done += len(chunk)
            if done >= next_report:
                print(f"  {done / 1e6:,.0f} / {total / 1e6:,.0f} MB", flush=True)
                next_report += 50 * CHUNK
    part.replace(dest)


def main() -> int:
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    if TARGET.exists():
        print(f"Found {TARGET.relative_to(ROOT).as_posix()}; verifying instead of downloading.")
    else:
        print(f"Downloading {FILENAME} from 4TU.ResearchData ...", flush=True)
        download(URL, TARGET)
    try:
        sha256 = verify(TARGET)
    except ValueError as err:
        print(f"FAILED: {err}. Delete {TARGET} and run again.", file=sys.stderr)
        return 1
    print(f"OK: {EXPECTED_SIZE:,} bytes; MD5 {EXPECTED_MD5} matches the publisher.")
    print(f"SHA-256: {sha256}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
