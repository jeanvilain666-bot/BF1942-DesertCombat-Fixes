"""
Singleplayer, Co-op, AI & A* Pathfinding generator for all MP-only maps and exclusive units.

1. Fixes map-local and mode-specific AI definitions (e.g. nx_M-923c, camel1/camel2,
   M6-Linebacker passengers, Nimitz, Elco80, CDNRaft, SextonCannon, Hiryu/Hornet,
   IraqKit/SpecOps2, and malformed ObjectTemplate.setObjectTemplate lines).
2. Syncs Conquest-exclusive vehicles into existing Singleplayer maps (Berlin, El_Alamein,
   Bocage_Day2/3, DC_DesertShield, DC_Medina_Ridge, Kursk, Omaha_Beach, etc.).
3. Generates complete SinglePlayer/, SinglePlayerAllied/Axis.con, Coop.con, GameTypes/Coop.con,
   AI.con, AIpathFinding.con, AI/StrategicAreas.con + conditions/prerequisites/Strategies,
   and Refractor 2 binary Pathfinding/*.raw (TiledBitMap + StrategicSearchMap) for every
   MP-only map across bf1942, DesertCombat, and DC_Final (including DC_Twin_Rivers).
"""

import heapq
import math
import os
import re
import struct
from collections import deque

from . import rfa_tool
from .patch_ai_and_cover import CTRL_INFO_LINES

MOD_CHAINS = {
    "bf1942": ["bf1942"],
    "DesertCombat": ["bf1942", "DesertCombat"],
    "DC_Final": ["bf1942", "DesertCombat", "DC_Final"],
}

TARGET_MAPS = {
    "bf1942": [
        "Aberdeen",
        "Coral_sea",
        "Invasion_of_the_Philippines",
        "Liberation_of_Caen",
    ],
    "DesertCombat": [
        "DC_Al_Khafji_Docks",
        "DC_Basrah_Nights",
        "DC_Battle_of_73_Easting",
        "DC_LostVillage",
        "DC_Medina_Ridge",
        "DC_No_Fly_Zone",
        "DC_No_Fly_Zone_Day2",
        "DC_Oil_Fields",
        "DC_Operation_Bragg",
        "DC_Sea_Rigs",
        "DC_Urban_Siege",
        "DC_Weapon_Bunkers",
        "Inshallah_Valley",
    ],
    "DC_Final": [
        "Aberdeen",
        "Battle_of_Britain",
        "Coral_sea",
        "DC_Al_Khafji_Docks",
        "DC_Al_Nas",
        "DC_Al_Nas_Day2",
        "DC_Basrah_Nights",
        "DC_Battle_of_73_Easting",
        "DC_Bridge",
        "DC_Coastal_Hammer",
        "DC_Cornered",
        "DC_DustBowl",
        "DC_First_Light",
        "DC_LostVillage",
        "DC_LostVillage_nopara",
        "DC_Medina_Ridge",
        "DC_No_Fly_Zone",
        "DC_No_Fly_Zone_Day2",
        "DC_Oil_Fields",
        "DC_Operation_Bragg",
        "DC_Sea_Rigs",
        "DC_Twin_Rivers",
        "DC_Urban_Siege",
        "DC_Weapon_Bunkers",
        "Invasion_of_the_Philippines",
        "Liberation_of_Caen",
    ],
}

NAVAL_TOKENS = (
    "lcvp", "lcac", "elco80", "type38", "osa", "cdnraft",
    "ptraft", "type38raft", "daihatsu", "gato", "sub7c", "fletcher", "hatsuzuki",
)
AIR_TOKENS = (
    "f16", "f-16", "f14", "f-14", "f15", "f-15", "a10", "a-10", "av8", "av-8",
    "mig29", "su-25", "su25", "mirage", "ac130", "uh-60", "mi8", "mi-8", "mi24",
    "ah64", "ah-64", "h-6", "ah-6", "mh-6", "oh-6", "mh-500", "sa-342", "spitfire",
    "bf109", "mustang", "yak9", "zero", "stuka", "b17", "ju88", "sbd", "il2", "corsair",
    "avenger", "kate", "val", "mosquito", "bf110",
)
CAPITAL_SHIP_SKIP = {
    "yamato", "shokaku", "enterprise", "nimitz", "princeow", "fletcher", "hatsuzuki", "hatsuzuki2",
}

BRIDGE_RE = re.compile(r"(bridge|brdg|pontoon|dock|pier|jetty|rig|platform|deck|catwalk|ramp|walkway|overpass|dam|causeway)", re.I)
BUILDING_RE = re.compile(r"(bldg|house|barracks|hangar|bunker|wall|tower|mosque|factory|depot|hut|tent|building|rock|stone)", re.I)
NO_BLOCK_RE = re.compile(r"(bridge|road|runway|airfield|floor|ceiling|wall_low|fence|gate|open|wreck|waves|tree|bush|grass|shrub|sandbag)", re.I)

CONDITIONS_CON = rfa_tool.crlf("""\
if v_arg1 == host
aiStrategy.createConstantCondition timeCond Fuzzy EqualSmaller Friendly StartTime 200
aiStrategy.setConditionStrength AdvisoryNegative
aiStrategy.setIsAbortCondition 1

aiStrategy.createConstantCondition flankCond Crisp EqualGreater Enemy Front 2
aiStrategy.setConditionStrength Required

aiStrategy.createConstantCondition broadCond Crisp EqualGreater Enemy Front 1
aiStrategy.setConditionStrength Required

aiStrategy.createConstantCondition oneCPCond Crisp EqualSmaller Friendly ControlPoint 1
aiStrategy.setConditionStrength Required

aiStrategy.createConstantCondition fourEnemyCPCond Crisp EqualGreater Enemy ControlPoint 4
aiStrategy.setConditionStrength Required

aiStrategy.createConstantCondition noEnemyBaseCond Crisp Equal Enemy Base 0
aiStrategy.setConditionStrength Required

aiStrategy.createConstantCondition dominatingCond Crisp EqualSmaller Enemy ControlPoint 1
aiStrategy.setConditionStrength Required
endIf
""")

PREREQUISITES_CON = rfa_tool.crlf("""\
if v_arg1 == host
aiStrategy.createPrerequisite flankPrereq
aiStrategy.addCondition flankCond     5.0

aiStrategy.createPrerequisite broadPrereq
aiStrategy.addCondition broadCond     5.0

aiStrategy.createPrerequisite breakOutPrereq
aiStrategy.addCondition oneCPCond        15.0
aiStrategy.addCondition fourEnemyCPCond  15.0

aiStrategy.createPrerequisite cleanUpPrereq
aiStrategy.addCondition dominatingCond   5.0
aiStrategy.addCondition noEnemyBaseCond  5.0
endIf
""")

STRATEGIES_CON = rfa_tool.crlf("""\
if v_arg1 == host
aiStrategy.createStrategy flank
aiStrategy.Aggression 0.75
aiStrategy.NumberOfAttacks 2
aiStrategy.NumberOfDefences 1
aiStrategy.TimeLimit 360
aiStrategy.setPrerequisite flankPrereq
aiStrategy.setStrategicObjectsModifier Centre 2.0 Owned
aiStrategy.setStrategicObjectsModifier ControlPoint 2.0
aiStrategy.setStrategicObjectsModifier Flank  5.0 Hostile
aiStrategy.setStrategicObjectsModifier Flank  5.0 Neutral
aiStrategy.setStrategicObjectsModifier Centre 0.5 Hostile
aiStrategy.setStrategicObjectsModifier Centre 0.5 Neutral
aiStrategy.setStrategicObjectsModifier Front 10.0 Owned
aiStrategy.setStrategicObjectsModifier Safe   0.25 Owned

aiStrategy.createStrategy broad
aiStrategy.Aggression 1.0
aiStrategy.NumberOfAttacks 3
aiStrategy.NumberOfDefences 0
aiStrategy.TimeLimit 360
aiStrategy.setPrerequisite broadPrereq
aiStrategy.setStrategicObjectsModifier Base         0.5 Hostile
aiStrategy.setStrategicObjectsModifier Close        0.5 Hostile
aiStrategy.setStrategicObjectsModifier Base         0.5 Neutral
aiStrategy.setStrategicObjectsModifier Close        0.5 Neutral
aiStrategy.setStrategicObjectsModifier ControlPoint 2.0
aiStrategy.setStrategicObjectsModifier ChokePoint   5.0
aiStrategy.setStrategicObjectsModifier Safe         0.25 Owned

aiStrategy.createStrategy breakOut
aiStrategy.Aggression 1.0
aiStrategy.NumberOfAttacks 2
aiStrategy.NumberOfDefences 0
aiStrategy.setPrerequisite breakOutPrereq
aiStrategy.setStrategicObjectsModifier Base         0.25 Hostile
aiStrategy.setStrategicObjectsModifier Close        0.25 Hostile
aiStrategy.setStrategicObjectsModifier Base         0.25 Neutral
aiStrategy.setStrategicObjectsModifier Close        0.25 Neutral
aiStrategy.setStrategicObjectsModifier ChokePoint   3.0
aiStrategy.setStrategicObjectsModifier ControlPoint 2.0
aiStrategy.setStrategicObjectsModifier Flank  10.0

aiStrategy.createStrategy cleanUp
aiStrategy.Aggression 0.85
aiStrategy.NumberOfAttacks 2
aiStrategy.NumberOfDefences 1
aiStrategy.setPrerequisite cleanUpPrereq
aiStrategy.setStrategicObjectsModifier ControlPoint 2.0
aiStrategy.setStrategicObjectsModifier Safe   0.5 Owned
endIf
""")

BOTS_CON = rfa_tool.crlf("""\
console.useRelativePaths 0
run bf1942/game/common/Britishnames
run bf1942/game/common/germannames
console.useRelativePaths 1
""")


