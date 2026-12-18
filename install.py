#!/usr/bin/env python3
"""
BF1942: Desert Combat — Community Bugfix & Enhancement Suite Installer.

Applies all verified binary, physics, AI, wreck/body permanence, railroad/tank,
audio clarity, and launcher fixes to your local Battlefield 1942 + Desert Combat
installation with automatic backups.

Usage:
    python install.py --game-dir "D:\\BF1942DC"
    python install.py --game-dir "D:\\BF1942DC" --dry-run
"""

import argparse
import os
import shutil
import sys

from patches.patch_ai_and_cover import apply_ai_and_cover
from patches.patch_audio_and_bugs import apply_audio_and_bugs
from patches.patch_bf1942_exe import patch_exe
from patches.patch_bodies_stay import apply_bodies_stay, sync_toggle_archives
from patches.patch_sp_coop_maps import apply_sp_coop_maps
from patches.patch_tracks_and_tanks import apply_tracks_and_tanks
from patches.patch_vehicles_stay import apply_vehicles_stay


def install_launcher(repo_dir: str, game_dir: str, dry_run: bool = False) -> None:
    tag = "[DRY-RUN]" if dry_run else "[OK]"
    launcher_src = os.path.join(repo_dir, "launcher")
    for fn in sorted(os.listdir(launcher_src)):
        src = os.path.join(launcher_src, fn)
        if not os.path.isfile(src):
            continue
        dst = os.path.join(game_dir, fn)
        if not dry_run:
            shutil.copy2(src, dst)
        print(f"  {tag} Installed launcher/{fn} -> {dst}")


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Install BF1942 & Desert Combat bug fixes, engine hooks, AI upgrades, and borderless launcher."
    )
    ap.add_argument(
        "--game-dir",
        required=True,
        help="Path to your Battlefield 1942 installation folder (containing BF1942.exe and Mods/)",
    )
    ap.add_argument(
        "--backup-dir",
        default=None,
        help="Where original files are backed up before patching (default: <game-dir>/_bf1942dc_fixes_backup)",
    )
    ap.add_argument("--dry-run", action="store_true", help="Inspect and validate all patches without modifying any files")
    ap.add_argument("--skip-exe", action="store_true", help="Skip BF1942.exe binary hooks & LAA patch")
    ap.add_argument("--skip-ai", action="store_true", help="Skip core AI, DesertCombat AI, and tank wreck cover patches")
    ap.add_argument("--skip-maps", action="store_true", help="Skip SP/Co-op conversion & AI pathfinding for MP-only maps")
    ap.add_argument("--skip-wrecks", action="store_true", help="Skip permanent vehicle wrecks & sinkInToLandAfterDeathSpeed fix")
    ap.add_argument("--skip-bodies", action="store_true", help="Skip permanent fallen soldiers (Bodies Stay) patch")
    ap.add_argument("--skip-tracks", action="store_true", help="Skip railroad track snag removal & tank torque boost")
    ap.add_argument("--skip-audio", action="store_true", help="Skip flag-capture voiceover boost, 64-ch audio & misc fixes")
    ap.add_argument("--no-launcher", action="store_true", help="Do not copy BF1942DC_Launcher.ps1 and .bat wrappers")
    args = ap.parse_args()

    game_dir = os.path.abspath(args.game_dir)
    if not os.path.isdir(game_dir) or not os.path.exists(os.path.join(game_dir, "BF1942.exe")):
        print(f"ERROR: '{game_dir}' does not appear to be a valid BF1942 directory (BF1942.exe not found).", file=sys.stderr)
        return 1

    backup_dir = os.path.abspath(args.backup_dir) if args.backup_dir else os.path.join(game_dir, "_bf1942dc_fixes_backup")
    repo_dir = os.path.dirname(os.path.abspath(__file__))

    print("=" * 72)
    print("BF1942 & Desert Combat — Bugfix & Enhancement Suite Installer")
    print(f"  Game Dir   : {game_dir}")
    print(f"  Backup Dir : {backup_dir}")
    print(f"  Mode       : {'DRY-RUN (no files modified)' if args.dry_run else 'LIVE INSTALL'}")
    print("=" * 72)

    if not args.skip_exe:
        print("\n[1/8] Patching BF1942.exe (LAA + Hooks 1-7)...")
        patch_exe(game_dir, backup_dir, dry_run=args.dry_run)

    if not args.skip_ai:
        print("\n[2/8] Applying Core AI, DesertCombat AI, and Tank Wreck Cover...")
        apply_ai_and_cover(game_dir, backup_dir, dry_run=args.dry_run)

    if not args.skip_maps:
        print("\n[3/8] Adding All MP-Only Maps & Units to Singleplayer / Co-op (with AI Pathfinding)...")
        apply_sp_coop_maps(game_dir, backup_dir, dry_run=args.dry_run)

    if not args.skip_tracks:
        print("\n[4/8] Applying Railroad Track Collision Fix & Tank Torque Boost...")
        apply_tracks_and_tanks(game_dir, backup_dir, dry_run=args.dry_run)

    if not args.skip_audio:
        print("\n[5/8] Applying Flag Capture Audio Boost, 64-Channel Sound & Bug Fixes...")
        apply_audio_and_bugs(game_dir, backup_dir, dry_run=args.dry_run)

    if not args.skip_wrecks:
        print("\n[6/8] Applying Permanent Vehicle Wrecks & sinkInToLandAfterDeathSpeed Fix...")
        apply_vehicles_stay(game_dir, backup_dir, dry_run=args.dry_run)

    if not args.skip_bodies:
        print("\n[7/8] Applying Bodies Stay (Permanent Fallen Soldiers)...")
        apply_bodies_stay(game_dir, backup_dir, dry_run=args.dry_run)

    sync_toggle_archives(game_dir, dry_run=args.dry_run)

    if not args.no_launcher:
        print("\n[8/8] Installing Portable Borderless Fullscreen Launcher...")
        install_launcher(repo_dir, game_dir, dry_run=args.dry_run)

    print("\n" + "=" * 72)
    if args.dry_run:
        print("DRY-RUN COMPLETE — All checks passed. Re-run without --dry-run to apply.")
    else:
        print("ALL PATCHES APPLIED SUCCESSFULLY!")
        print(f"Backups saved to: {backup_dir}")
        print("Launch the game with Play_DesertCombat_Launcher.bat (or restore with restore.py).")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
