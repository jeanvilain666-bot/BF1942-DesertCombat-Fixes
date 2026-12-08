"""
Core AI, DesertCombat / DC_Final AI, and Vehicle Wreck Cover enhancements.

Applies:
  1. Core BF1942 AI (Game.rfa & bf1942/Objects.rfa):
     - Expanded radio message subscriptions & priorities (radio.con)
     - Tuned infantry/vehicle combat, medic assist, Avoid, and TakeCover weights (AIbehaviours.con)
     - Increased AI LOD range 200 -> 450 (AIdefault.con) and default aggression/attacks (Strategies.con)
     - Increased soldier cover search radius 20 -> 30 and hearing probability 0.01/0.1 -> 0.25/0.65
  2. DesertCombat & DC_Final AI:
     - Added missing AI weapon templates (SA-7ai, SkorpionAI, APLandmineAI, SmokeGrenadeAI, BinocularsAI)
     - Increased sidearm/shotgun AI effective ranges (M9, Browning Hi-Power, Remington, Saiga-12K)
     - Updated SpecOps & Support BaseKit battle strengths
     - Improved DC / DC_Final level AI.con view distance, LOD ticks, and sensing quotient
  3. Destroyed Vehicle Cover (ITCover):
     - Adds aiTemplate.addType ITCover and boosts coverValue (45.0 heavy/medium armor, 25.0 light)
       on all land vehicle AI/Objects.con files so bots use tank/APC wrecks as cover and path around them.
"""

import os
import re

from . import rfa_tool


def _crlf(s: str) -> bytes:
    return s.replace("\r\n", "\n").replace("\n", "\r\n").encode("latin1")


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


NEW_RADIO_CON = _crlf("""\
aiRadio.subscribeToMessage RMArmorSpotted\t20\t1.5
aiRadio.subscribeToMessage RMInfantrySpotted\t20\t1.5
aiRadio.subscribeToMessage RMUnitSpotted\t20\t1.5
aiRadio.subscribeToMessage RMShipSpotted\t20\t1.5
aiRadio.subscribeToMessage RMSubmarineSpotted\t20\t1.5
aiRadio.subscribeToMessage RMAirplaneSpotted\t20\t1.5
aiRadio.subscribeToMessage RMScoutSpotted\t20\t1.5

aiRadio.subscribeToMessage RMLocalWait\t\t20\t2.0
aiRadio.subscribeToMessage RMLocalGo\t\t25\t2.2
aiRadio.subscribeToMessage RMLocalFireInHole\t15\t1.5
aiRadio.subscribeToMessage RMLocalTakeCover\t20\t2.0
aiRadio.subscribeToMessage RMLocalBailOut\t15\t1.5

aiRadio.subscribeToMessage RMLocalGetIn\t\t25\t2.2
aiRadio.subscribeToMessage RMLocalCheckYourSix\t15\t1.5
aiRadio.subscribeToMessage RMLocalAbandonShip\t15\t1.5

aiRadio.subscribeToMessage RMLocalCoverMe\t25\t2.2
aiRadio.subscribeToMessage RMLocalHoldPosition\t25\t2.2
aiRadio.subscribeToMessage RMLocalHoldFire\t20\t1.8
aiRadio.subscribeToMessage RMLocalFire\t\t20\t2.0
aiRadio.subscribeToMessage RMLocalMedic\t\t25\t2.5
aiRadio.subscribeToMessage RMLocalNeedRepairs\t25\t2.5

aiRadio.subscribeToMessage RMLocalFollowMe\t30\t2.5
aiRadio.subscribeToMessage RMLocalStickTogether\t30\t2.2
aiRadio.subscribeToMessage RMLocalYouTakePoint\t25\t1.8
aiRadio.subscribeToMessage RMLocalFallBack\t25\t1.8
aiRadio.subscribeToMessage RMLocalAttacking\t20\t1.5
aiRadio.subscribeToMessage RMLocalDefending\t20\t1.5

aiRadio.subscribeToMessage RMReinforcement\t30\t2.5
aiRadio.subscribeToMessage RMPickup\t\t30\t2.5
aiRadio.subscribeToMessage RMAntitankSupport\t25\t2.0
aiRadio.subscribeToMessage RMAirSupport\t\t25\t2.0
aiRadio.subscribeToMessage RMArtillerySupport\t25\t2.0
aiRadio.subscribeToMessage RMNavalSupport\t25\t2.0

aiRadio.subscribeToMessage RMControlPoint1\t25\t1.5
aiRadio.subscribeToMessage RMControlPoint2\t25\t1.5
aiRadio.subscribeToMessage RMControlPoint3\t25\t1.5
aiRadio.subscribeToMessage RMControlPoint4\t25\t1.5
aiRadio.subscribeToMessage RMControlPoint5\t25\t1.5
aiRadio.subscribeToMessage RMControlPoint6\t25\t1.5
aiRadio.subscribeToMessage RMControlPoint7\t25\t1.5
aiRadio.subscribeToMessage RMControlPointAuto\t25\t1.5
""")