def _make_simple_vehicle_ai(tpl: str, max_speed: float = 14.0, is_naval: bool = False, equip: int = 5) -> bytes:
    it_env = "ITNaval" if is_naval else "ITGround"
    vnum = 3 if is_naval else 0
    lod_h = -1.5 if is_naval else 0.25
    extra = "" if is_naval else f"""\
aiTemplatePlugIn.create Cover {tpl}Cover
aiTemplatePlugIn.coverValue 15.0
aiTemplate.addType ITBiological
aiTemplate.addType ITCover
aiTemplate.addPlugIn {tpl}Cover
"""
    return rfa_tool.crlf(f"""\
aiTemplatePlugIn.create Unit {tpl}Unit
aiTemplatePlugIn.equipmentType {equip}
aiTemplatePlugIn.setStrategicStrength 0 1
aiTemplatePlugIn.setStrategicStrength 1 0

aiTemplatePlugIn.create Mobile {tpl}Mobile
aiTemplatePlugIn.vehicleNumber {vnum}
aiTemplatePlugIn.maxSpeed {max_speed}
aiTemplatePlugIn.turnRadius 30.0
aiTemplatePlugIn.coverSearchRadius 50.0
aiTemplatePlugIn.lodHeight {lod_h}

aiTemplatePlugIn.create Physical {tpl}Physical
aiTemplatePlugIn.setStrType LightArmour

aiTemplatePlugIn.create ControlInfo {tpl}Ctrl
{CTRL_INFO_LINES}

aiTemplate.create {tpl}
aiTemplate.addType ITUnit
aiTemplate.addType ITMobile
aiTemplate.addType {it_env}
aiTemplate.degeneration 15
aiTemplate.allowedTimeDiff 2
aiTemplate.basicTemp 10
aiTemplate.commonKnowledge 0
aiTemplate.addPlugIn {tpl}Unit
aiTemplate.addPlugIn {tpl}Physical
aiTemplate.addPlugIn {tpl}Ctrl
aiTemplate.addPlugIn {tpl}Mobile
{extra}""")


def _make_seat_or_gun_ai(tpl: str, select_key: str = "PIMenuSelect2", it_type: str = "ITGround", armed: bool = False) -> bytes:
    arms = f"aiTemplatePlugIn.create Armament {tpl}Arms\r\naiTemplatePlugIn.setIsAntiAircraft 1\r\n" if armed else ""
    arms_plug = f"aiTemplate.addPlugIn {tpl}Arms\r\n" if armed else ""
    equip = 4 if armed else 8
    return rfa_tool.crlf(f"""\
{arms}aiTemplatePlugIn.create Unit {tpl}Unit
aiTemplatePlugIn.equipmentType {equip}
aiTemplatePlugIn.setStrategicStrength 0 1
aiTemplatePlugIn.setStrategicStrength 1 0
aiTemplatePlugIn.setSelectKey {select_key}
aiTemplatePlugIn.setHasExposedSoldier 1

aiTemplatePlugIn.create ControlInfo {tpl}Ctrl
{CTRL_INFO_LINES}
aiTemplatePlugIn.setCameraRelativeMinRotationDeg -360/-60/0
aiTemplatePlugIn.setCameraRelativeMaxRotationDeg 360/45/0

aiTemplate.create {tpl}
aiTemplate.addType ITUnit
aiTemplate.addType {it_type}
aiTemplate.degeneration 15
aiTemplate.allowedTimeDiff 2
aiTemplate.basicTemp 5
aiTemplate.commonKnowledge 0
aiTemplate.secondary 1
{arms_plug}aiTemplate.addPlugIn {tpl}Unit
aiTemplate.addPlugIn {tpl}Ctrl
""")


def _wire_ai_run(con_txt: str) -> str:
    if "ai/objects" in con_txt.lower():
        return con_txt
    return con_txt.rstrip() + "\r\nif v_arg1 == host\r\nrun AI/Objects\r\nendIf\r\n"


def _clean_object_spawn_templates(txt: str) -> str:
    """Strip malformed bare ObjectTemplate.setObjectTemplate <team> lines lacking a template name."""
    out = []
    for line in txt.splitlines():
        if re.match(r"^\s*ObjectTemplate\.setObjectTemplate\s+\d+\s*$", line, re.I):
            continue
        out.append(line)
    return "\r\n".join(out) + "\r\n"


def _parse_spawner_blocks(txt: str) -> list[tuple[str, list[str]]]:
    blocks = []
    cur_name = None
    cur_lines = []
    for line in txt.splitlines():
        s = line.strip()
        m = re.match(r"^ObjectTemplate\.create\s+ObjectSpawner\s+(\S+)", s, re.I)
        if m and not s.lower().startswith("rem "):
            if cur_name is not None:
                blocks.append((cur_name, cur_lines))
            cur_name = m.group(1)
            cur_lines = [line]
        elif cur_name is not None:
            cur_lines.append(line)
    if cur_name is not None:
        blocks.append((cur_name, cur_lines))
    return blocks


def _parse_object_placements(txt: str) -> list[tuple[str, float, float, float, list[str]]]:
    out = []
    cur_name = None
    cur_lines = []
    pos = (0.0, 0.0, 0.0)
    for line in txt.splitlines():
        s = line.strip()
        if not s or s.lower().startswith("rem "):
            continue
        m = re.match(r"^Object\.create\s+(\S+)", s, re.I)
        if m:
            if cur_name is not None:
                out.append((cur_name, pos[0], pos[1], pos[2], cur_lines))
            cur_name = m.group(1)
            cur_lines = [line]
            pos = (0.0, 0.0, 0.0)
        elif cur_name is not None:
            cur_lines.append(line)
            mp = re.match(r"^Object\.absolutePosition\s+([^/]+)/([^/]+)/([^\s]+)", s, re.I)
            if mp:
                try:
                    pos = (float(mp.group(1)), float(mp.group(2)), float(mp.group(3)))
                except ValueError:
                    pass
    if cur_name is not None:
        out.append((cur_name, pos[0], pos[1], pos[2], cur_lines))
    return out


def _sync_conquest_vehicles_to_sp(files_by_rel: dict[str, tuple[str, bytes]]) -> dict[str, bytes]:
    """Sync Conquest-exclusive vehicle spawners into existing SinglePlayer/ configs."""
    repls = {}
    cq_tpl_e = files_by_rel.get("conquest/objectspawntemplates.con")
    sp_tpl_e = files_by_rel.get("singleplayer/objectspawntemplates.con")
    if not cq_tpl_e or not sp_tpl_e:
        return repls

    cq_tpl_clean = _clean_object_spawn_templates(cq_tpl_e[1].decode("latin1", "replace"))
    sp_tpl_orig = sp_tpl_e[1].decode("latin1", "replace")
    sp_tpl_clean = _clean_object_spawn_templates(sp_tpl_orig)

    def spawned_set(txt: str) -> set[str]:
        return {
            m.group(1).lower()
            for m in re.finditer(r"(?im)^\s*ObjectTemplate\.setObjectTemplate\s+\d+\s+(\S+)", txt)
        }

    sp_vehicles = spawned_set(sp_tpl_clean)
    cq_blocks = _parse_spawner_blocks(cq_tpl_clean)
    sp_blocks = _parse_spawner_blocks(sp_tpl_clean)
    sp_by_low = {n.lower(): i for i, (n, _) in enumerate(sp_blocks)}

    added_spawners = set()
    changed_tpl = sp_tpl_clean != sp_tpl_orig
    for cname, clines in cq_blocks:
        c_txt = "\n".join(clines)
        c_vehs = spawned_set(c_txt)
        missing_vehs = c_vehs - sp_vehicles
        if not missing_vehs or missing_vehs.issubset(CAPITAL_SHIP_SKIP):
            continue
        if cname.lower() in sp_by_low:
            sp_blocks[sp_by_low[cname.lower()]] = (cname, clines)
        else:
            sp_blocks.append((cname, clines))
            added_spawners.add(cname.lower())
        sp_vehicles |= c_vehs
        changed_tpl = True

    if changed_tpl:
        rebuilt = "\r\n\r\n".join("\r\n".join(lines) for _, lines in sp_blocks) + "\r\n"
        repls[sp_tpl_e[0]] = rfa_tool.crlf(rebuilt)

    cq_sp_e = files_by_rel.get("conquest/objectspawns.con")
    sp_sp_e = files_by_rel.get("singleplayer/objectspawns.con")
    if added_spawners and cq_sp_e and sp_sp_e:
        cq_places = _parse_object_placements(cq_sp_e[1].decode("latin1", "replace"))
        sp_txt = sp_sp_e[1].decode("latin1", "replace")
        extra = []
        for pname, _, _, _, plines in cq_places:
            if pname.lower() in added_spawners:
                extra.append("\r\n".join(plines))
        if extra:
            repls[sp_sp_e[0]] = rfa_tool.crlf(sp_txt.rstrip() + "\r\n\r\n" + "\r\n\r\n".join(extra) + "\r\n")

    return repls


def _patch_if_changed(rfa_path: str, repls: dict[str, bytes], backup_path: str | None, dry_run: bool) -> bool:
    """Patch only entries whose bytes differ from the archive's current contents."""
    if not repls:
        return False
    data, entries = rfa_tool.read_rfa(rfa_path)
    cur = {e[0].lower().replace("\\", "/"): (e[0], e) for e in entries}
    diff = {}
    for k, new_b in repls.items():
        kl = k.lower().replace("\\", "/")
        if kl in cur:
            orig_name, ent = cur[kl]
            if rfa_tool.extract_entry(data, ent) == new_b:
                continue
            diff[orig_name] = new_b
        else:
            diff[k] = new_b
    if not diff:
        return False
    if not dry_run:
        rfa_tool.patch_rfa(rfa_path, diff, backup_path=backup_path)
    return True


_LOCAL_FIX_MAPS = {
    "dc_al_nas",
    "dc_al_nas_day2",
    "dc_cornered",
    "dc_first_light",
    "dc_lostvillage",
    "dc_lostvillage_nopara",
    "dc_medina_ridge",
    "dc_urban_siege",
    "invasion_of_the_philippines",
    "liberation_of_caen",
    "coral_sea",
}


