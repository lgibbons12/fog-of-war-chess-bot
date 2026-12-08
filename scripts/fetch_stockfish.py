"""Download the official Stockfish 19 Linux "universal" build into bot/engine_bin/ (standard library only).

Same file as ``scripts/fetch_stockfish.sh``, for machines without curl (the Azure
benchmark containers run this from ``scripts/azure_shard_boot.py``). Skips the
download when the binary is already there. Source:
https://github.com/official-stockfish/Stockfish/releases/tag/sf_19 (GPLv3).
"""
from __future__ import annotations

import io
import os
from pathlib import Path
import shutil
import tarfile
import time
import urllib.request

URL = ("https://github.com/official-stockfish/Stockfish/releases/download/sf_19/"
       "stockfish-linux-x86-64-universal.tar.gz")
NAME = "stockfish-linux-x86-64-universal"


def main() -> None:
    dest = Path(__file__).resolve().parent.parent / "bot" / "engine_bin"
    target = dest / NAME
    if target.is_file():
        print(f"{target} already present")
        return
    dest.mkdir(parents=True, exist_ok=True)
    for attempt in range(5):
        try:
            with urllib.request.urlopen(URL, timeout=120) as response:
                data = response.read()
            break
        except Exception:
            if attempt == 4:
                raise
            time.sleep(2 ** attempt)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for member in tar.getmembers():
            base = os.path.basename(member.name)
            if base in (NAME, "Copying.txt") and member.isfile():
                source = tar.extractfile(member)
                assert source is not None
                out = dest / (NAME if base == NAME else "STOCKFISH-COPYING.txt")
                with open(out, "wb") as handle:
                    shutil.copyfileobj(source, handle)
    target.chmod(0o755)
    print(f"fetched {target} ({target.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
