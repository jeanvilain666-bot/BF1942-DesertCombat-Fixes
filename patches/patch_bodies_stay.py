"""
Permanent fallen soldiers (Bodies Stay) patcher with launcher toggle archive sync.

Updates CommonSoldierData.inc across bf1942, DesertCombat, and DC_Final so fallen
soldiers persist on the battlefield (timeToLiveAfterDeath 20000), and maintains
paired .bodies_stay / .orig archives so BF1942DC_Launcher.ps1 can toggle Bodies Stay
cleanly without losing any other vehicle/AI/physics fixes.
"""

import os
import re
import shutil

from . import rfa_tool


def _read_soldier_ttl(rfa_path: str) -> float:
    data, entries = rfa_tool.read_rfa(rfa_path)
    for e in entries:
        if e[0].lower().replace("\\", "/").endswith("soldiers/common/commonsoldierdata.inc"):
            txt = rfa_tool.extract_entry(data, e).decode("latin1", errors="replace")
            m = re.search(r"(?im)^\s*ObjectTemplate\.timeToLiveAfterDeath\s+([0-9.]+)", txt)
            if m:
                return float(m.group(1))
    return 10.0


def _patch_soldier_ttl(rfa_path: str, ttl_value: int, backup_path: str | None = None, dry_run: bool = False) -> bool:
    if not rfa_path or not os.path.exists(rfa_path):
        return False
    data, entries = rfa_tool.read_rfa(rfa_path)
    repls = {}
    for e in entries:
        low = e[0].lower().replace("\\", "/")
        if low.endswith("soldiers/common/commonsoldierdata.inc"):
            txt = rfa_tool.extract_entry(data, e).decode("latin1", errors="replace")
            newline = "\r\n" if "\r\n" in txt else "\n"
            new_txt = re.sub(
                r"(?im)^(\s*ObjectTemplate\.timeToLiveAfterDeath\s+)[0-9.]+",
                rf"\g<1>{ttl_value}",
                txt,
            )
            if "timetoliveafterdeath" not in new_txt.lower():
                new_txt = new_txt.rstrip("\r\n") + f"{newline}ObjectTemplate.timeToLiveAfterDeath {ttl_value}{newline}"
            # Ensure sinkInToLandAfterDeathSpeed does not clobber high TTL
            if ttl_value > 10:
                new_txt = re.sub(
                    r"(?im)^(\s*ObjectTemplate\.sinkInToLandAfterDeathSpeed\b.*)$",
                    r"rem \1",
                    new_txt,
                )
            if new_txt != txt:
                repls[e[0]] = new_txt.encode("latin1")
    if repls and not dry_run:
        rfa_tool.patch_rfa(rfa_path, repls, backup_path=backup_path)
    return bool(repls)


def apply_bodies_stay(game_dir: str, backup_dir: str, dry_run: bool = False) -> None:
    tag = "[DRY-RUN]" if dry_run else "[OK]"

    bf_obj = rfa_tool.find_ci(game_dir, "Mods", "bf1942", "Archives", "Objects.rfa")
    if bf_obj:
        changed = _patch_soldier_ttl(
            bf_obj,
            20000,
            backup_path=rfa_tool.backup_path_for(game_dir, backup_dir, bf_obj),
            dry_run=dry_run,
        )
        print(f"  {tag} bf1942/Objects.rfa CommonSoldierData.inc -> {'updated' if changed else 'already 20000s'}")

    for mod, fn in [("DesertCombat", "OBJECTS.rfa"), ("DC_Final", "objects.rfa")]:
        live = rfa_tool.find_ci(game_dir, "Mods", mod, "Archives", fn)
        if not live:
            continue
        changed = _patch_soldier_ttl(
            live,
            20000,
            backup_path=rfa_tool.backup_path_for(game_dir, backup_dir, live),
            dry_run=dry_run,
        )
        print(f"  {tag} {mod}/{fn} CommonSoldierData.inc -> {'updated' if changed else 'already 20000s'}")


def sync_toggle_archives(game_dir: str, dry_run: bool = False) -> None:
    """Sync .bodies_stay (20000s) and .orig (10s) from each live archive once after all patches."""
    tag = "[DRY-RUN]" if dry_run else "[OK]"
    for mod, fn in [("DesertCombat", "OBJECTS.rfa"), ("DC_Final", "objects.rfa")]:
        live = rfa_tool.find_ci(game_dir, "Mods", mod, "Archives", fn)
        if not live:
            continue
        stay = live + ".bodies_stay"
        orig = live + ".orig"
        live_ttl = _read_soldier_ttl(live)
        mode = "BodiesStay=20000s" if live_ttl > 10.0 else "BodiesStay=10s"
        if not dry_run:
            shutil.copy2(live, stay)
            shutil.copy2(live, orig)
            _patch_soldier_ttl(stay, 20000)
            _patch_soldier_ttl(orig, 10)
        print(f"  {tag} {mod}/{fn}: synced .bodies_stay & .orig toggle pair (live {mode})")