DC_SA7 = _crlf("""\
rem *** Add SA-7 ***
weaponTemplate.create SA-7ai
weaponTemplate.burst 0
weaponTemplate.indirect 0
weaponTemplate.minRange 0.0
weaponTemplate.maxRange 300.0
weaponTemplate.weaponActivate PIMenuSelect3
weaponTemplate.weaponFire PIFire
weaponTemplate.setStrength Infantry    0.0
weaponTemplate.setStrength LightArmour 0.0
weaponTemplate.setStrength HeavyArmour 0.0
weaponTemplate.setStrength NavalArmour 0.0
weaponTemplate.setStrength Submarine   0.0
weaponTemplate.setStrength Air         9.0
weaponTemplate.setSoundSphereRadius 180.0
""")

DC_SKORPION = _crlf("""\
rem *** Add Skorpion ***
weaponTemplate.create SkorpionAI
weaponTemplate.burst 1
weaponTemplate.indirect 0
weaponTemplate.minRange 0.0
weaponTemplate.maxRange 100.0
weaponTemplate.weaponActivate PIMenuSelect6
weaponTemplate.weaponFire PIFire
weaponTemplate.setStrength Infantry    4.0
weaponTemplate.setStrength LightArmour 0.0
weaponTemplate.setStrength HeavyArmour 0.0
weaponTemplate.setStrength NavalArmour 0.0
weaponTemplate.setStrength Submarine   0.0
weaponTemplate.setStrength Air         0.0
weaponTemplate.setSoundSphereRadius 100.0
""")

DC_APMINE = _crlf("""\
rem *** Add APLandmine ***
weaponTemplate.create APLandmineAI
weaponTemplate.burst 0
weaponTemplate.indirect 1
weaponTemplate.isThrown 1
weaponTemplate.minRange 5.0
weaponTemplate.maxRange 20.0
weaponTemplate.weaponActivate PIMenuSelect6
weaponTemplate.weaponFire PIFire
weaponTemplate.setStrength Infantry    2.0
weaponTemplate.setStrength LightArmour 2.0
weaponTemplate.setStrength HeavyArmour 1.0
weaponTemplate.setStrength NavalArmour 0.0
weaponTemplate.setStrength Submarine   0.0
weaponTemplate.setStrength Air         0.0
""")

DC_SMOKE = _crlf("""\
rem *** Add SmokeGrenade ***
weaponTemplate.create SmokeGrenadeAI
weaponTemplate.burst 0
weaponTemplate.indirect 1
weaponTemplate.isThrown 1
weaponTemplate.minRange 5.0
weaponTemplate.maxRange 20.0
weaponTemplate.weaponActivate PIMenuSelect6
weaponTemplate.weaponFire PIFire
weaponTemplate.setStrength Infantry    0.0
weaponTemplate.setStrength LightArmour 0.0
weaponTemplate.setStrength HeavyArmour 0.0
weaponTemplate.setStrength NavalArmour 0.0
weaponTemplate.setStrength Submarine   0.0
weaponTemplate.setStrength Air         0.0
""")

