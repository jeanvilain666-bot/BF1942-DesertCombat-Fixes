"""
Permanent vehicle wrecks & sinkInToLandAfterDeathSpeed clobber fix.

Sets timeToLiveAfterDeath 20000 and fadeAtTimeToLiveAfterDeath 0 on all armored land
and air vehicles (plus popped tank turrets) across DC_Final, DesertCombat, bf1942,
and custom DC map vehicles (M6-Linebacker, nx_M-923, nx_M-923c).

Crucially, comments out ObjectTemplate.sinkInToLandAfterDeathSpeed on all permanent
templates because BF1942.exe's legacy handler at 0x54baf0 ignores its float argument
and hard-resets timeToLiveAfterDeath=10.0, fadeStart=8.0, fadeAtTimeToLiveAfterDeath=1.
"""

import os
import re

from . import rfa_tool

EXCLUDED_DIRS = {
    "aim-54", "patriotguidedrocket", "sa-3guidedrocket", "guided_tomahawk",
    "fueldrum", "ied", "paraammocrate", "patriot", "sa-3",
    "aa_allies", "flak_38", "defgun", "howitzer_155", "howitzer_155_batt", "mortar",
    "deployed_pkm", "nimitz", "enterprise", "shokaku", "yamato", "princeow",
    "fletcher", "hatsuzuki", "gato", "sub7c", "elco80", "elco80raft",
    "type38", "type38raft", "daihatsu", "lcvp", "lcac", "aa_enterprise", "osa-2",
}


def _find_case_insensitive(base_dir: str, *parts: str) -> str | None:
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


def _is_target_vehicle(entry_name: str, txt: str) -> bool:
    low = entry_name.lower().replace("\\", "/")
    if "/vehicles/" not in low or not low.endswith("/objects.con") or "/ai/" in low:
        return False
    parts = low.split("/")
    if len(parts) < 5:
        return False
    if parts[3] in EXCLUDED_DIRS:
        return False
    tlow = txt.lower()
    return ("playercontrolobject" in tlow) and ("hasarmor 1" in tlow)


def make_vehicle_permanent(txt: str, force_all_armored: bool = False) -> str:
    newline = "\r\n" if "\r\n" in txt else "\n"
    lines = txt.splitlines()

    blocks = []
    cur = []
    for line in lines:
        low = line.strip().lower()
        if not low.startswith("rem ") and re.match(r"^objecttemplate\.(?:create|active)\b", low):
            if cur:
                blocks.append(cur)
            cur = [line]
        else:
            cur.append(line)
    if cur:
        blocks.append(cur)

    final_lines = []
    for blk in blocks:
        first_low = blk[0].strip().lower() if blk else ""
        is_pco = (not first_low.startswith("rem ")) and bool(
            re.match(r"^objecttemplate\.create\s+playercontrolobject\b", first_low)
        )
        has_armor = any(
            (not l.strip().lower().startswith("rem "))
            and bool(re.match(r"^objecttemplate\.hasarmor\s+1\b", l.strip().lower()))
            for l in blk
        )
        has_existing_ttl = any(
            (not l.strip().lower().startswith("rem "))
            and bool(re.match(r"^objecttemplate\.timetoliveafterdeath\b", l.strip().lower()))
            for l in blk
        )

        should_patch = (is_pco and has_armor) or (force_all_armored and has_armor) or has_existing_ttl

        has_ttl = False
        has_fade = False
        out_blk = []
        inserted_marker = False
        for line in blk:
            low = line.strip().lower()
            if should_patch and not low.startswith("rem "):
                if re.match(r"^objecttemplate\.timetoliveafterdeath\b", low):
                    has_ttl = True
                    line = "ObjectTemplate.timeToLiveAfterDeath 20000"
                elif re.match(r"^objecttemplate\.fadeattimetoliveafterdeath\b", low):
                    has_fade = True
                    line = "ObjectTemplate.fadeAtTimeToLiveAfterDeath 0"
                elif re.match(r"^objecttemplate\.sinkintolandafterdeathspeed\b", low):
                    # Comment out: BF1942.exe 0x54baf0 hard-resets ttl=10.0 & fade=1!
                    line = f"rem {line.strip()}"
            out_blk.append(line)
            if (
                ((is_pco and has_armor) or (force_all_armored and has_armor))
                and not inserted_marker
                and (not low.startswith("rem "))
                and re.match(r"^objecttemplate\.hasarmor\s+1\b", low)
            ):
                inserted_marker = True
                out_blk.append("__INSERT_WRECK_PROPS__")

        if (is_pco and has_armor) or (force_all_armored and has_armor):
            missing = []
            if not has_ttl:
                missing.append("ObjectTemplate.timeToLiveAfterDeath 20000")
            if not has_fade:
                missing.append("ObjectTemplate.fadeAtTimeToLiveAfterDeath 0")
            for line in out_blk:
                if line == "__INSERT_WRECK_PROPS__":
                    final_lines.extend(missing)
                else:
                    final_lines.append(line)
        else:
            final_lines.extend(out_blk)

    return newline.join(final_lines) + (newline if txt.endswith(("\r\n", "\n")) else "")


