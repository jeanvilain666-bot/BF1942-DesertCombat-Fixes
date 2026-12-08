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


def _find_ci(base_dir: str, *parts: str) -> str | None:
    cur = base_dir
    for part in parts:
        if not os.path.isdir(cur):
            return None
        match = None
        for item in os.listdir(cur):
            if item.lower() == part.lower():
                match = os.path.join(cur, item)
                break
        if match is None:
            return None
        cur = match
    return cur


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

    # 1. Vanilla bf1942 CommonSoldierData.inc
    bf_obj = _find_ci(game_dir, "Mods", "bf1942", "Archives", "Objects.rfa")
    if bf_obj:
        changed = _patch_soldier_ttl(
            bf_obj,
            20000,
            backup_path=os.path.join(backup_dir, "Mods", "bf1942", "Archives", "Objects.rfa"),
            dry_run=dry_run,
        )
        print(f"  {tag} bf1942/Objects.rfa CommonSoldierData.inc -> {'updated' if changed else 'already 20000s'}")

    # 2. DesertCombat & DC_Final: patch live archive to 20000s, sync .bodies_stay, and keep .orig at 10s
    for mod, fn in [("DesertCombat", "OBJECTS.rfa"), ("DC_Final", "objects.rfa")]:
        live = _find_ci(game_dir, "Mods", mod, "Archives", fn)
        if not live:
            continue
        stay = live + ".bodies_stay"
        orig = live + ".orig"
        bk = os.path.join(backup_dir, "Mods", mod, "Archives", fn)

        changed = _patch_soldier_ttl(live, 20000, backup_path=bk, dry_run=dry_run)
        if not dry_run:
            shutil.copy2(live, stay)
            shutil.copy2(live, orig)
            _patch_soldier_ttl(orig, 10)
        print(f"  {tag} {mod}/{fn}: BodiesStay=20000s synced (.bodies_stay & .orig toggle pair updated, changed={changed})")