DCF_SA7 = _crlf("""\
rem *** Add SA-7 ***
weaponTemplate.create SA-7ai
weaponTemplate.burst 0
weaponTemplate.indirect 0
weaponTemplate.minRange 0.0
weaponTemplate.maxRange 300.0
weaponTemplate.weaponActivate PIMenuSelect4
weaponTemplate.weaponFire PIFire
weaponTemplate.setStrength Infantry    0.0
weaponTemplate.setStrength LightArmour 0.0
weaponTemplate.setStrength HeavyArmour 0.0
weaponTemplate.setStrength NavalArmour 0.0
weaponTemplate.setStrength Submarine   0.0
weaponTemplate.setStrength Air         9.0
weaponTemplate.setSoundSphereRadius 180.0
""")

DCF_SKORPION = _crlf("""\
rem *** Add Skorpion ***
weaponTemplate.create SkorpionAI
weaponTemplate.burst 1
weaponTemplate.indirect 0
weaponTemplate.minRange 0.0
weaponTemplate.maxRange 100.0
weaponTemplate.weaponActivate PIMenuSelect3
weaponTemplate.weaponFire PIFire
weaponTemplate.setStrength Infantry    4.0
weaponTemplate.setStrength LightArmour 0.0
weaponTemplate.setStrength HeavyArmour 0.0
weaponTemplate.setStrength NavalArmour 0.0
weaponTemplate.setStrength Submarine   0.0
weaponTemplate.setStrength Air         0.0
weaponTemplate.setSoundSphereRadius 100.0
""")

DCF_BINO = _crlf("""\
rem *** Binoculars ***
weaponTemplate.create BinocularsAI
weaponTemplate.burst 0
weaponTemplate.indirect 0
weaponTemplate.minRange 0.0
weaponTemplate.maxRange 15.0
weaponTemplate.weaponActivate PIMenuSelect5
weaponTemplate.weaponFire PIFire
weaponTemplate.setStrength Infantry    0.0
weaponTemplate.setStrength LightArmour 0.0
weaponTemplate.setStrength HeavyArmour 0.0
weaponTemplate.setStrength NavalArmour 0.0
weaponTemplate.setStrength Submarine   0.0
weaponTemplate.setStrength Air         0.0
""")


def _patch_vehicle_ai_cover(txt: str) -> tuple[str, bool]:
    tl = txt.lower()
    if "aitemplateplugin.create cover" not in tl:
        return txt, False

    target_cov = "45.0" if ("heavyarmour" in tl or "mediumarmour" in tl) else "25.0"
    lines = txt.splitlines(keepends=True)
    new_lines = []
    changed = False
    added_itcover = False
    in_main_tpl = False
    has_itcover = any(re.match(r"^\s*aitemplate\.addtype\s+itcover\b", l, re.I) for l in lines)

    for l in lines:
        m_cov = re.match(r"^(\s*aiTemplatePlugIn\.coverValue\s+)([0-9.]+)(.*)$", l, re.I)
        if m_cov:
            try:
                cur = float(m_cov.group(2))
            except ValueError:
                cur = 0.0
            if cur < float(target_cov):
                eol = "\r\n" if l.endswith("\r\n") else ("\n" if l.endswith("\n") else "")
                l = f"{m_cov.group(1)}{target_cov}{eol}"
                changed = True

        if re.match(r"^\s*aiTemplate\.create\s+", l, re.I):
            in_main_tpl = not added_itcover

        new_lines.append(l)

        if in_main_tpl and not has_itcover and not added_itcover:
            if re.match(r"^\s*aiTemplate\.addType\s+ITGround\b", l, re.I):
                eol = "\r\n" if l.endswith("\r\n") else "\n"
                new_lines.append(f"aiTemplate.addType ITCover{eol}")
                added_itcover = True
                changed = True

    return "".join(new_lines), changed