def _patch_single_rfa(
    rfa_path: str,
    backup_path: str | None = None,
    entry_filter=None,
    force_all_armored: bool = False,
    dry_run: bool = False,
) -> int:
    if not rfa_path or not os.path.exists(rfa_path):
        return 0
    data, entries = rfa_tool.read_rfa(rfa_path)
    repls = {}
    for e in entries:
        nm = e[0]
        if e[1] == 0:
            continue
        low = nm.lower().replace("\\", "/")
        if entry_filter is not None:
            if not entry_filter(low):
                continue
            txt = rfa_tool.extract_entry(data, e).decode("latin1", errors="replace")
            new_txt = make_vehicle_permanent(txt, force_all_armored=force_all_armored)
        else:
            if not (low.endswith(".con") or low.endswith(".inc")):
                continue
            txt = rfa_tool.extract_entry(data, e).decode("latin1", errors="replace")
            if _is_target_vehicle(nm, txt):
                new_txt = make_vehicle_permanent(txt)
            elif "timetoliveafterdeath 20000" in txt.lower() and "sinkintolandafterdeathspeed" in txt.lower():
                # Also strip sinkInToLandAfterDeathSpeed clobbers on debris/turret effects (e.g. Heli_Blades_Toss)
                new_txt = make_vehicle_permanent(txt)
            else:
                continue
        if new_txt != txt:
            repls[nm] = new_txt.encode("latin1")
    if repls and not dry_run:
        rfa_tool.patch_rfa(rfa_path, repls, backup_path=backup_path)
    return len(repls)


def apply_vehicles_stay(game_dir: str, backup_dir: str, dry_run: bool = False) -> None:
    targets = [
        ("bf1942", "Objects.rfa"),
        ("DesertCombat", "OBJECTS.rfa"),
        ("DesertCombat", "OBJECTS.rfa.bodies_stay"),
        ("DesertCombat", "OBJECTS.rfa.orig"),
        ("DC_Final", "objects.rfa"),
        ("DC_Final", "objects.rfa.bodies_stay"),
        ("DC_Final", "objects.rfa.orig"),
    ]
    for mod, fn in targets:
        p = _find_case_insensitive(game_dir, "Mods", mod, "Archives", fn)
        if not p:
            continue
        bk = os.path.join(backup_dir, "Mods", mod, "Archives", fn) if not fn.endswith((".bodies_stay", ".orig")) else None
        cnt = _patch_single_rfa(p, backup_path=bk, dry_run=dry_run)
        tag = "[DRY-RUN]" if dry_run else "[OK]"
        print(f"  {tag} {mod}/{fn}: {cnt} vehicle/effect files updated")

    # Custom level vehicles with valid wreck meshes
    level_targets = [
        ("DC_First_Light.rfa", lambda n: "m6linebacker/objects.con" in n),
        ("DC_Al_Nas.rfa", lambda n: "nx_m-923" in n and n.endswith("objects.con")),
        ("DC_Al_Nas_Day2.rfa", lambda n: "nx_m-923" in n and n.endswith("objects.con")),
    ]
    for lvl_rfa, filt in level_targets:
        p = _find_case_insensitive(game_dir, "Mods", "DC_Final", "Archives", "BF1942", "levels", lvl_rfa)
        if not p:
            continue
        bk = os.path.join(backup_dir, "Mods", "DC_Final", "Levels", lvl_rfa)
        cnt = _patch_single_rfa(p, backup_path=bk, entry_filter=filt, force_all_armored=True, dry_run=dry_run)
        tag = "[DRY-RUN]" if dry_run else "[OK]"
        print(f"  {tag} DC_Final/levels/{lvl_rfa}: {cnt} custom vehicle files updated")
