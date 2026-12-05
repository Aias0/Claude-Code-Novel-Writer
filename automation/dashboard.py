#!/usr/bin/env python3
"""Status dashboard for the serial workspace. Reads derived state; run ./sync-state.sh first for fresh data."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

ICONS = {"idea": "?", "outlined": "o", "drafted": "d", "revised": "r", "scheduled": "s", "published": "P"}


def load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def render(root: Path, sync: bool) -> None:
    if sync:
        subprocess.run([sys.executable, str(root / "automation" / "series_state.py"), "--quiet"], cwd=root, check=False)
    status = load(root / "planning" / "series-status.json")
    health = load(root / "planning" / "system-health.json")
    quality = load(root / "planning" / "quality-metrics.json").get("installments", {})
    if not status:
        print("No series state yet. Run ./sync-state.sh")
        return
    t = status["totals"]
    print("=" * 68)
    print("SERIAL FICTION WRITER")
    print("=" * 68)
    print(f"Installments: {t['installments']}  published: {t['published']}  words drafted: {t['words_drafted']:,}  published: {t['words_published']:,}")
    print(f"Lore: {status['lore']['entities']} entities / {status['lore']['facts']} facts" + (f"  ({len(status['lore']['errors'])} errors)" if status['lore']['errors'] else ""))
    print(f"Open threads: {status['open_threads']}   Open questions: {status['open_questions']}   Inbox: {len(status['inbox_pending'])}")
    if health:
        print(f"Health: {health.get('status')} ({health.get('health_score')}/100)")
    print(f"Next: {status['next_action']}")
    print()
    rows = {row["id"]: row for row in status["installments"]}
    listed = set()
    for arc in status["arcs"]:
        print(f"{arc['id']}  {arc['title']}  [{arc['status'] or '?'}]")
        for ep in arc["installments"]:
            row = rows[ep]
            listed.add(ep)
            extra = row.get("published_at") or row.get("scheduled_for") or ""
            warn = " !" if quality.get(ep, {}).get("warnings") else ""
            print(f"   {ICONS.get(row['status'], ' ')} {ep}  {row['status']:<10} {row['words']:>6,}w  {row['title']}  {extra}{warn}")
    loose = [r for r in status["installments"] if r["id"] not in listed]
    if loose:
        print("(no arc)")
        for row in loose:
            print(f"   {ICONS.get(row['status'], ' ')} {row['id']}  {row['status']:<10} {row['words']:>6,}w  {row['title']}")
    if status["warnings"]:
        print()
        print("WARNINGS")
        for w in status["warnings"][:10]:
            print(f"- {w}")
    print()
    print("Legend: ? idea  o outlined  d drafted  r revised  s scheduled  P published (locked)")
    print("=" * 68)


def main() -> None:
    parser = argparse.ArgumentParser(description="Serial workspace dashboard")
    parser.add_argument("--path", default=str(Path(__file__).resolve().parent.parent))
    parser.add_argument("--no-sync", action="store_true", help="do not refresh derived state first")
    parser.add_argument("--monitor", "-m", action="store_true")
    parser.add_argument("--interval", "-i", type=int, default=30)
    args = parser.parse_args()
    root = Path(args.path)
    if not args.monitor:
        render(root, not args.no_sync)
        return
    try:
        while True:
            print("\033[2J\033[H", end="")
            render(root, not args.no_sync)
            time.sleep(max(1, args.interval))
    except KeyboardInterrupt:
        print("\nMonitoring stopped.")


if __name__ == "__main__":
    main()
