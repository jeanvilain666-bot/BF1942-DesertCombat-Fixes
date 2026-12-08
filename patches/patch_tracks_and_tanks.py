"""
Railroad track obstacle fix & tank torque boost.

1. Disables collision physics on the 7 flat railroad track geometry pieces
   (railroad_*_m1) in bf1942/Objects.rfa so tanks never snag or wedge on train tracks.
2. Boosts c_ETTank engine torque by 1.35x (idempotently tagged with a comment marker
   so re-running never double-boosts!) so tracked vehicles climb low obstacles cleanly.
"""

import os
import re

from . import rfa_tool

FLAT_RAILROAD_PIECES = {
    "objects/buildings/common/railroad_bendl_m1/objects.con",
    "objects/buildings/common/railroad_bendr_m1/objects.con",
    "objects/buildings/common/railroad_newswitch1_m1/objects.con",
    "objects/buildings/common/railroad_newswitch2_m1/objects.con",
    "objects/buildings/common/railroad_newswitch_m1/objects.con",
    "objects/buildings/common/railroad_straight_m1/objects.con",
    "objects/buildings/common/railroad_switch_m1/objects.con",
}

TORQUE_MARKER = "rem [bf1942dc-fixes] tank_torque_1.35x"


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


def _boost_tank_torque(txt: str) -> tuple[str, bool]:
    if "c_ettank" not in txt.lower() or TORQUE_MARKER.lower() in txt.lower():
        return txt, False
    blocks = re.split(r"(?im)(?=^\s*ObjectTemplate\.create\b)", txt)
    changed = False
    out_blocks = []
    for blk in blocks:
        if "c_ettank" in blk.lower():
            def repl(m):
                nonlocal changed
                val = float(m.group(2))
                new_val = round(val * 1.35, 2)
                if new_val > val:
                    changed = True
                return f"{m.group(1)}{new_val:g}{m.group(3)}"

            blk = re.sub(r"(?im)^(\s*ObjectTemplate\.setTorque\s+)([0-9.]+)(.*)$", repl, blk)
        out_blocks.append(blk)
    if not changed:
        return txt, False
    newline = "\r\n" if "\r\n" in txt else "\n"
    return f"{TORQUE_MARKER}{newline}" + "".join(out_blocks), True


def apply_tracks_and_tanks(game_dir: str, backup_dir: str, dry_run: bool = False) -> None:
    tag = "[DRY-RUN]" if dry_run else "[OK]"
    targets = [
        ("bf1942", "Objects.rfa", True),
        ("DesertCombat", "OBJECTS.rfa", False),
        ("DesertCombat", "OBJECTS.rfa.bodies_stay", False),
        ("DesertCombat", "OBJECTS.rfa.orig", False),
        ("DC_Final", "objects.rfa", False),
        ("DC_Final", "objects.rfa.bodies_stay", False),
        ("DC_Final", "objects.rfa.orig", False),
    ]
    for mod, fn, patch_rails in targets:
        p = _find_ci(game_dir, "Mods", mod, "Archives", fn)
        if not p:
            continue
        data, entries = rfa_tool.read_rfa(p)
        repls = {}
        rails = 0
        tanks = 0
        for e in entries:
            nm = e[0]
            nl = nm.lower().replace("\\", "/")
            if patch_rails and nl in FLAT_RAILROAD_PIECES:
                txt = rfa_tool.extract_entry(data, e).decode("latin1", errors="replace")
                new_txt = re.sub(r"(?im)^(\s*ObjectTemplate\.setHasCollisionPhysics\s+)1\b", r"\g<1>0", txt)
                if new_txt != txt:
                    repls[nm] = new_txt.encode("latin1")
                    rails += 1
            elif nl.endswith("physics.con") and "vehicles/land/" in nl:
                txt = rfa_tool.extract_entry(data, e).decode("latin1", errors="replace")
                new_txt, ch = _boost_tank_torque(txt)
                if ch:
                    repls[nm] = new_txt.encode("latin1")
                    tanks += 1
        if repls and not dry_run:
            bk = os.path.join(backup_dir, "Mods", mod, "Archives", fn) if not fn.endswith((".bodies_stay", ".orig")) else None
            rfa_tool.patch_rfa(p, repls, backup_path=bk)
        print(f"  {tag} {mod}/{fn}: rails={rails}, tank_engines={tanks}")