def _fix_map_local_objects(rfa_path: str, map_key: str, backup_path: str, dry_run: bool) -> int:
    if map_key not in _LOCAL_FIX_MAPS or not os.path.exists(rfa_path):
        return 0
    data, entries = rfa_tool.read_rfa(rfa_path)
    by_rel = {}
    pfx = None
    for e in entries:
        if e[1] == 0:
            continue
        parts = e[0].replace("\\", "/").split("/")
        if len(parts) >= 4:
            if pfx is None:
                pfx = "/".join(parts[:3])
            rel = "/".join(parts[3:]).lower()
            if rel.startswith("objects/") and rel.endswith(".con"):
                by_rel[rel] = (e[0], rfa_tool.extract_entry(data, e))
    if not pfx:
        return 0

    repls = {}

    if map_key in ("dc_al_nas", "dc_al_nas_day2"):
        for truck in ("nx_m-923", "nx_m-923c"):
            ce = by_rel.get(f"objects/{truck}/{truck}.con")
            if ce:
                txt = ce[1].decode("latin1", "replace")
                nt = _wire_ai_run(txt)
                if nt != txt:
                    repls[ce[0]] = rfa_tool.crlf(nt)
        ai_m = by_rel.get("objects/nx_m-923/ai/objects.con")
        if ai_m:
            txt = ai_m[1].decode("latin1", "replace")
            if "aitemplate.create nx_m-923passenger" not in txt.lower():
                seat = _make_seat_or_gun_ai("nx_M-923Passenger", "PIMenuSelect2", it_type="ITGround", armed=False).decode("latin1")
                repls[ai_m[0]] = rfa_tool.crlf(txt.rstrip() + "\r\n" + seat)
        ai_c = by_rel.get("objects/nx_m-923c/ai/objects.con")
        if ai_c:
            txt = ai_c[1].decode("latin1", "replace")
            if "aitemplate.create nx_m-923c\r" not in txt.lower() and "aitemplate.create nx_m-923c\n" not in txt.lower():
                nt = (
                    txt.replace("nx_M-923Passenger", "nx_M-923cPassenger")
                    .replace("nx_M-923Mobile", "nx_M-923cMobile")
                    .replace("nx_M-923Cover", "nx_M-923cCover")
                    .replace("nx_M-923Unit", "nx_M-923cUnit")
                    .replace("nx_M-923Physical", "nx_M-923cPhysical")
                    .replace("nx_M-923Ctrl", "nx_M-923cCtrl")
                    .replace("aiTemplate.create nx_M-923\r", "aiTemplate.create nx_M-923c\r")
                    .replace("aiTemplate.create nx_M-923\n", "aiTemplate.create nx_M-923c\n")
                )
            else:
                nt = txt
            if "aitemplate.create nx_m-923cpassenger" not in nt.lower():
                seat = _make_seat_or_gun_ai("nx_M-923cPassenger", "PIMenuSelect2", it_type="ITGround", armed=False).decode("latin1")
                nt = nt.rstrip() + "\r\n" + seat
            if nt != txt:
                repls[ai_c[0]] = rfa_tool.crlf(nt)
        for camel in ("camel1", "camel2"):
            ce = by_rel.get(f"objects/{camel}/{camel}.con")
            if ce:
                txt = ce[1].decode("latin1", "replace")
                nt = _wire_ai_run(txt)
                if nt != txt:
                    repls[ce[0]] = rfa_tool.crlf(nt)
            ai_key = f"objects/{camel}/ai/objects.con"
            ai_bytes = _make_simple_vehicle_ai(camel, max_speed=10.0, is_naval=False, equip=5)
            cur = by_rel.get(ai_key)
            if cur is None or cur[1] != ai_bytes:
                repls[cur[0] if cur else f"{pfx}/objects/{camel}/AI/Objects.con"] = ai_bytes

    elif map_key == "dc_cornered":
        gr = by_rel.get("objects/dc_graffiti-pwnd_m1/objects.con")
        if gr:
            txt = gr[1].decode("latin1", "replace")
            if "//objecttemplate." in txt.lower():
                nt = re.sub(r"(?im)^(\s*)//(ObjectTemplate\.)", r"\1rem \2", txt)
                if nt != txt:
                    repls[gr[0]] = rfa_tool.crlf(nt)

    elif map_key == "dc_medina_ridge":
        fb = by_rel.get("objects/flagbox/objects.con")
        if fb:
            txt = fb[1].decode("latin1", "replace")
            nt = re.sub(r"(?im)^(\s*)ObjectTemplate\.aiTemplate\s+FBI\b", r"\1rem ObjectTemplate.aiTemplate FBI", txt)
            if nt != txt:
                repls[fb[0]] = rfa_tool.crlf(nt)

    elif map_key == "dc_first_light":
        m6 = by_rel.get("objects/m6linebacker/objects.con")
        if m6:
            txt = m6[1].decode("latin1", "replace")
            nt = txt.replace(
                "ObjectTemplate.aiTemplate M6-Linebacker_Passenger1", "ObjectTemplate.aiTemplate M2A3_Passenger1"
            ).replace(
                "ObjectTemplate.aiTemplate M6-Linebacker_Passenger2", "ObjectTemplate.aiTemplate M2A3_Passenger2"
            )
            if nt != txt:
                repls[m6[0]] = rfa_tool.crlf(nt)
        for w in ("controltowerwreck", "ladawreck", "mig29wreck", "mil_hangar_wrecked"):
            we = by_rel.get(f"objects/{w}/objects.con")
            if we:
                txt = we[1].decode("latin1", "replace")
                nt = re.sub(
                    r"(?im)^(\s*ObjectTemplate\.aiTemplate\s+)mil_tent\b",
                    r"\1bunker1_M1",
                    txt,
                )
                if nt != txt:
                    repls[we[0]] = rfa_tool.crlf(nt)

    elif map_key in ("dc_lostvillage", "dc_lostvillage_nopara"):
        sp2 = by_rel.get("objects/iraqkit/specops2/objects.con")
        if sp2:
            txt = sp2[1].decode("latin1", "replace")
            nt = txt.replace("ObjectTemplate.aiTemplate SpecOps2", "ObjectTemplate.aiTemplate SpecOps")
            if nt != txt:
                repls[sp2[0]] = rfa_tool.crlf(nt)

    elif map_key == "dc_urban_siege":
        nim = by_rel.get("objects/nimitz/nimitz.con")
        if nim:
            txt = nim[1].decode("latin1", "replace")
            nt = _wire_ai_run(txt)
            if nt != txt:
                repls[nim[0]] = rfa_tool.crlf(nt)

    elif map_key == "invasion_of_the_philippines":
        el = by_rel.get("objects/elco80/objects.con")
        if el:
            txt = el[1].decode("latin1", "replace")
            if "objecttemplate.aitemplate elco80ai" not in txt.lower():
                nt = re.sub(
                    r"(?im)^(\s*ObjectTemplate\.create\s+PlayerControlObject\s+Elco80\b.*)$",
                    r"\1\r\nObjectTemplate.aiTemplate Elco80AI",
                    txt,
                    count=1,
                )
                if nt != txt:
                    repls[el[0]] = rfa_tool.crlf(nt)

    elif map_key == "liberation_of_caen":
        cdn_ai_bytes = _make_simple_vehicle_ai("CDNRaftAI", max_speed=8.0, is_naval=True, equip=7) + _make_seat_or_gun_ai(
            "CDNRaftPassengerAI", "PIMenuSelect2", it_type="ITNaval", armed=False
        )
        cur = by_rel.get("objects/cdnraft/ai/objects.con")
        if cur is None or cur[1] != cdn_ai_bytes:
            repls[cur[0] if cur else f"{pfx}/Objects/CDNRaft/AI/Objects.con"] = cdn_ai_bytes

        pt_con = by_rel.get("objects/paratrooperspawnobject/paratrooperspawnobject.con")
        if pt_con:
            txt = pt_con[1].decode("latin1", "replace")
            nt = _wire_ai_run(txt)
            if nt != txt:
                repls[pt_con[0]] = rfa_tool.crlf(nt)
        sexton_ai = _make_seat_or_gun_ai("SextonCannon", "PIMenuSelect1", it_type="ITGround", armed=True)
        cur_s = by_rel.get("objects/paratrooperspawnobject/ai/objects.con")
        if cur_s is None or cur_s[1] != sexton_ai:
            repls[cur_s[0] if cur_s else f"{pfx}/Objects/ParaTrooperSpawnObject/AI/Objects.con"] = sexton_ai

    elif map_key == "coral_sea":
        for ship, hull_ai, aa_pfx in [("Hiryu", "HiryuAI", "ShokakuAABattery"), ("Hornet", "HornetAI", "Enterprise_AABattery")]:
            con_e = by_rel.get(f"objects/{ship.lower()}/{ship.lower()}.con")
            if con_e:
                txt = con_e[1].decode("latin1", "replace")
                nt = _wire_ai_run(txt)
                if nt != txt:
                    repls[con_e[0]] = rfa_tool.crlf(nt)
            obj_e = by_rel.get(f"objects/{ship.lower()}/objects.con")
            if obj_e:
                txt = obj_e[1].decode("latin1", "replace")
                nt = txt
                if f"objecttemplate.aitemplate {hull_ai.lower()}" not in nt.lower():
                    nt = re.sub(
                        rf"(?im)^(\s*ObjectTemplate\.create\s+PlayerControlObject\s+{ship}\b.*)$",
                        rf"\1\r\nObjectTemplate.aiTemplate {hull_ai}",
                        nt,
                        count=1,
                    )
                for idx in range(1, 5):
                    bat = f"{aa_pfx}{idx}"
                    if f"{bat.lower()}" in nt.lower() and f"aitemplate {bat.lower()}ai" not in nt.lower():
                        nt = re.sub(
                            rf"(?im)^(\s*ObjectTemplate\.create\s+PlayerControlObject\s+{bat}\b.*)$",
                            rf"\1\r\nObjectTemplate.aiTemplate {bat}AI",
                            nt,
                            count=1,
                        )
                if nt != txt:
                    repls[obj_e[0]] = rfa_tool.crlf(nt)
            ai_parts = [_make_simple_vehicle_ai(hull_ai, max_speed=10.0, is_naval=True, equip=12)]
            for idx in range(1, 5):
                ai_parts.append(_make_seat_or_gun_ai(f"{aa_pfx}{idx}AI", f"PIMenuSelect{idx + 1}", it_type="ITNaval", armed=True))
            ai_bytes = b"".join(ai_parts)
            cur_ai = by_rel.get(f"objects/{ship.lower()}/ai/objects.con")
            if cur_ai is None or cur_ai[1] != ai_bytes:
                repls[cur_ai[0] if cur_ai else f"{pfx}/Objects/{ship}/AI/Objects.con"] = ai_bytes

    if _patch_if_changed(rfa_path, repls, backup_path, dry_run):
        return len(repls)
    return 0


# ==============================================================================
# Refractor 2 Binary Pathfinding Generator (TiledBitMap + StrategicSearchMap)
# ==============================================================================

def _parse_terrain_params(terrain_con: str) -> tuple[int, float, float]:
    ws_m = re.search(r"(?i)GeometryTemplate\.worldSize\s+(\d+)", terrain_con)
    ys_m = re.search(r"(?i)GeometryTemplate\.yScale\s+([0-9.+-]+)", terrain_con)
    wl_m = re.search(r"(?i)GeometryTemplate\.waterLevel\s+([0-9.+-]+)", terrain_con)
    ws = int(ws_m.group(1)) if ws_m else 2048
    ys = float(ys_m.group(1)) if ys_m else 0.6
    wl = float(wl_m.group(1)) if wl_m else -1000.0
    return ws, ys, wl