def apply_ai_and_cover(game_dir: str, backup_dir: str, dry_run: bool = False) -> None:
    tag = "[DRY-RUN]" if dry_run else "[OK]"

    # 1. Core bf1942 Game.rfa
    game_rfa = _find_ci(game_dir, "Mods", "bf1942", "Archives", "bf1942", "Game.rfa")
    if game_rfa:
        data, entries = rfa_tool.read_rfa(game_rfa)
        by_low = {e[0].lower(): e for e in entries}

        def get_txt(key):
            e = by_low.get(key.lower())
            return rfa_tool.extract_entry(data, e).decode("latin1", errors="replace") if e else None

        repls = {}
        if "bf1942/game/ai/radio.con" in by_low:
            if rfa_tool.extract_entry(data, by_low["bf1942/game/ai/radio.con"]) != NEW_RADIO_CON:
                repls[by_low["bf1942/game/ai/radio.con"][0]] = NEW_RADIO_CON

        behav = get_txt("Bf1942/Game/AIbehaviours.con")
        if behav is not None:
            orig_b = behav
            for old, new in [
                (
                    "aiSettings.createBehaviourModifiers StandardWeights\r\n"
                    "aiSettings.setBehaviourModifier Avoid       1.0\r\n",
                    "aiSettings.createBehaviourModifiers StandardWeights\r\n"
                    "aiSettings.setBehaviourModifier Avoid       1.6\r\n",
                ),
                (
                    "aiSettings.createBehaviourModifiers AvoidInhibit\r\n"
                    "aiSettings.setBehaviourModifier Avoid       1.0\r\n",
                    "aiSettings.createBehaviourModifiers AvoidInhibit\r\n"
                    "aiSettings.setBehaviourModifier Avoid       1.5\r\n",
                ),
                (
                    "aiSettings.setBehaviourModifier MoveTo      1.5\r\n"
                    "aiSettings.setBehaviourModifier Idle        0.1\r\n"
                    "aiSettings.setBehaviourModifier Fire        7.5\r\n"
                    "aiSettings.setBehaviourModifier Special     1.0\r\n"
                    "aiSettings.setBehaviourModifier Scout       1.0\r\n"
                    "aiSettings.setBehaviourModifier TakeCover   2.0\r\n"
                    "aiSettings.setBehaviourModifier Change      1.9",
                    "aiSettings.setBehaviourModifier MoveTo      1.8\r\n"
                    "aiSettings.setBehaviourModifier Idle        0.08\r\n"
                    "aiSettings.setBehaviourModifier Fire        8.5\r\n"
                    "aiSettings.setBehaviourModifier Special     2.5\r\n"
                    "aiSettings.setBehaviourModifier Scout       1.3\r\n"
                    "aiSettings.setBehaviourModifier TakeCover   2.8\r\n"
                    "aiSettings.setBehaviourModifier Change      2.2",
                ),
                (
                    "aiSettings.setBehaviourModifier TakeCover   2.2\r\n",
                    "aiSettings.setBehaviourModifier TakeCover   2.8\r\n",
                ),
                (
                    "aiSettings.setBehaviourModifier MoveTo      1.0\r\n"
                    "aiSettings.setBehaviourModifier Idle        0.1\r\n"
                    "aiSettings.setBehaviourModifier Fire        1.5\r\n"
                    "aiSettings.setBehaviourModifier Special     1.0\r\n"
                    "aiSettings.setBehaviourModifier Scout       1.0",
                    "aiSettings.setBehaviourModifier MoveTo      1.2\r\n"
                    "aiSettings.setBehaviourModifier Idle        0.08\r\n"
                    "aiSettings.setBehaviourModifier Fire        2.5\r\n"
                    "aiSettings.setBehaviourModifier Special     1.0\r\n"
                    "aiSettings.setBehaviourModifier Scout       1.3",
                ),
                (
                    "aiSettings.setVehicleBehaviour Infantery\tSpecial\t\tBBMedicAssist\t\tBBPMedicAssist\t\t       12  0 UCUnion UnitWeights",
                    "aiSettings.setVehicleBehaviour Infantery\tSpecial\t\tBBMedicAssist\t\tBBPMedicAssist\t\t        4  0 UCUnion UnitWeights",
                ),
            ]:
                if old in behav:
                    behav = behav.replace(old, new, 1)
            if behav != orig_b:
                repls[by_low["bf1942/game/aibehaviours.con"][0]] = behav.encode("latin1")

        aidef = get_txt("Bf1942/Game/AIdefault.con")
        if aidef and "aiSettings.createLODManager 200 2" in aidef:
            repls[by_low["bf1942/game/aidefault.con"][0]] = aidef.replace(
                "aiSettings.createLODManager 200 2", "aiSettings.createLODManager 450 2", 1
            ).encode("latin1")

        strats = get_txt("Bf1942/Game/AI/Strategies.con")
        old_def = (
            "aiStrategy.createStrategy default\r\n"
            "aiStrategy.Aggression 0.7\r\n"
            "aiStrategy.NumberOfAttacks 2\r\n"
            "aiStrategy.NumberOfDefences 2"
        )
        new_def = (
            "aiStrategy.createStrategy default\r\n"
            "aiStrategy.Aggression 0.8\r\n"
            "aiStrategy.NumberOfAttacks 3\r\n"
            "aiStrategy.NumberOfDefences 2"
        )
        if strats and old_def in strats:
            repls[by_low["bf1942/game/ai/strategies.con"][0]] = strats.replace(old_def, new_def, 1).encode("latin1")

        if repls and not dry_run:
            rfa_tool.patch_rfa(
                game_rfa,
                repls,
                backup_path=os.path.join(backup_dir, "Mods", "bf1942", "Archives", "bf1942", "Game.rfa"),
            )
        print(f"  {tag} bf1942/Game.rfa: {len(repls)} AI config files updated")

    # 2. Soldier AI + Land Vehicle ITCover in bf1942/Objects.rfa
    bf_obj = _find_ci(game_dir, "Mods", "bf1942", "Archives", "Objects.rfa")
    if bf_obj:
        data, entries = rfa_tool.read_rfa(bf_obj)
        repls = {}
        for e in entries:
            nl = e[0].lower().replace("\\", "/")
            if nl == "objects/soldiers/common/ai/objects.con":
                txt = rfa_tool.extract_entry(data, e).decode("latin1", errors="replace")
                new_txt = txt.replace(
                    "aiTemplatePlugIn.coverSearchRadius 20.0", "aiTemplatePlugIn.coverSearchRadius 30.0", 1
                ).replace(
                    "aiTemplatePlugIn.setHearingProbability 0.01 0.1", "aiTemplatePlugIn.setHearingProbability 0.25 0.65", 1
                )
                if new_txt != txt:
                    repls[e[0]] = new_txt.encode("latin1")
            elif "vehicles/land/" in nl and nl.endswith("/ai/objects.con"):
                txt = rfa_tool.extract_entry(data, e).decode("latin1", errors="replace")
                new_txt, ch = _patch_vehicle_ai_cover(txt)
                if ch:
                    repls[e[0]] = new_txt.encode("latin1")
        if repls and not dry_run:
            rfa_tool.patch_rfa(bf_obj, repls, backup_path=os.path.join(backup_dir, "Mods", "bf1942", "Archives", "Objects.rfa"))
        print(f"  {tag} bf1942/Objects.rfa: {len(repls)} soldier/vehicle AI cover files updated")

    # 3. DesertCombat OBJECTS.rfa (+ toggle copies)
    for fn in ["OBJECTS.rfa", "OBJECTS.rfa.bodies_stay", "OBJECTS.rfa.orig"]:
        p = _find_ci(game_dir, "Mods", "DesertCombat", "Archives", fn)
        if not p:
            continue
        data, entries = rfa_tool.read_rfa(p)
        by_low = {e[0].lower().replace("\\", "/"): e for e in entries}
        repls = {}

        for key, content in [
            ("OBJECTS/handweapons/SA-7/Ai/Weapons.con", DC_SA7),
            ("OBJECTS/handweapons/Skorpion/AI/Weapons.con", DC_SKORPION),
            ("OBJECTS/handweapons/APLandmine/Ai/Weapons.con", DC_APMINE),
            ("OBJECTS/handweapons/SmokeGrenade/Ai/Weapons.con", DC_SMOKE),
        ]:
            cur_e = by_low.get(key.lower())
            if cur_e is None or rfa_tool.extract_entry(data, cur_e) != content:
                repls[cur_e[0] if cur_e else key] = content

        for key, old_r, new_r in [
            ("objects/handweapons/m9_beretta/ai/weapons.con", "maxRange 25.0", "maxRange 55.0"),
            ("objects/handweapons/browninghipo/ai/weapons.con", "maxRange 25.0", "maxRange 55.0"),
            ("objects/handweapons/remington/ai/weapons.con", "maxRange 50.0", "maxRange 75.0"),
            ("objects/handweapons/saiga12k/ai/weapons.con", "maxRange 60.0", "maxRange 80.0"),
        ]:
            cur_e = by_low.get(key)
            if cur_e:
                txt = rfa_tool.extract_entry(data, cur_e).decode("latin1", errors="replace")
                if old_r in txt:
                    repls[cur_e[0]] = _crlf(txt.replace(old_r, new_r))

        bk_e = by_low.get("objects/items/basekit/ai/objects.con")
        if bk_e:
            basekit = rfa_tool.extract_entry(data, bk_e).decode("latin1", errors="replace")
            orig_bk = basekit
            basekit = basekit.replace(
                "kitTemplate.create SpecOps SpecOps\r\n\r\n"
                "kitTemplate.setStrategicStrength 0 2\r\n"
                "kitTemplate.setStrategicStrength 1 1\r\n\r\n"
                "kitTemplate.setBattleStrength Infantry    4.0\r\n"
                "kitTemplate.setBattleStrength LightArmour 0.0\r\n"
                "kitTemplate.setBattleStrength HeavyArmour 0.0",
                "kitTemplate.create SpecOps SpecOps\r\n\r\n"
                "kitTemplate.setStrategicStrength 0 2\r\n"
                "kitTemplate.setStrategicStrength 1 1\r\n\r\n"
                "kitTemplate.setBattleStrength Infantry    6.0\r\n"
                "kitTemplate.setBattleStrength LightArmour 4.0\r\n"
                "kitTemplate.setBattleStrength HeavyArmour 3.0",
                1,
            ).replace(
                "kitTemplate.create Support Support\r\n\r\n"
                "kitTemplate.setStrategicStrength 0 1\r\n"
                "kitTemplate.setStrategicStrength 1 1\r\n\r\n"
                "kitTemplate.setBattleStrength Infantry    4.0\r\n"
                "kitTemplate.setBattleStrength LightArmour 0.0\r\n"
                "kitTemplate.setBattleStrength HeavyArmour 0.0",
                "kitTemplate.create Support Support\r\n\r\n"
                "kitTemplate.setStrategicStrength 0 1\r\n"
                "kitTemplate.setStrategicStrength 1 1\r\n\r\n"
                "kitTemplate.setBattleStrength Infantry    6.0\r\n"
                "kitTemplate.setBattleStrength LightArmour 3.0\r\n"
                "kitTemplate.setBattleStrength HeavyArmour 2.0",
                1,
            )
            if basekit != orig_bk:
                repls[bk_e[0]] = _crlf(basekit)

        for e in entries:
            nl = e[0].lower().replace("\\", "/")
            if "vehicles/land/" in nl and nl.endswith("/ai/objects.con"):
                txt = rfa_tool.extract_entry(data, e).decode("latin1", errors="replace")
                new_txt, ch = _patch_vehicle_ai_cover(txt)
                if ch:
                    repls[e[0]] = new_txt.encode("latin1")

        if repls and not dry_run:
            bk = os.path.join(backup_dir, "Mods", "DesertCombat", "Archives", fn) if fn == "OBJECTS.rfa" else None
            rfa_tool.patch_rfa(p, repls, backup_path=bk)
        print(f"  {tag} DesertCombat/{fn}: {len(repls)} AI/cover files updated")

    # 4. DC_Final objects.rfa (+ toggle copies)
    for fn in ["objects.rfa", "objects.rfa.bodies_stay", "objects.rfa.orig"]:
        p = _find_ci(game_dir, "Mods", "DC_Final", "Archives", fn)
        if not p:
            continue
        data, entries = rfa_tool.read_rfa(p)
        by_low = {e[0].lower().replace("\\", "/"): e for e in entries}
        repls = {}

        for key, content in [
            ("objects/handweapons/SA-7/AI/Weapons.con", DCF_SA7),
            ("objects/handweapons/Skorpion/AI/Weapons.con", DCF_SKORPION),
            ("objects/handweapons/Binoculars/AI/Weapons.con", DCF_BINO),
        ]:
            cur_e = by_low.get(key.lower())
            if cur_e is None or rfa_tool.extract_entry(data, cur_e) != content:
                repls[cur_e[0] if cur_e else key] = content

        for e in entries:
            nl = e[0].lower().replace("\\", "/")
            if "vehicles/land/" in nl and nl.endswith("/ai/objects.con"):
                txt = rfa_tool.extract_entry(data, e).decode("latin1", errors="replace")
                new_txt, ch = _patch_vehicle_ai_cover(txt)
                if ch:
                    repls[e[0]] = new_txt.encode("latin1")

        if repls and not dry_run:
            bk = os.path.join(backup_dir, "Mods", "DC_Final", "Archives", fn) if fn == "objects.rfa" else None
            rfa_tool.patch_rfa(p, repls, backup_path=bk)
        print(f"  {tag} DC_Final/{fn}: {len(repls)} AI/cover files updated")

    # 5. DC & DC_Final level AI.con enhancements
    for mod in ["DesertCombat", "DC_Final"]:
        ldir = _find_ci(game_dir, "Mods", mod, "Archives", "bf1942", "levels")
        if not ldir:
            continue
        patched_lvls = 0
        for fn in sorted(os.listdir(ldir)):
            if not fn.lower().endswith(".rfa"):
                continue
            p = os.path.join(ldir, fn)
            try:
                data, entries = rfa_tool.read_rfa(p)
            except Exception:
                continue
            ai_entry = next((e for e in entries if e[1] > 0 and e[0].lower().replace("\\", "/").endswith("/ai.con")), None)
            if not ai_entry:
                continue
            txt = rfa_tool.extract_entry(data, ai_entry).decode("latin1", errors="replace")
            orig_txt = txt
            txt = txt.replace("aiSettings.setViewDistance 160", "aiSettings.setViewDistance 240")
            txt = txt.replace("AIBotManager.setLodLevelTicks 6 6 6", "AIBotManager.setLodLevelTicks 2 4 6")
            txt = txt.replace("AIBotManager.setSensingQuotient 1 1", "AIBotManager.setSensingQuotient 2 1")
            if "viewdistance" not in txt.lower() and "ai.init 2" in txt:
                txt = txt.replace(
                    "ai.init 2",
                    "aiSettings.setViewDistance 300\r\n"
                    "aiSettings.setInformationGridDimension 32\r\n"
                    "ai.init 2\r\n"
                    "AIBotManager.setLodLevelTicks 2 4 6\r\n"
                    "AIBotManager.setSensingQuotient 2 1",
                )
            if txt != orig_txt:
                patched_lvls += 1
                if not dry_run:
                    rfa_tool.patch_rfa(
                        p,
                        {ai_entry[0]: _crlf(txt)},
                        backup_path=os.path.join(backup_dir, "Mods", mod, "Levels", fn),
                    )
        print(f"  {tag} {mod}/levels: {patched_lvls} level AI.con files updated")
