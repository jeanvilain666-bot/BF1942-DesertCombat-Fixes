#!/usr/bin/env python3
"""
Restore original BF1942 & Desert Combat files from backup created by install.py.

Usage:
    python restore.py --game-dir "D:\\BF1942DC"
"""

import argparse
import os
import shutil
import sys

from patches.rfa_tool import find_ci


def main() -> int:
    ap = argparse.ArgumentParser(description="Restore original BF1942 files from install.py backup.")
    ap.add_argument("--game-dir", required=True, help="Path to your Battlefield 1942 installation folder")
    ap.add_argument("--backup-dir", default=None, help="Backup folder (default: <game-dir>/_bf1942dc_fixes_backup)")
    ap.add_argument("--dry-run", action="store_true", help="List files that would be restored without writing")
    args = ap.parse_args()

    game_dir = os.path.abspath(args.game_dir)
    backup_dir = os.path.abspath(args.backup_dir) if args.backup_dir else os.path.join(game_dir, "_bf1942dc_fixes_backup")
    if not os.path.isdir(backup_dir):
        print(f"ERROR: Backup directory not found: {backup_dir}", file=sys.stderr)
        return 1

    restored = 0
    for root, _, files in os.walk(backup_dir):
        for fn in files:
            src = os.path.join(root, fn)
            rel = os.path.relpath(src, backup_dir)
            parts = rel.split(os.sep)
            # Handle special d3d9snap_removed folder & legacy Mods/<mod>/Levels/<fn> backups
            if rel.lower().startswith("d3d9snap_removed" + os.sep):
                dst = os.path.join(game_dir, fn)
            elif len(parts) == 4 and parts[0].lower() == "mods" and parts[2].lower() == "levels":
                resolved = find_ci(game_dir, "Mods", parts[1], "Archives", "bf1942", "levels", parts[3])
                dst = resolved or os.path.join(game_dir, "Mods", parts[1], "Archives", "bf1942", "levels", parts[3])
            else:
                dst = os.path.join(game_dir, rel)
            tag = "[DRY-RUN]" if args.dry_run else "[RESTORE]"
            print(f"  {tag} {rel} -> {dst}")
            if not args.dry_run:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)
            restored += 1

    print(f"\nDone: {restored} file(s) {'would be ' if args.dry_run else ''}restored.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