def _parse_static_objects(static_con: str) -> list[tuple[str, float, float, float, float]]:
    objs = []
    cur_tpl = None
    cur_pos = None
    cur_yaw = 0.0
    for raw in static_con.splitlines():
        s = raw.strip()
        if not s or s.lower().startswith("rem "):
            continue
        m = re.match(r"^Object\.create\s+(\S+)", s, re.I)
        if m:
            if cur_tpl and cur_pos:
                objs.append((cur_tpl, cur_pos[0], cur_pos[1], cur_pos[2], cur_yaw))
            cur_tpl = m.group(1)
            cur_pos = None
            cur_yaw = 0.0
        elif cur_tpl:
            mp = re.match(r"^Object\.absolutePosition\s+([^/]+)/([^/]+)/([^\s]+)", s, re.I)
            if mp:
                try:
                    cur_pos = (float(mp.group(1)), float(mp.group(2)), float(mp.group(3)))
                except ValueError:
                    pass
            mr = re.match(r"^Object\.rotation\s+([^/]+)/", s, re.I)
            if mr:
                try:
                    cur_yaw = float(mr.group(1))
                except ValueError:
                    pass
    if cur_tpl and cur_pos:
        objs.append((cur_tpl, cur_pos[0], cur_pos[1], cur_pos[2], cur_yaw))
    return objs


def _paint_disk(grid: bytearray, M: int, wx: float, wz: float, radius_m: float, val: int) -> None:
    cx = int(wx * 0.5)
    cz = int(wz * 0.5)
    r = max(1, int(math.ceil(radius_m * 0.5)))
    r2 = r * r
    z0, z1 = max(0, cz - r), min(M - 1, cz + r)
    x0, x1 = max(0, cx - r), min(M - 1, cx + r)
    for gz in range(z0, z1 + 1):
        dz2 = (gz - cz) * (gz - cz)
        row = gz * M
        for gx in range(x0, x1 + 1):
            if (gx - cx) * (gx - cx) + dz2 <= r2:
                grid[row + gx] = val


