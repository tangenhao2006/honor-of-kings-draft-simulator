"""
Download hero icons from the Honor of Kings official CDN.

Reads hero IDs from data/herolist.json and downloads each hero's icon
from game.gtimg.cn, saving as {hero_id}.png in assets/hero_icons/.
"""

import json
import os
import sys
import urllib.request
import time

# Fix Windows console encoding for Chinese characters
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERO_LIST_PATH = os.path.join(os.path.dirname(__file__), "data", "herolist.json")
ICON_DIR = os.path.join(os.path.dirname(__file__), "assets", "hero_icons")
ICON_URL_TEMPLATE = "https://game.gtimg.cn/images/yxzj/img201606/heroimg/{eid}/{eid}.jpg"


def download_icons() -> None:
    """Download all hero icons listed in herolist.json."""
    with open(HERO_LIST_PATH, "r", encoding="utf-8") as f:
        heroes = json.load(f)

    os.makedirs(ICON_DIR, exist_ok=True)

    total = len(heroes)
    success = 0
    failed = []

    for i, hero in enumerate(heroes, 1):
        eid = hero["ename"]
        cname = hero["cname"]
        out_path = os.path.join(ICON_DIR, f"{eid}.jpg")

        if os.path.exists(out_path):
            print(f"[{i}/{total}] {eid} ({cname}) — already exists, skipping")
            success += 1
            continue

        url = ICON_URL_TEMPLATE.format(eid=eid)
        print(f"[{i}/{total}] Downloading {eid} ({cname}) ...")

        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = resp.read()
            with open(out_path, "wb") as out:
                out.write(data)
            success += 1
        except Exception as e:
            print(f"  FAILED: {e}")
            failed.append((eid, cname, str(e)))

        # small delay to be polite to the server
        time.sleep(0.1)

    print(f"\nDone: {success}/{total} downloaded successfully.")
    if failed:
        print("Failed heroes:")
        for eid, cname, err in failed:
            print(f"  {eid} ({cname}): {err}")


if __name__ == "__main__":
    download_icons()