def _paint_oriented_box(grid: bytearray, M: int, wx: float, wz: float, yaw_deg: float, half_w: float, half_l: float, val: int) -> None:
    rad = math.radians(yaw_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    hw = half_w * 0.5
    hl = half_l * 0.5
    cx, cz = wx * 0.5, wz * 0.5
    bb = int(math.ceil(math.hypot(hw, hl))) + 1
    z0, z1 = max(0, int(cz) - bb), min(M - 1, int(cz) + bb)
    x0, x1 = max(0, int(cx) - bb), min(M - 1, int(cx) + bb)
    for gz in range(z0, z1 + 1):
        dz = gz - cz
        row = gz * M
        for gx in range(x0, x1 + 1):
            dx = gx - cx
            lx = dx * ca - dz * sa
            lz = dx * sa + dz * ca
            if abs(lx) <= hw and abs(lz) <= hl:
                grid[row + gx] = val


def _paint_corridor(grid: bytearray, M: int, x0: float, z0: float, x1: float, z1: float, radius_m: float, val: int) -> None:
    dist = math.hypot(x1 - x0, z1 - z0)
    steps = max(1, int(math.ceil(dist / max(2.0, radius_m * 0.5))))
    for s in range(steps + 1):
        t = s / steps
        _paint_disk(grid, M, x0 + (x1 - x0) * t, z0 + (z1 - z0) * t, radius_m, val)


def _build_passability_grids(
    world_size: int,
    y_scale: float,
    water_level: float,
    hm_raw: bytes,
    static_objs: list[tuple[str, float, float, float, float]],
    safe_land_pts: list[tuple[float, float, float]],
    need_naval: bool,
) -> dict[str, bytearray]:
    M = world_size // 2  # 2m resolution
    N = int(round((len(hm_raw) // 2) ** 0.5))
    hvals = struct.unpack(f"<{N * N}H", hm_raw[: N * N * 2])
    scale = y_scale / 256.0
    hm = [v * scale for v in hvals]
    inv_cell = N / float(world_size)

    tan_tank = math.tan(math.radians(30.0))
    tan_inf = math.tan(math.radians(38.0))
    tan_car = math.tan(math.radians(23.0))

    wl_tank = water_level + 0.1
    wl_inf = water_level - 1.5
    wl_car = water_level + 0.1
    wl_boat = water_level - 1.2
    wl_lc = water_level + 1.2

    # Compute bitmask at heightmap resolution N x N, then expand to M x M
    k = max(1, M // N)
    mask_n = bytearray(N * N)
    for gz in range(N):
        row = gz * N
        gz_n = gz + 1 if gz + 1 < N else gz
        gz_p = gz - 1 if gz > 0 else 0
        row_n = gz_n * N
        row_p = gz_p * N
        for gx in range(N):
            h = hm[row + gx]
            gx_n = gx + 1 if gx + 1 < N else gx
            gx_p = gx - 1 if gx > 0 else 0
            slope = max(
                abs(hm[row + gx_n] - h),
                abs(hm[row + gx_p] - h),
                abs(hm[row_n + gx] - h),
                abs(hm[row_p + gx] - h),
            ) * inv_cell
            m = 0
            if h < wl_tank or slope > tan_tank:
                m |= 1
            if h < wl_inf or slope > tan_inf:
                m |= 2
            if h < wl_car or slope > tan_car:
                m |= 4
            if need_naval:
                if h >= wl_boat:
                    m |= 8
                if h >= wl_lc:
                    m |= 16
            mask_n[row + gx] = m

    def expand_bit(bit_mask: int) -> bytearray:
        out = bytearray(M * M)
        if k == 1 and N == M:
            for i, mv in enumerate(mask_n):
                if mv & bit_mask:
                    out[i] = 1
            return out
        for gz in range(N):
            src_row = mask_n[gz * N : (gz + 1) * N]
            dst_row = bytearray(M)
            for gx, mv in enumerate(src_row):
                if mv & bit_mask:
                    base_x = gx * k
                    for dx in range(k):
                        dst_row[base_x + dx] = 1
            for dz in range(k):
                dz_off = (gz * k + dz) * M
                out[dz_off : dz_off + M] = dst_row
        return out

    grids = {
        "Tank0": expand_bit(1),
        "Infantry1": expand_bit(2),
        "Car4": expand_bit(4),
    }
    if need_naval:
        grids["Boat2"] = expand_bit(8)
        grids["LandingCraft3"] = expand_bit(16)

    # Overlay static buildings (obstacle core) and bridges/platforms (passable decks)
    for tpl, wx, wy, wz, yaw in static_objs:
        if BRIDGE_RE.search(tpl):
            # Mark a generous oriented deck/bridge corridor so bots cross rivers & board rigs/carriers
            for gname in ("Tank0", "Infantry1", "Car4"):
                _paint_oriented_box(grids[gname], M, wx, wz, yaw, 14.0, 44.0, 0)
        elif BUILDING_RE.search(tpl) and not NO_BLOCK_RE.search(tpl):
            if wy >= water_level - 2.0:
                _paint_disk(grids["Tank0"], M, wx, wz, 4.0, 1)
                _paint_disk(grids["Car4"], M, wx, wz, 4.0, 1)

    # Carve passable halos around every ControlPoint, SoldierSpawn & land ObjectSpawn
    for wx, wy, wz in safe_land_pts:
        if wy >= water_level - 0.5:
            for gname in ("Tank0", "Infantry1", "Car4"):
                _paint_disk(grids[gname], M, wx, wz, 10.0, 0)

    # Connect elevated deck spawns within 75m (e.g. DC_Sea_Rigs oil rigs / carriers)
    elevated = [(wx, wz) for wx, wy, wz in safe_land_pts if wy > water_level + 2.0]
    for i in range(len(elevated)):
        x0, z0 = elevated[i]
        # Only connect spawns sitting over water (oil rigs / bridges / carriers)
        gx0 = min(N - 1, max(0, int(x0 * N / world_size)))
        gz0 = min(N - 1, max(0, int(z0 * N / world_size)))
        if hm[gz0 * N + gx0] < water_level:
            for j in range(i + 1, len(elevated)):
                x1, z1 = elevated[j]
                if math.hypot(x1 - x0, z1 - z0) <= 75.0:
                    for gname in ("Tank0", "Infantry1", "Car4"):
                        _paint_corridor(grids[gname], M, x0, z0, x1, z1, 6.0, 0)

    return grids


_Z32 = b"\x00" * 32
_O32 = b"\x01" * 32
_Z64 = b"\x00" * 64
_O64 = b"\x01" * 64
_Z128 = b"\x00" * 128
_O128 = b"\x01" * 128
_ALL_ZERO_LBL = [0] * 1024


def _pack_tiled_bitmap(grid_2m: bytearray, world_size: int, level: int) -> bytes:
    """Serialize BF1942 QuadTree/TiledBitMap (*Level{0,1,2}Map.raw) from 2m passability grid."""
    M = world_size // 2
    l0_log2 = int(round(math.log2(world_size // 64)))
    log2_tx = l0_log2 - level
    log2_ty = l0_log2 - level
    log2_tw = 6 + level
    gw = 1 << log2_tx
    gh = 1 << log2_ty

    out = bytearray(struct.pack("<8I", log2_tx, log2_ty, log2_tw, level, 0, 2, 0, 0xFFFFFFFF))
    step = 1 << level  # in 1m units: 1, 2, 4 -> in 2m units: level0 duplicates 2x2, level1=1x1, level2=2x2 stride

    for ty in range(gh):
        for tx in range(gw):
            if level == 0:
                base_gx = tx * 32
                base_gz = ty * 32
                first_row = grid_2m[base_gz * M + base_gx : base_gz * M + base_gx + 32]
                if (first_row == _Z32 or first_row == _O32) and all(
                    grid_2m[(base_gz + r) * M + base_gx : (base_gz + r) * M + base_gx + 32] == first_row
                    for r in range(1, 32)
                ):
                    out.extend(b"\x00\x00\x00\x00" if first_row[0] == 0 else b"\x01\x00\x00\x00")
                    continue
                words = [0] * 128
                all_zero = True
                all_one = True
                for cy in range(64):
                    gz = base_gz + (cy >> 1)
                    row = gz * M
                    for cx in range(64):
                        v = grid_2m[row + base_gx + (cx >> 1)]
                        if v:
                            all_zero = False
                            bi = cy * 64 + cx
                            words[bi >> 5] |= 1 << (bi & 31)
                        else:
                            all_one = False
            elif level == 1:
                base_gx = tx * 64
                base_gz = ty * 64
                first_row = grid_2m[base_gz * M + base_gx : base_gz * M + base_gx + 64]
                if (first_row == _Z64 or first_row == _O64) and all(
                    grid_2m[(base_gz + r) * M + base_gx : (base_gz + r) * M + base_gx + 64] == first_row
                    for r in range(1, 64)
                ):
                    out.extend(b"\x00\x00\x00\x00" if first_row[0] == 0 else b"\x01\x00\x00\x00")
                    continue
                words = [0] * 128
                all_zero = True
                all_one = True
                for cy in range(64):
                    row = (base_gz + cy) * M
                    for cx in range(64):
                        v = grid_2m[row + base_gx + cx]
                        if v:
                            all_zero = False
                            bi = cy * 64 + cx
                            words[bi >> 5] |= 1 << (bi & 31)
                        else:
                            all_one = False
            else:
                stride = step // 2  # 2 for level 2 (4m cell = 2x2 of 2m cells)
                base_gx = tx * 64 * stride
                base_gz = ty * 64 * stride
                if stride == 2:
                    first_row = grid_2m[base_gz * M + base_gx : base_gz * M + base_gx + 128]
                    if (first_row == _Z128 or first_row == _O128) and all(
                        grid_2m[(base_gz + r) * M + base_gx : (base_gz + r) * M + base_gx + 128] == first_row
                        for r in range(1, 128)
                    ):
                        out.extend(b"\x00\x00\x00\x00" if first_row[0] == 0 else b"\x01\x00\x00\x00")
                        continue
                words = [0] * 128
                all_zero = True
                all_one = True
                for cy in range(64):
                    row = (base_gz + cy * stride) * M
                    for cx in range(64):
                        v = grid_2m[row + base_gx + cx * stride]
                        if v:
                            all_zero = False
                            bi = cy * 64 + cx
                            words[bi >> 5] |= 1 << (bi & 31)
                        else:
                            all_one = False

            if all_zero:
                out.extend(b"\x00\x00\x00\x00")
            elif all_one:
                out.extend(b"\x01\x00\x00\x00")
            else:
                out.extend(b"\xff\xff\xff\xff")
                out.extend(struct.pack("<128I", *words))

    return bytes(out)


def _build_strategic_search_map(grid_2m: bytearray, world_size: int) -> tuple[bytes, bytes]:
    """Build (<Type>.raw, <Type>Info.raw) from a 2m passability grid (0=passable, 1=blocked)."""
    M = world_size // 2
    st = world_size >> 6  # 16 (1024), 32 (2048), 64 (4096)
    l0_log2 = int(round(math.log2(st)))

    # Per-tile 32x32 component label map (-1 = blocked, 0..3 = component)
    tile_labels = []
    tile_coords = []
    tile_masks = []

    for ty in range(st):
        gz0 = ty * 32
        for tx in range(st):
            gx0 = tx * 32
            first_row = grid_2m[gz0 * M + gx0 : gz0 * M + gx0 + 32]
            if first_row == _O32 and all(
                grid_2m[(gz0 + sy) * M + gx0 : (gz0 + sy) * M + gx0 + 32] == _O32 for sy in range(1, 32)
            ):
                tile_labels.append(None)
                tile_coords.append([(0, 0)] * 4)
                tile_masks.append(0)
                continue
            if first_row == _Z32 and all(
                grid_2m[(gz0 + sy) * M + gx0 : (gz0 + sy) * M + gx0 + 32] == _Z32 for sy in range(1, 32)
            ):
                tile_labels.append(_ALL_ZERO_LBL)
                tile_coords.append([(31, 31), (0, 0), (0, 0), (0, 0)])
                tile_masks.append(0x10)
                continue
            labels = [-1] * 1024
            comps = []
            for sy in range(32):
                row = (gz0 + sy) * M
                for sx in range(32):
                    idx = sy * 32 + sx
                    if grid_2m[row + gx0 + sx] == 0 and labels[idx] == -1:
                        cid = len(comps)
                        q = deque([idx])
                        labels[idx] = cid
                        pts = [(sx, sy)]
                        while q:
                            cur = q.popleft()
                            cx, cy = cur & 31, cur >> 5
                            if cx > 0 and labels[cur - 1] == -1 and grid_2m[(gz0 + cy) * M + gx0 + cx - 1] == 0:
                                labels[cur - 1] = cid; q.append(cur - 1); pts.append((cx - 1, cy))
                            if cx < 31 and labels[cur + 1] == -1 and grid_2m[(gz0 + cy) * M + gx0 + cx + 1] == 0:
                                labels[cur + 1] = cid; q.append(cur + 1); pts.append((cx + 1, cy))
                            if cy > 0 and labels[cur - 32] == -1 and grid_2m[(gz0 + cy - 1) * M + gx0 + cx] == 0:
                                labels[cur - 32] = cid; q.append(cur - 32); pts.append((cx, cy - 1))
                            if cy < 31 and labels[cur + 32] == -1 and grid_2m[(gz0 + cy + 1) * M + gx0 + cx] == 0:
                                labels[cur + 32] = cid; q.append(cur + 32); pts.append((cx, cy + 1))
                        comps.append(pts)

            if not comps:
                tile_labels.append(None)
                tile_coords.append([(0, 0)] * 4)
                tile_masks.append(0)
                continue

            # Keep up to 3 largest components remapped 0..2 (3 is reserved for blocked cells)
            comps.sort(key=len, reverse=True)
            kept = comps[:3]
            remapped = [3] * 1024
            coords = [(0, 0)] * 4
            mask = 0
            for k_idx, pts in enumerate(kept):
                mask |= 0x10 << k_idx
                ax = sum(p[0] for p in pts) / len(pts)
                ay = sum(p[1] for p in pts) / len(pts)
                best_x, best_y = min(pts, key=lambda p: (p[0] - ax) ** 2 + (p[1] - ay) ** 2)
                coords[k_idx] = (best_x * 2 + 1, best_y * 2 + 1)
                for px, py in pts:
                    remapped[py * 32 + px] = k_idx

            tile_labels.append(remapped)
            tile_coords.append(coords)
            tile_masks.append(mask)

    # Serialize <Type>.raw (16 bytes per tile)
    strat_out = bytearray(struct.pack("<2I", st, st))
    for ty in range(st):
        for tx in range(st):
            i = ty * st + tx
            lbl = tile_labels[i]
            u0 = 0
            if lbl is not None:
                if ty + 1 < st and tile_labels[i + st] is not None:
                    nlbl = tile_labels[i + st]
                    for sx in range(32):
                        ks = lbl[31 * 32 + sx]
                        kn = nlbl[sx]
                        if ks < 3 and kn < 3:
                            u0 |= 1 << (ks * 4 + kn)
                if tx + 1 < st and tile_labels[i + 1] is not None:
                    nlbl = tile_labels[i + 1]
                    for sy in range(32):
                        ks = lbl[sy * 32 + 31]
                        kn = nlbl[sy * 32]
                        if ks < 3 and kn < 3:
                            u0 |= 1 << (16 + ks * 4 + kn)
            coords = tile_coords[i]
            rec = struct.pack(
                "<I8B4B",
                u0,
                coords[0][0], coords[0][1],
                coords[1][0], coords[1][1],
                coords[2][0], coords[2][1],
                coords[3][0], coords[3][1],
                tile_masks[i], 0, 0, 0,
            )
            strat_out.extend(rec)

    # Serialize <Type>Info.raw (QuadTree 2-bit cells, d3=1 -> 32x32 cells/tile = 256 bytes/tile)
    info_out = bytearray(struct.pack("<8I", l0_log2, l0_log2, 6, 1, 1, 2, 0, 0xFFFFFFFF))
    for i in range(st * st):
        lbl = tile_labels[i]
        if lbl is None:
            info_out.extend(b"\x01\x00\x00\x00")
            continue
        if lbl is _ALL_ZERO_LBL or (
            len(tile_coords[i]) > 0 and tile_masks[i] == 0x10 and all(v == 0 for v in lbl)
        ):
            info_out.extend(b"\x00\x00\x00\x00")
            continue
        buf = bytearray(256)
        for ci, val in enumerate(lbl):
            bi = ci * 2
            buf[bi >> 3] |= (val & 3) << (bi & 7)
        info_out.extend(b"\xff\xff\xff\xff")
        info_out.extend(buf)

    return bytes(strat_out), bytes(info_out)


def _snap_passable(grid_2m: bytearray, world_size: int, wx: float, wz: float, max_r_m: float = 120.0) -> tuple[int, int]:
    M = world_size // 2
    gx0 = min(M - 1, max(0, int(wx * 0.5)))
    gz0 = min(M - 1, max(0, int(wz * 0.5)))
    if grid_2m[gz0 * M + gx0] == 0:
        return int(round(wx)), int(round(wz))
    max_step = int(max_r_m * 0.5)
    for r in range(1, max_step + 1, 2):
        for dz in range(-r, r + 1, 2):
            for dx in (-r, r) if abs(dz) < r else range(-r, r + 1, 2):
                gx, gz = gx0 + dx, gz0 + dz
                if 0 <= gx < M and 0 <= gz < M and grid_2m[gz * M + gx] == 0:
                    return int(gx * 2 + 1), int(gz * 2 + 1)
    return int(round(max(8.0, min(world_size - 8.0, wx)))), int(round(max(8.0, min(world_size - 8.0, wz))))


# ==============================================================================
# SP / Co-op / StrategicAreas Script Generators
# ==============================================================================

def _parse_control_points(
    cpt_txt: str, cp_txt: str
) -> list[dict]:
    """Return list of {name, x, y, z, team, unable, spawn_group}."""
    tpls = {}
    cur = None
    for raw in cpt_txt.splitlines():
        s = raw.strip()
        if not s or s.lower().startswith("rem "):
            continue
        m = re.match(r"^ObjectTemplate\.create\s+ControlPoint\s+(\S+)", s, re.I)
        if m:
            cur = m.group(1)
            tpls[cur.lower()] = {"name": cur, "team": 0, "unable": 0, "group": 0}
        elif cur:
            d = tpls[cur.lower()]
            mt = re.match(r"^ObjectTemplate\.team\s+(\d+)", s, re.I)
            mu = re.match(r"^ObjectTemplate\.unableToChangeTeam\s+(\d+)", s, re.I)
            mg = re.match(r"^ObjectTemplate\.spawnGroupId\s+(\d+)", s, re.I)
            if mt:
                d["team"] = int(mt.group(1))
            elif mu:
                d["unable"] = int(mu.group(1))
            elif mg:
                d["group"] = int(mg.group(1))

    cps = []
    for name, x, y, z, _ in _parse_object_placements(cp_txt):
        info = tpls.get(name.lower(), {"name": name, "team": 0, "unable": 0, "group": 0})
        cps.append({
            "name": info["name"],
            "x": x,
            "y": y,
            "z": z,
            "team": info["team"],
            "unable": info["unable"],
            "group": info["group"],
        })
    return cps


def _ensure_spawn_groups(spm_txt: str, cps: list[dict], sst_txt: str) -> str:
    """Ensure every spawnGroupId used in ControlPointTemplates / SoldierSpawnTemplates is defined."""
    defined = {
        int(m.group(1))
        for m in re.finditer(r"(?im)^\s*spawnPointManager\.group\s+(\d+)", spm_txt)
    }
    needed = {}
    for cp in cps:
        if cp["group"] > 0:
            needed.setdefault(cp["group"], cp["team"])
    for m in re.finditer(r"(?im)^\s*ObjectTemplate\.setGroup\s+(\d+)", sst_txt):
        needed.setdefault(int(m.group(1)), 0)

    missing = sorted(g for g in needed if g not in defined)
    if not missing and spm_txt.strip():
        return spm_txt
    out = spm_txt.rstrip()
    for g in missing:
        team = needed[g]
        icon = "test2.tga" if team == 2 else "test1.tga"
        out += f"\r\n\r\nspawnPointManager.group {g}\r\nspawnPointManager.groupTeam {team}\r\nspawnPointManager.groupIcon {icon}"
    return out + "\r\n"


def _build_strategic_areas_con(
    cps: list[dict],
    air_spawns: list[tuple[float, float]],
    bridge_objs: list[tuple[str, float, float, float, float]],
    soldier_spawns: list[tuple[float, float, float]],
    obj_spawns: list[tuple[str, float, float, float]],
    inf_grid: bytearray,
    tank_grid: bytearray,
    car_grid: bytearray,
    world_size: int,
) -> bytes:
    nodes = []
    used_names = set()

    def unique_sa_name(raw: str) -> str:
        clean = re.sub(r"[^A-Za-z0-9_]", "_", raw) or "Area"
        if clean[0].isdigit():
            clean = "SA_" + clean
        cand = clean
        n = 2
        while cand.lower() in used_names:
            cand = f"{clean}_{n}"
            n += 1
        used_names.add(cand.lower())
        return cand

    if cps:
        neutral_or_front = [cp for cp in cps if not (cp["unable"] == 1 and cp["team"] in (1, 2))]
        for idx, cp in enumerate(cps):
            is_home = cp["unable"] == 1 and cp["team"] in (1, 2)
            sa_name = unique_sa_name(cp["name"])
            px, pz = _snap_passable(inf_grid, world_size, cp["x"], cp["z"])
            tx, tz = _snap_passable(tank_grid, world_size, cp["x"], cp["z"])
            cx, cz = _snap_passable(car_grid, world_size, cp["x"], cp["z"])
            flags = []
            if is_home:
                flags = ["Base", "Safe"]
            else:
                flags.append("ControlPoint")
                if idx % 2 == 0 or len(neutral_or_front) <= 2:
                    flags.append("Front")
                    flags.append("Centre")
                else:
                    flags.append("Flank")
                    flags.append("Front")
            if any(math.hypot(ax - cp["x"], az - cp["z"]) <= 240.0 for ax, az in air_spawns):
                flags.append("AirField")
            nodes.append({
                "name": sa_name,
                "x": px, "z": pz,
                "tx": tx, "tz": tz,
                "cx": cx, "cz": cz,
                "temp": 50 if is_home else 175,
                "team": cp["team"],
                "home": is_home,
                "flags": flags,
                "air": "AirField" in flags,
                "nbrs": set(),
            })
    else:
        # Naval / carrier-only map (e.g. Coral_sea): place Team 1 & Team 2 strategic areas at carrier/team spawns
        for team in (1, 2):
            pts = [(ox, oz) for _, ox, _, oz in obj_spawns] or [(sx, sz) for sx, _, sz in soldier_spawns]
            if not pts:
                pts = [(world_size * 0.25, world_size * 0.25), (world_size * 0.75, world_size * 0.75)]
            ax, az = pts[0] if team == 1 else pts[-1]
            nodes.append({
                "name": f"Team{team}Base",
                "x": int(ax), "z": int(az),
                "tx": int(ax), "tz": int(az),
                "cx": int(ax), "cz": int(az),
                "temp": 150,
                "team": team,
                "home": False,
                "flags": ["Base", "Front", "AirField"],
                "air": True,
                "nbrs": set(),
            })

    # Add up to 6 distinct bridge ChokePoint strategic areas >= 90m from existing nodes
    for _, bx, _, bz, _ in bridge_objs:
        if sum(1 for n in nodes if "ChokePoint" in n["flags"]) >= 6:
            break
        if all(math.hypot(bx - n["x"], bz - n["z"]) >= 90.0 for n in nodes):
            px, pz = _snap_passable(inf_grid, world_size, bx, bz, max_r_m=40.0)
            nodes.append({
                "name": unique_sa_name("BridgeChoke"),
                "x": px, "z": pz,
                "tx": px, "tz": pz,
                "cx": px, "cz": pz,
                "temp": 45,
                "team": 0,
                "home": False,
                "flags": ["ChokePoint", "Centre"],
                "air": False,
                "nbrs": set(),
            })

    # Connect all nodes symmetrically using Minimum Spanning Tree + 2 nearest neighbors
    k = len(nodes)
    if k >= 2:
        in_tree = {0}
        pq = []
        for j in range(1, k):
            d = math.hypot(nodes[j]["x"] - nodes[0]["x"], nodes[j]["z"] - nodes[0]["z"])
            heapq.heappush(pq, (d, 0, j))
        while pq and len(in_tree) < k:
            _, u, v = heapq.heappop(pq)
            if v in in_tree:
                continue
            in_tree.add(v)
            nodes[u]["nbrs"].add(v)
            nodes[v]["nbrs"].add(u)
            for w in range(k):
                if w not in in_tree:
                    d = math.hypot(nodes[w]["x"] - nodes[v]["x"], nodes[w]["z"] - nodes[v]["z"])
                    heapq.heappush(pq, (d, v, w))

        for i in range(k):
            dists = sorted(
                ((math.hypot(nodes[j]["x"] - nodes[i]["x"], nodes[j]["z"] - nodes[i]["z"]), j) for j in range(k) if j != i)
            )
            for _, j in dists[:2]:
                nodes[i]["nbrs"].add(j)
                nodes[j]["nbrs"].add(i)

    lines = ["if v_arg1 == host"]
    for n in nodes:
        x0, z0 = max(4, n["x"] - 10), max(4, n["z"] - 10)
        x1, z1 = min(world_size - 4, n["x"] + 10), min(world_size - 4, n["z"] + 10)
        lines.append(f"aiStrategicArea.create {n['name']} {x0}/{z0} {x1}/{z1} {n['temp']}")

    for n in nodes:
        lines.append("")
        lines.append(f"aiStrategicArea.setActive {n['name']}")
        for nb_i in sorted(n["nbrs"]):
            lines.append(f"AIStrategicArea.addNeighbour {nodes[nb_i]['name']}")
        for fl in n["flags"]:
            lines.append(f"aiStrategicArea.addObjectTypeFlag {fl}")
        lines.append(f"AIStrategicArea.setOrderPosition Infantery {n['x']}/{n['z']}")
        lines.append(f"AIStrategicArea.setOrderPosition Tank {n['tx']}/{n['tz']}")
        lines.append(f"AIStrategicArea.setOrderPosition Car {n['cx']}/{n['cz']}")
        lines.append(f"aiStrategicArea.setSide {n['team']}")
        if n["air"]:
            lines.append("aiStrategicArea.vehicleSearchRadius 220.0")
        elif n["home"]:
            lines.append("aiStrategicArea.vehicleSearchRadius 180.0")
            other = 2 if n["team"] == 1 else 1
            lines.append(f"aiStrategicArea.setTakeable {other} 0")

    lines.append("endIf")
    return rfa_tool.crlf("\r\n".join(lines) + "\r\n")


def _build_ai_con(world_size: int) -> bytes:
    return rfa_tool.crlf(f"""\
if v_arg1 == host
aiSettings.setWorldMapSize {world_size} {world_size}
aiSettings.setViewDistance 350
aiSettings.setInformationGridDimension 32
ai.init 2

AIBotManager.setLodLevelTicks 2 4 6
AIBotManager.setLodLevelPriority 3 3 3
AIBotManager.setPlannedDecisionMakingThreshold 0.5 0.5 0.5
AIBotManager.setUnplannedDecisionMakingThreshold 0.3 0.4 0.4
AIBotManager.setDecisionMakingInterleave 2 2
AIBotManager.setSensingQuotient 2 1
AIBotManager.setSystemQuotient 40 40 20

ai.saiMapXDimension 64
ai.saiMapYDimension 64
ai.createSAI
ai.saiEnable 1
game.showAIstats 0
ai.showBotStats 0
ai.botStatisticUpdateSpeed 3
endIf

run AIPathFinding.con v_arg1
run ai/StrategicAreas v_arg1
run ai/conditions.con v_arg1
run ai/prerequisites.con v_arg1
run ai/Strategies.con v_arg1

if v_arg1 == host
ai.addSAIStrategy 1 broad
ai.addSAIStrategy 1 flank
ai.addSAIStrategy 1 breakOut
ai.addSAIStrategy 1 cleanUp

ai.addSAIStrategy 2 broad
ai.addSAIStrategy 2 flank
ai.addSAIStrategy 2 breakOut
ai.addSAIStrategy 2 cleanUp
endIf
""")


def _build_aipathfinding_con(
    inf_pt: tuple[int, int],
    tank_pt: tuple[int, int],
    car_pt: tuple[int, int],
    boat_pt: tuple[int, int] | None,
) -> bytes:
    lines = [
        "if v_arg1 == host",
        "ai.setNSearchTypes 2",
        "ai.numAStarResources 12",
        "",
        "ai.addSearchMap Tank0 0 0 30 3.0 0.3 2.5 0",
        "ai.addSearchType Tank 0 0",
        f"ai.setMapSpawnPoints 0 {tank_pt[0]}/{tank_pt[1]}",
        "ai.setSmoothing 0 20",
        "",
        "ai.addSearchMap Infantry1 0 1.5 30 1.0 0.4 2.0 1",
        "ai.addSearchType Infantery 1 0",
        f"ai.setMapSpawnPoints 1 {inf_pt[0]}/{inf_pt[1]}",
        "ai.setSmoothing 1 10",
        "",
    ]
    if boat_pt is not None:
        lines.extend([
            "ai.addSearchMap Boat2 1 5 0 125.0 0.3 2.5 0 0 2",
            "ai.addSearchType Boat 2 0",
            f"ai.setMapSpawnPoints 2 {boat_pt[0]}/{boat_pt[1]}",
            "ai.setSmoothing 2 20",
            "",
            "ai.addSearchMap LandingCraft3 1 1.4 0 4.0 0.3 2.5 0 0 2",
            "ai.addSearchType LandingCraft 3 0",
            f"ai.setMapSpawnPoints 3 {boat_pt[0]}/{boat_pt[1]}",
            "ai.setSmoothing 3 20",
            "",
            "ai.addSearchMap Car4 0 0 20 4.0 0.3 2.5 0",
            "ai.addSearchType Car 4 0",
            f"ai.setMapSpawnPoints 4 {car_pt[0]}/{car_pt[1]}",
            "ai.setSmoothing 4 6",
        ])
    else:
        lines.extend([
            "ai.addSearchType Boat",
            "ai.addSearchType LandingCraft",
            "",
            "ai.addSearchMap Car4 0 0 20 4.0 0.3 2.5 0",
            "ai.addSearchType Car 2 0",
            f"ai.setMapSpawnPoints 2 {car_pt[0]}/{car_pt[1]}",
            "ai.setSmoothing 2 6",
        ])
    lines.extend(["", "ai.loadMaps", "endIf"])
    return rfa_tool.crlf("\r\n".join(lines) + "\r\n")


def _extract_tickets(cq_con_txt: str) -> tuple[int, int, int, int]:
    t1 = re.search(r"(?i)Game\.setNumberOfTickets\s+1\s+(\d+)", cq_con_txt)
    t2 = re.search(r"(?i)Game\.setNumberOfTickets\s+2\s+(\d+)", cq_con_txt)
    r1 = re.search(r"(?i)Game\.setTicketLostPerMin\s+1\s+(\d+)", cq_con_txt)
    r2 = re.search(r"(?i)Game\.setTicketLostPerMin\s+2\s+(\d+)", cq_con_txt)
    n1 = max(150, int(t1.group(1))) if t1 else 150
    n2 = max(150, int(t2.group(1))) if t2 else 150
    l1 = min(20, int(r1.group(1))) if r1 else 10
    l2 = min(20, int(r2.group(1))) if r2 else 10
    return n1, n2, l1, l2


def _build_mode_scripts(n1: int, n2: int, l1: int, l2: int) -> tuple[bytes, bytes]:
    sp_script = rfa_tool.crlf(f"""\
run SinglePlayer/ControlPointTemplates
run SinglePlayer/SpawnpointManagerSettings
run SinglePlayer/SoldierSpawnTemplates
run SinglePlayer/SoldierSpawns
run SinglePlayer/ObjectSpawnTemplates

Game.setNumberOfTickets 1 {n1}
Game.setNumberOfTickets 2 {n2}
Game.setTicketLostPerMin 1 {l1}
Game.setTicketLostPerMin 2 {l2}
game.maxNrofPlayers 32

if v_arg1 == host
run ai v_arg1
run SinglePlayer/ObjectSpawns
run SinglePlayer/ControlPoints
game.timeToNextWave 12
endIf
""")
    coop_script = rfa_tool.crlf(f"""\
Game.setNumberOfTickets 1 {n1}
Game.setNumberOfTickets 2 {n2}
Game.setTicketLostPerMin 1 {l1}
Game.setTicketLostPerMin 2 {l2}

run SinglePlayer/SoldierSpawnTemplates
run SinglePlayer/SoldierSpawns
run SinglePlayer/SpawnpointManagerSettings
run SinglePlayer/ObjectSpawnTemplates
run SinglePlayer/ControlPointTemplates

if v_arg1 == host
run ai v_arg1
run SinglePlayer/ObjectSpawns v_arg1
run SinglePlayer/ControlPoints v_arg1
endIf
""")
    return sp_script, coop_script


def _ensure_menu_briefings(menu_txt: str, map_name: str) -> str:
    low = menu_txt.lower()
    m_obj = re.search(r"(?im)^\s*game\.setMultiplayerBriefingObjectives\s+(.+)$", menu_txt)
    obj_val = m_obj.group(1).strip() if m_obj else f'"{map_name}"'
    additions = []
    for key in (
        "game.setAlliedSkirmish",
        "game.setAxisSkirmish",
        "game.setAlliedObjectives",
        "game.setAxisObjectives",
    ):
        if key.lower() not in low:
            additions.append(f"{key} {obj_val}")
    if not additions:
        return menu_txt
    return menu_txt.rstrip() + "\r\n" + "\r\n".join(additions) + "\r\n"


# ==============================================================================
# Main Entry Point
# ==============================================================================

def apply_sp_coop_maps(game_dir: str, backup_dir: str, dry_run: bool = False) -> None:
    tag = "[DRY-RUN]" if dry_run else "[OK]"

    # Pass 1: fix map-local AI templates and sync Conquest vehicles on existing SP maps
    synced_sp = 0
    local_fixed = 0
    for mod in ("bf1942", "DesertCombat", "DC_Final"):
        ldir = rfa_tool.find_ci(game_dir, "Mods", mod, "Archives", "bf1942", "levels")
        if not ldir:
            continue
        mod_targets = {m.lower() for m in TARGET_MAPS[mod]}
        for fn in sorted(os.listdir(ldir)):
            if not fn.lower().endswith(".rfa"):
                continue
            p = os.path.join(ldir, fn)
            map_key = re.sub(r"_00[0-3]$", "", fn[:-4], flags=re.I).lower()
            bk = rfa_tool.backup_path_for(game_dir, backup_dir, p)
            local_fixed += _fix_map_local_objects(p, map_key, bk, dry_run)

            # Sync Conquest vehicles into existing SinglePlayer/ maps in DC & DCF (non-TARGET_MAPS)
            if mod in ("DesertCombat", "DC_Final") and map_key not in mod_targets:
                data, entries = rfa_tool.read_rfa(p)
                files_by_rel = {}
                sync_keys = {
                    "conquest/objectspawntemplates.con",
                    "singleplayer/objectspawntemplates.con",
                    "conquest/objectspawns.con",
                    "singleplayer/objectspawns.con",
                }
                for e in entries:
                    if e[1] > 0:
                        parts = e[0].replace("\\", "/").split("/")
                        if len(parts) >= 4:
                            rel = "/".join(parts[3:]).lower()
                            if rel in sync_keys:
                                files_by_rel[rel] = (e[0], rfa_tool.extract_entry(data, e))
                sp_repls = _sync_conquest_vehicles_to_sp(files_by_rel)
                if _patch_if_changed(p, sp_repls, bk, dry_run):
                    synced_sp += 1

    print(f"  {tag} Map-local AI fixes={local_fixed}, existing SP maps synced with Conquest vehicles={synced_sp}")

    # Pass 2: convert every MP-only map per mod into full SP + Co-op + AI + Pathfinding
    converted_total = 0
    pf_generated = 0
    pf_done_rels: dict[str, set[str]] = {}
    bk_pf_cache: dict[str, set[str]] = {}
    grid_cache: dict[tuple, dict[str, bytearray]] = {}

    for mod in ("bf1942", "DesertCombat", "DC_Final"):
        chain = MOD_CHAINS[mod]
        target_set = {m.lower(): m for m in TARGET_MAPS[mod]}
        mod_ldir = rfa_tool.find_ci(game_dir, "Mods", mod, "Archives", "bf1942", "levels")
        if not mod_ldir:
            continue

        for mkey, canon_name in sorted(target_set.items()):
            # Gather merged VFS entries from inheritance chain up to `mod`
            merged = {}  # rel -> (owner_mod, rfa_path, full_name, bytes)
            vfs_pf: set[str] = set()
            owner_rfa = None
            owner_pfx = None
            hm_owner_rfa = None
            hm_owner_pfx = None
            hm_owner_has_pf = False

            for cm in chain:
                cldir = rfa_tool.find_ci(game_dir, "Mods", cm, "Archives", "bf1942", "levels")
                if not cldir:
                    continue
                for fn in sorted(os.listdir(cldir)):
                    if not fn.lower().endswith(".rfa"):
                        continue
                    base = re.sub(r"_00[0-3]$", "", fn[:-4], flags=re.I).lower()
                    if base != mkey:
                        continue
                    rp = os.path.join(cldir, fn)
                    vfs_pf |= pf_done_rels.get(os.path.normcase(rp), set())
                    d, ents = rfa_tool.read_rfa(rp)
                    this_pfx = None
                    this_has_hm = False
                    this_has_pf = False
                    for e in ents:
                        if e[1] == 0:
                            continue
                        parts = e[0].replace("\\", "/").split("/")
                        if len(parts) < 4:
                            continue
                        if this_pfx is None:
                            this_pfx = "/".join(parts[:3])
                        rel = "/".join(parts[3:]).lower()
                        if rel.startswith("pathfinding/"):
                            vfs_pf.add(rel)
                        if rel == "heightmap.raw":
                            this_has_hm = True
                        if rel == "pathfinding/tank0level0map.raw":
                            this_has_pf = True
                        # Only extract lightweight text + Heightmap.raw
                        if rel.endswith((".con", ".inc", "heightmap.raw")):
                            merged[rel] = (cm, rp, e[0], rfa_tool.extract_entry(d, e))
                    if cm == mod and not re.search(r"_00[0-3]\.rfa$", fn, re.I):
                        owner_rfa = rp
                        owner_pfx = this_pfx
                    if this_has_hm and not re.search(r"_00[0-3]\.rfa$", fn, re.I):
                        hm_owner_rfa = rp
                        hm_owner_pfx = this_pfx
                        hm_owner_has_pf = this_has_pf

            if not owner_rfa or not owner_pfx or "heightmap.raw" not in merged or "init/terrain.con" not in merged:
                continue

            world_size, y_scale, water_level = _parse_terrain_params(
                merged["init/terrain.con"][3].decode("latin1", "replace")
            )
            hm_raw = merged["heightmap.raw"][3]

            cq_cpt = merged.get("conquest/controlpointtemplates.con", (None, None, None, b""))[3].decode("latin1", "replace")
            cq_cp = merged.get("conquest/controlpoints.con", (None, None, None, b""))[3].decode("latin1", "replace")
            cq_ost = _clean_object_spawn_templates(
                merged.get("conquest/objectspawntemplates.con", (None, None, None, b""))[3].decode("latin1", "replace")
            )
            cq_os = merged.get("conquest/objectspawns.con", (None, None, None, b""))[3].decode("latin1", "replace")
            cq_sst = merged.get("conquest/soldierspawntemplates.con", (None, None, None, b""))[3].decode("latin1", "replace")
            cq_ss = merged.get("conquest/soldierspawns.con", (None, None, None, b""))[3].decode("latin1", "replace")
            cq_spm = merged.get("conquest/spawnpointmanagersettings.con", (None, None, None, b""))[3].decode("latin1", "replace")
            cq_con = merged.get("gametypes/conquest.con", merged.get("conquest.con", (None, None, None, b"")))[3].decode(
                "latin1", "replace"
            )
            static_txt = merged.get("staticobjects.con", (None, None, None, b""))[3].decode("latin1", "replace")

            cps = _parse_control_points(cq_cpt, cq_cp)
            soldier_spawns = [(x, y, z) for _, x, y, z, _ in _parse_object_placements(cq_ss)]
            obj_spawns = [(n, x, y, z) for n, x, y, z, _ in _parse_object_placements(cq_os)]
            static_objs = _parse_static_objects(static_txt)

            # Classify spawned templates (air vs naval)
            spawner_vehs = {}
            for sname, slines in _parse_spawner_blocks(cq_ost):
                vehs = [
                    m.group(1).lower()
                    for m in re.finditer(r"(?im)^\s*ObjectTemplate\.setObjectTemplate\s+\d+\s+(\S+)", "\n".join(slines))
                ]
                spawner_vehs[sname.lower()] = vehs

            air_spawns = []
            need_naval = False
            for oname, ox, _, oz in obj_spawns:
                vehs = spawner_vehs.get(oname.lower(), [])
                if any(any(tok in v for tok in AIR_TOKENS) for v in vehs):
                    air_spawns.append((ox, oz))
                if any(any(tok in v for tok in NAVAL_TOKENS) for v in vehs):
                    need_naval = True
            need_naval = need_naval and (water_level > 0.0)

            safe_pts = [(c["x"], c["y"], c["z"]) for c in cps] + soldier_spawns + [(x, y, z) for _, x, y, z in obj_spawns]
            cache_key = (os.path.normcase(hm_owner_rfa), need_naval, len(cps), len(static_objs)) if hm_owner_rfa else None
            if cache_key and cache_key in grid_cache:
                grids = grid_cache[cache_key]
            else:
                grids = _build_passability_grids(
                    world_size, y_scale, water_level, hm_raw, static_objs, safe_pts, need_naval
                )
                if cache_key:
                    grid_cache[cache_key] = grids

            # Pick verified passable spawn points for A* map spawn anchoring
            land_anchor = next(
                ((c["x"], c["z"]) for c in cps if c["y"] >= water_level - 0.5),
                next(((sx, sz) for sx, sy, sz in soldier_spawns if sy >= water_level - 0.5), (world_size * 0.5, world_size * 0.5)),
            )
            inf_pt = _snap_passable(grids["Infantry1"], world_size, land_anchor[0], land_anchor[1])
            tank_pt = _snap_passable(grids["Tank0"], world_size, land_anchor[0], land_anchor[1])
            car_pt = _snap_passable(grids["Car4"], world_size, land_anchor[0], land_anchor[1])
            boat_pt = None
            if need_naval:
                boat_anchor = next(
                    ((ox, oz) for _, ox, oy, oz in obj_spawns if oy <= water_level + 2.0),
                    (world_size * 0.1, world_size * 0.1),
                )
                boat_pt = _snap_passable(grids["Boat2"], world_size, boat_anchor[0], boat_anchor[1])

            # Build missing Pathfinding/*.raw (heightmap base if clean, else owner_rfa overlay)
            pf_rfa, pf_pfx = (hm_owner_rfa, hm_owner_pfx) if (hm_owner_rfa and hm_owner_pfx and not hm_owner_has_pf) else (owner_rfa, owner_pfx)
            pf_repls = {}
            pf_new_rels: set[str] = set()
            if pf_rfa and pf_pfx:
                bm_types = ["Tank0", "Infantry1", "Car4"] + (["Boat2", "LandingCraft3"] if need_naval else [])
                st_types = [("Tank", "Tank0"), ("Infantery", "Infantry1"), ("Car", "Car4")] + (
                    [("Boat", "Boat2"), ("LandingCraft", "LandingCraft3")] if need_naval else []
                )
                for gname in bm_types:
                    for lv in (0, 1, 2):
                        rel_p = f"pathfinding/{gname.lower()}level{lv}map.raw"
                        if rel_p not in vfs_pf:
                            pf_repls[f"{pf_pfx}/Pathfinding/{gname}Level{lv}Map.raw"] = _pack_tiled_bitmap(
                                grids[gname], world_size, lv
                            )
                            pf_new_rels.add(rel_p)
                bk_pf = rfa_tool.backup_path_for(game_dir, backup_dir, pf_rfa)
                bk_key = os.path.normcase(bk_pf)
                if bk_key not in bk_pf_cache:
                    if os.path.exists(bk_pf):
                        _, b_ents = rfa_tool.read_rfa(bk_pf)
                        bk_pf_cache[bk_key] = {
                            "/".join(e[0].replace("\\", "/").split("/")[3:]).lower()
                            for e in b_ents
                            if e[1] > 0 and len(e[0].replace("\\", "/").split("/")) >= 4 and "/pathfinding/" in e[0].lower().replace("\\", "/")
                        }
                    else:
                        bk_pf_cache[bk_key] = set()
                orig_pf_rels = bk_pf_cache[bk_key]
                done_pf_rels = pf_done_rels.get(os.path.normcase(pf_rfa), set())
                for tname, gname in st_types:
                    rel_s = f"pathfinding/{tname.lower()}.raw"
                    rel_i = f"pathfinding/{tname.lower()}info.raw"
                    need_s = (rel_s not in vfs_pf) or (rel_s not in orig_pf_rels and rel_s not in done_pf_rels)
                    need_i = (rel_i not in vfs_pf) or (rel_i not in orig_pf_rels and rel_i not in done_pf_rels)
                    if need_s or need_i:
                        s_raw, i_raw = _build_strategic_search_map(grids[gname], world_size)
                        if need_s:
                            pf_repls[f"{pf_pfx}/Pathfinding/{tname}.raw"] = s_raw
                            pf_new_rels.add(rel_s)
                        if need_i:
                            pf_repls[f"{pf_pfx}/Pathfinding/{tname}Info.raw"] = i_raw
                            pf_new_rels.add(rel_i)

                if pf_repls:
                    pf_done_rels.setdefault(os.path.normcase(pf_rfa), set()).update(pf_new_rels)
                    if pf_rfa != owner_rfa:
                        if _patch_if_changed(
                            pf_rfa,
                            pf_repls,
                            rfa_tool.backup_path_for(game_dir, backup_dir, pf_rfa),
                            dry_run,
                        ):
                            pf_generated += 1

            # Unconditionally build SP/Coop/AI files from Conquest so all vehicles are present & idempotent
            lvl_repls = {}
            if pf_rfa == owner_rfa and pf_repls:
                lvl_repls.update(pf_repls)
            spm_fixed = _ensure_spawn_groups(cq_spm, cps, cq_sst)
            lvl_repls[f"{owner_pfx}/SinglePlayer/ControlPointTemplates.con"] = rfa_tool.crlf(cq_cpt)
            lvl_repls[f"{owner_pfx}/SinglePlayer/ControlPoints.con"] = rfa_tool.crlf(cq_cp)
            lvl_repls[f"{owner_pfx}/SinglePlayer/ObjectSpawnTemplates.con"] = rfa_tool.crlf(cq_ost)
            lvl_repls[f"{owner_pfx}/SinglePlayer/ObjectSpawns.con"] = rfa_tool.crlf(cq_os)
            lvl_repls[f"{owner_pfx}/SinglePlayer/SoldierSpawnTemplates.con"] = rfa_tool.crlf(cq_sst)
            lvl_repls[f"{owner_pfx}/SinglePlayer/SoldierSpawns.con"] = rfa_tool.crlf(cq_ss)
            lvl_repls[f"{owner_pfx}/SinglePlayer/spawnPointManagerSettings.con"] = rfa_tool.crlf(spm_fixed)
            lvl_repls[f"{owner_pfx}/SinglePlayer/Bots.con"] = BOTS_CON
            lvl_repls[f"{owner_pfx}/SinglePlayer/Skirmish.con"] = BOTS_CON

            n1, n2, l1, l2 = _extract_tickets(cq_con)
            sp_script, coop_script = _build_mode_scripts(n1, n2, l1, l2)
            lvl_repls[f"{owner_pfx}/SinglePlayerAllied.con"] = sp_script
            lvl_repls[f"{owner_pfx}/SinglePlayerAxis.con"] = sp_script
            lvl_repls[f"{owner_pfx}/Coop.con"] = coop_script
            lvl_repls[f"{owner_pfx}/GameTypes/Coop.con"] = coop_script

            lvl_repls[f"{owner_pfx}/AI.con"] = _build_ai_con(world_size)
            lvl_repls[f"{owner_pfx}/AIpathFinding.con"] = _build_aipathfinding_con(
                inf_pt, tank_pt, car_pt, boat_pt
            )
            bridge_objs = [o for o in static_objs if "bridge" in o[0].lower() or "brdg" in o[0].lower()]
            lvl_repls[f"{owner_pfx}/AI/StrategicAreas.con"] = _build_strategic_areas_con(
                cps, air_spawns, bridge_objs, soldier_spawns, obj_spawns,
                grids["Infantry1"], grids["Tank0"], grids["Car4"], world_size,
            )
            lvl_repls[f"{owner_pfx}/AI/conditions.con"] = CONDITIONS_CON
            lvl_repls[f"{owner_pfx}/AI/prerequisites.con"] = PREREQUISITES_CON
            lvl_repls[f"{owner_pfx}/AI/Strategies.con"] = STRATEGIES_CON

            menu_e = merged.get("menu/init.con")
            if menu_e:
                menu_txt = menu_e[3].decode("latin1", "replace")
                new_menu = _ensure_menu_briefings(menu_txt, canon_name)
                if new_menu != menu_txt or menu_e[0] != mod:
                    lvl_repls[f"{owner_pfx}/Menu/Init.con"] = rfa_tool.crlf(new_menu)

            if _patch_if_changed(
                owner_rfa,
                lvl_repls,
                rfa_tool.backup_path_for(game_dir, backup_dir, owner_rfa),
                dry_run,
            ):
                if pf_rfa == owner_rfa and pf_repls:
                    pf_generated += 1
                converted_total += 1

    print(f"  {tag} Updated {converted_total} MP-only level entries for SP/Co-op (generated Pathfinding/*.raw on {pf_generated} base maps)")
