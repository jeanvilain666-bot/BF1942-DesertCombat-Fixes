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

NEW_RADIO_CON = rfa_tool.crlf("""\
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

DC_SA7 = rfa_tool.crlf("""\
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

DC_SKORPION = rfa_tool.crlf("""\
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

DC_APMINE = rfa_tool.crlf("""\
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

DC_SMOKE = rfa_tool.crlf("""\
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

DCF_SA7 = rfa_tool.crlf("""\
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

DCF_SKORPION = rfa_tool.crlf("""\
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

DCF_BINO = rfa_tool.crlf("""\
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

DC_MIRAGE_AI_OBJECTS = rfa_tool.crlf("""\
aiTemplatePlugIn.create Unit MirageUnit
aiTemplatePlugIn.equipmentType 1
aiTemplatePlugIn.setStrategicStrength 0 3
aiTemplatePlugIn.setStrategicStrength 1 3
aiTemplatePlugIn.create Cover MirageCover
aiTemplatePlugIn.coverValue 2.0
aiTemplatePlugIn.create Physical MiragePhysical
aiTemplatePlugIn.setStrType Air
aiTemplatePlugIn.create ControlInfo3d MirageCtrl
aiTemplatePlugIn.driveTurnControl     PIYaw
aiTemplatePlugIn.driveThrottleControl PIThrottle
aiTemplatePlugIn.aimHorizontalControl PIYaw
aiTemplatePlugIn.aimVerticalControl   PIPitch
aiTemplatePlugIn.driveRollControl     PIRoll
aiTemplatePlugIn.drivePitchControl    PIPitch
aiTemplatePlugIn.aimRollControl       PIRoll
aiTemplatePlugIn.aimThrottleControl   PIThrottle
aiTemplatePlugIn.throttleSensitivity -3.0
aiTemplatePlugIn.pitchSensitivity    -1.0
aiTemplatePlugIn.rollSensitivity     -1.3
aiTemplatePlugIn.yawSensitivity       0.3
aiTemplatePlugIn.throttleLookAhead    1.0
aiTemplatePlugIn.pitchLookAhead       1.2
aiTemplatePlugIn.rollLookAhead        1.5
aiTemplatePlugIn.yawLookAhead         0.3
aiTemplatePlugIn.throttleScale        1.0
aiTemplatePlugIn.pitchScale           0.0420
aiTemplatePlugIn.rollScale            0.0680
aiTemplatePlugIn.yawScale             0.0275
aiTemplatePlugIn.maxRollAngle         0.9000
aiTemplatePlugIn.maxClimbAngle        0.3050
aiTemplatePlugIn.create Mobile MirageMobile
aiTemplatePlugIn.vehicleNumber 1
aiTemplatePlugIn.maxSpeed 60.0
aiTemplatePlugIn.turnRadius 25.0
aiTemplatePlugIn.create Armament MirageArms
aiTemplatePlugIn.setIsAntiAircraft 1

aiTemplate.create Mirage
aiTemplate.addType ITUnit
aiTemplate.addType ITMobile
aiTemplate.addType ITAir
aiTemplate.degeneration 5
aiTemplate.allowedTimeDiff 0.5
aiTemplate.basicTemp 15
aiTemplate.commonKnowledge 0
aiTemplate.addPlugIn MirageUnit
aiTemplate.addPlugIn MirageCover
aiTemplate.addPlugIn MiragePhysical
aiTemplate.addPlugIn MirageCtrl
aiTemplate.addPlugIn MirageMobile
aiTemplate.addPlugIn MirageArms
""")

DC_MIRAGE_AI_WEAPONS = rfa_tool.crlf("""\
weaponTemplate.create MirageMachineGun
weaponTemplate.burst 1
weaponTemplate.indirect 0
weaponTemplate.minRange 1.0
weaponTemplate.maxRange 800.0
weaponTemplate.weaponActivate PINone
weaponTemplate.weaponFire PIFire
weaponTemplate.setStrength Infantry    7.0
weaponTemplate.setStrength LightArmour 4.0
weaponTemplate.setStrength HeavyArmour 0.0
weaponTemplate.setStrength NavalArmour 0.0
weaponTemplate.setStrength Submarine   0.0
weaponTemplate.setStrength Air         9.0

weaponTemplate.create MirageMissiles
weaponTemplate.burst 0
weaponTemplate.indirect 0
weaponTemplate.minRange 20.0
weaponTemplate.maxRange 1000.0
weaponTemplate.weaponActivate PINone
weaponTemplate.weaponFire PIAltFire
weaponTemplate.setStrength Infantry    5.0
weaponTemplate.setStrength LightArmour 7.0
weaponTemplate.setStrength HeavyArmour 7.0
weaponTemplate.setStrength NavalArmour 4.0
weaponTemplate.setStrength Submarine   0.0
weaponTemplate.setStrength Air         9.0
""")

DCF_M6_AI_WEAPONS = rfa_tool.crlf("""\
weaponTemplate.create M2A3_SA_Launcher
weaponTemplate.burst 0
weaponTemplate.indirect 0
weaponTemplate.minRange 15.0
weaponTemplate.maxRange 450.0
weaponTemplate.exitVelocity 300
weaponTemplate.useAimerOnly 1
weaponTemplate.weaponActivate PINone
weaponTemplate.weaponFire PIAltFire
weaponTemplate.setStrength Infantry    0.0
weaponTemplate.setStrength LightArmour 1.0
weaponTemplate.setStrength HeavyArmour 0.0
weaponTemplate.setStrength NavalArmour 0.0
weaponTemplate.setStrength Submarine   0.0
weaponTemplate.setStrength Air         10.0
weaponTemplate.setSoundSphereRadius 180.0
""")

DCF_AK47_NOGP30_AI = rfa_tool.crlf("""\
weaponTemplate.create AK47_nogp30AI
weaponTemplate.burst 1
weaponTemplate.indirect 0
weaponTemplate.minRange 0.0
weaponTemplate.maxRange 175.0
weaponTemplate.weaponActivate PIMenuSelect3
weaponTemplate.weaponFire PIFire
weaponTemplate.setStrength Infantry    5.0
weaponTemplate.setStrength LightArmour 1.0
weaponTemplate.setStrength HeavyArmour 0.0
weaponTemplate.setStrength NavalArmour 0.0
weaponTemplate.setStrength Submarine   0.0
weaponTemplate.setStrength Air         2.0
weaponTemplate.setSoundSphereRadius 120.0
""")


CTRL_INFO_LINES = """\
aiTemplatePlugIn.driveTurnControl           PIYaw
aiTemplatePlugIn.driveThrottleControl       PIThrottle
aiTemplatePlugIn.aimHorizontalControl       PIMouseLookX
aiTemplatePlugIn.aimVerticalControl         PIMouseLookY
aiTemplatePlugIn.lookHorizontalControl      PIMouseLookX
aiTemplatePlugIn.lookVerticalControl        PIMouseLookY
aiTemplatePlugIn.throttleSensitivity       -1.0
aiTemplatePlugIn.pitchSensitivity           0.21817
aiTemplatePlugIn.rollSensitivity           -0.21817
aiTemplatePlugIn.yawSensitivity            -2.5
aiTemplatePlugIn.lookVerticalSensitivity    0.21817
aiTemplatePlugIn.lookHorizontalSensitivity -0.21817
aiTemplatePlugIn.throttleLookAhead          1.0
aiTemplatePlugIn.pitchLookAhead             1.0
aiTemplatePlugIn.rollLookAhead              1.0
aiTemplatePlugIn.yawLookAhead               1.0
aiTemplatePlugIn.lookVerticalLookAhead      1.0
aiTemplatePlugIn.lookHorizontalLookAhead    1.0
aiTemplatePlugIn.throttleScale              1.0
aiTemplatePlugIn.pitchScale                 5.0
aiTemplatePlugIn.rollScale                  5.0
aiTemplatePlugIn.yawScale                   0.0020
aiTemplatePlugIn.lookVerticalScale          1.0
aiTemplatePlugIn.lookHorizontalScale        1.0\
"""


def _make_naval_ai(tpl: str, max_speed: float = 14.5, equip: int = 7, gunner: str | None = None) -> bytes:
    gun_blk = ""
    if gunner:
        gun_blk = f"""
aiTemplatePlugIn.create Armament {gunner}Arms
aiTemplatePlugIn.setIsAntiAircraft 1
aiTemplatePlugIn.create Unit {gunner}Unit
aiTemplatePlugIn.equipmentType 4
aiTemplatePlugIn.setStrategicStrength 0 1
aiTemplatePlugIn.setStrategicStrength 1 1
aiTemplatePlugIn.setSelectKey PIMenuSelect2
aiTemplatePlugIn.setHasExposedSoldier 1
aiTemplatePlugIn.create ControlInfo {gunner}Ctrl
{CTRL_INFO_LINES}
aiTemplatePlugIn.setCameraRelativeMinRotationDeg -360/-60/0
aiTemplatePlugIn.setCameraRelativeMaxRotationDeg 360/45/0

aiTemplate.create {gunner}
aiTemplate.addType ITUnit
aiTemplate.addType ITNaval
aiTemplate.degeneration 15
aiTemplate.allowedTimeDiff 2
aiTemplate.basicTemp 5
aiTemplate.commonKnowledge 0
aiTemplate.secondary 1
aiTemplate.addPlugIn {gunner}Arms
aiTemplate.addPlugIn {gunner}Unit
aiTemplate.addPlugIn {gunner}Ctrl
"""
    return rfa_tool.crlf(f"""\
aiTemplatePlugIn.create Unit {tpl}Unit
aiTemplatePlugIn.equipmentType {equip}
aiTemplatePlugIn.setStrategicStrength 0 1
aiTemplatePlugIn.setStrategicStrength 1 0

aiTemplatePlugIn.create Mobile {tpl}Mobile
aiTemplatePlugIn.vehicleNumber 3
aiTemplatePlugIn.maxSpeed {max_speed}
aiTemplatePlugIn.turnRadius 35.0
aiTemplatePlugIn.coverSearchRadius 50.0
aiTemplatePlugIn.lodHeight -1.5

aiTemplatePlugIn.create Physical {tpl}Physical
aiTemplatePlugIn.setStrType HeavyArmour

aiTemplatePlugIn.create ControlInfo {tpl}Ctrl
{CTRL_INFO_LINES}

aiTemplate.create {tpl}
aiTemplate.addType ITMobile
aiTemplate.addType ITNaval
aiTemplate.addType ITUnit
aiTemplate.degeneration 20
aiTemplate.allowedTimeDiff 2
aiTemplate.basicTemp 10
aiTemplate.commonKnowledge 0
aiTemplate.addPlugIn {tpl}Unit
aiTemplate.addPlugIn {tpl}Physical
aiTemplate.addPlugIn {tpl}Ctrl
aiTemplate.addPlugIn {tpl}Mobile
{gun_blk}""")


def _make_seat_ai_block(tpl: str, select_key: str, it_type: str = "ITAir", armed: bool = False) -> str:
    arms_decl = f"aiTemplatePlugIn.create Armament {tpl}Arms\naiTemplatePlugIn.setIsAntiAircraft 1\n" if armed else ""
    arms_add = f"aiTemplate.addPlugIn {tpl}Arms\n" if armed else ""
    equip = 4 if armed else 8
    return (
        f"\n{arms_decl}"
        f"aiTemplatePlugIn.create Unit {tpl}Unit\n"
        f"aiTemplatePlugIn.equipmentType {equip}\n"
        f"aiTemplatePlugIn.setStrategicStrength 0 1\n"
        f"aiTemplatePlugIn.setStrategicStrength 1 0\n"
        f"aiTemplatePlugIn.setSelectKey {select_key}\n"
        f"aiTemplatePlugIn.setHasExposedSoldier 1\n"
        f"aiTemplatePlugIn.create ControlInfo {tpl}Ctrl\n"
        f"{CTRL_INFO_LINES}\n"
        f"aiTemplatePlugIn.setCameraRelativeMinRotationDeg -80/-80/0\n"
        f"aiTemplatePlugIn.setCameraRelativeMaxRotationDeg 80/80/0\n"
        f"aiTemplate.create {tpl}\n"
        f"aiTemplate.addType ITUnit\n"
        f"aiTemplate.addType ITBiological\n"
        f"aiTemplate.addType {it_type}\n"
        f"aiTemplate.degeneration 10\n"
        f"aiTemplate.allowedTimeDiff 0.5\n"
        f"aiTemplate.basicTemp 10\n"
        f"aiTemplate.commonKnowledge 0\n"
        f"aiTemplate.secondary 1\n"
        f"{arms_add}"
        f"aiTemplate.addPlugIn {tpl}Unit\n"
        f"aiTemplate.addPlugIn {tpl}Ctrl\n"
    ).replace("\n", "\r\n")


def _inject_pco_ai_template(txt: str, pco_name: str, ai_name: str) -> str:
    if re.search(rf"(?im)^\s*ObjectTemplate\.aiTemplate\s+{re.escape(ai_name)}\b", txt):
        return txt
    return re.sub(
        rf"(?im)^(\s*ObjectTemplate\.create\s+PlayerControlObject\s+{re.escape(pco_name)}\b.*)$",
        rf"\1\r\nObjectTemplate.aiTemplate {ai_name}",
        txt,
        count=1,
    )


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


def _dedupe_ai_con_lines(txt: str) -> str:
    """Remove duplicate AI.con settings lines created by earlier patch runs."""
    seen = set()
    prefixes = (
        "aisettings.setviewdistance ",
        "aisettings.setinformationgriddimension ",
        "aibotmanager.setlodlevelticks ",
        "aibotmanager.setsensingquotient ",
    )
    out = []
    for line in txt.splitlines():
        low = line.strip().lower()
        key = next((p for p in prefixes if low.startswith(p)), None)
        if key:
            if key in seen:
                continue
            seen.add(key)
        out.append(line)
    return "\r\n".join(out) + ("\r\n" if txt.endswith(("\r\n", "\n")) else "")


def apply_ai_and_cover(game_dir: str, backup_dir: str, dry_run: bool = False) -> None:
    tag = "[DRY-RUN]" if dry_run else "[OK]"

    # 1. Core bf1942 Game.rfa
    game_rfa = rfa_tool.find_ci(game_dir, "Mods", "bf1942", "Archives", "bf1942", "Game.rfa")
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
                backup_path=rfa_tool.backup_path_for(game_dir, backup_dir, game_rfa),
            )
        print(f"  {tag} bf1942/Game.rfa: {len(repls)} AI config files updated")

    # 2. Soldier AI, Naval AI & Land Vehicle ITCover in bf1942/Objects.rfa
    bf_obj = rfa_tool.find_ci(game_dir, "Mods", "bf1942", "Archives", "Objects.rfa")
    if bf_obj:
        data, entries = rfa_tool.read_rfa(bf_obj)
        by_low = {e[0].lower().replace("\\", "/"): e for e in entries}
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
            elif nl in (
                "objects/vehicles/sea/elco80/objects.con",
                "objects/vehicles/sea/type38/objects.con",
                "objects/vehicles/sea/sub7c/objects.con",
                "objects/vehicles/sea/gato/objects.con",
            ):
                pco_map = {
                    "objects/vehicles/sea/elco80/objects.con": ("Elco80", "Elco80AI"),
                    "objects/vehicles/sea/type38/objects.con": ("Type38", "Type38AI"),
                    "objects/vehicles/sea/sub7c/objects.con": ("Sub7C", "Sub7CAI"),
                    "objects/vehicles/sea/gato/objects.con": ("Gato", "GatoAI"),
                }
                pco_n, ai_n = pco_map[nl]
                txt = rfa_tool.extract_entry(data, e).decode("latin1", errors="replace")
                new_txt = _inject_pco_ai_template(txt, pco_n, ai_n)
                if new_txt != txt:
                    repls[e[0]] = rfa_tool.crlf(new_txt)

        naval_ai_entries = [
            ("Objects/Vehicles/Sea/Elco80/AI/Objects.con", _make_naval_ai("Elco80AI", 18.0, 7, "Elco80MG")),
            ("Objects/Vehicles/Sea/Type38/AI/Objects.con", _make_naval_ai("Type38AI", 18.0, 7, "Type38MG")),
            ("Objects/Vehicles/Sea/Sub7C/AI/Objects.con", _make_naval_ai("Sub7CAI", 10.0, 7)),
            ("Objects/Vehicles/Sea/Gato/AI/Objects.con", _make_naval_ai("GatoAI", 10.0, 7)),
            (
                "Objects/Vehicles/Sea/Elco80Raft/AI/Objects.con",
                _make_naval_ai("PTRaftAI", 10.0, 7)
                + rfa_tool.crlf(_make_seat_ai_block("DingyPassenger5", "PIMenuSelect2", it_type="ITNaval")),
            ),
            ("Objects/Vehicles/Sea/Type38Raft/AI/Objects.con", _make_naval_ai("Type38RaftAI", 10.0, 7)),
        ]
        for key, content in naval_ai_entries:
            cur_e = by_low.get(key.lower())
            if cur_e is None or rfa_tool.extract_entry(data, cur_e) != content:
                repls[cur_e[0] if cur_e else key] = content

        if repls and not dry_run:
            rfa_tool.patch_rfa(bf_obj, repls, backup_path=rfa_tool.backup_path_for(game_dir, backup_dir, bf_obj))
        print(f"  {tag} bf1942/Objects.rfa: {len(repls)} soldier/vehicle/naval AI files updated")

    # 3. DesertCombat OBJECTS.rfa
    dc_obj = rfa_tool.find_ci(game_dir, "Mods", "DesertCombat", "Archives", "OBJECTS.rfa")
    if dc_obj:
        data, entries = rfa_tool.read_rfa(dc_obj)
        by_low = {e[0].lower().replace("\\", "/"): e for e in entries}
        repls = {}

        for key, content in [
            ("OBJECTS/handweapons/SA-7/Ai/Weapons.con", DC_SA7),
            ("OBJECTS/handweapons/Skorpion/AI/Weapons.con", DC_SKORPION),
            ("OBJECTS/handweapons/APLandmine/Ai/Weapons.con", DC_APMINE),
            ("OBJECTS/handweapons/SmokeGrenade/Ai/Weapons.con", DC_SMOKE),
            ("OBJECTS/vehicles/air/Mirage/AI/Objects.con", DC_MIRAGE_AI_OBJECTS),
            ("OBJECTS/vehicles/air/Mirage/AI/Weapons.con", DC_MIRAGE_AI_WEAPONS),
        ]:
            cur_e = by_low.get(key.lower())
            if cur_e is None or rfa_tool.extract_entry(data, cur_e) != content:
                repls[cur_e[0] if cur_e else key] = content

        for key, old_s, new_s in [
            ("objects/vehicles/air/f-14a/weapons.con", "ObjectTemplate.aiTemplate F14AMachineGun", "ObjectTemplate.aiTemplate F14AGun"),
            ("objects/vehicles/air/f-14b/weapons.con", "ObjectTemplate.aiTemplate F14BMachineGun", "ObjectTemplate.aiTemplate F14BGun"),
            ("objects/vehicles/air/mi24d/weapons.con", "ObjectTemplate.aiTemplate Mi25DS5", "ObjectTemplate.aiTemplate Mi24DS5"),
        ]:
            cur_e = by_low.get(key)
            if cur_e:
                txt = rfa_tool.extract_entry(data, cur_e).decode("latin1", errors="replace")
                if old_s in txt:
                    repls[cur_e[0]] = rfa_tool.crlf(txt.replace(old_s, new_s))

        for key in (
            "objects/vehicles/air/uh-60l/objects.con",
            "objects/vehicles/air/uh-60q/objects.con",
            "objects/vehicles/air/h-6/objects.con",
        ):
            cur_e = by_low.get(key)
            if cur_e:
                txt = rfa_tool.extract_entry(data, cur_e).decode("latin1", errors="replace")
                new_txt = re.sub(r"(?im)^\s*rem\s+(ObjectTemplate\.aiTemplate\s+\S+)", r"\1", txt)
                if new_txt != txt:
                    repls[cur_e[0]] = rfa_tool.crlf(new_txt)

        gato_e = by_low.get("objects/vehicles/sea/gato/objects.con")
        if gato_e:
            txt = rfa_tool.extract_entry(data, gato_e).decode("latin1", errors="replace")
            new_txt = _inject_pco_ai_template(txt, "Gato", "GatoAI")
            if new_txt != txt:
                repls[gato_e[0]] = rfa_tool.crlf(new_txt)

        sa_e = by_low.get("objects/vehicles/air/sa-342/ai/objects.con")
        if sa_e:
            txt = rfa_tool.extract_entry(data, sa_e).decode("latin1", errors="replace")
            new_txt = txt
            for tpl, key_sel in [("SA342CoPilot", "PIMenuSelect2"), ("SA342_Passenger3", "PIMenuSelect3"), ("SA342_Passenger4", "PIMenuSelect4")]:
                if f"aitemplate.create {tpl.lower()}" not in new_txt.lower():
                    new_txt += _make_seat_ai_block(tpl, key_sel, it_type="ITAir", armed=False)
            if new_txt != txt:
                repls[sa_e[0]] = rfa_tool.crlf(new_txt)

        shilka_e = by_low.get("objects/vehicles/land/shilka/ai/objects.con")
        if shilka_e:
            txt = rfa_tool.extract_entry(data, shilka_e).decode("latin1", errors="replace")
            if "aitemplate.create shilkatopmg" not in txt.lower():
                new_txt = txt + _make_seat_ai_block("ShilkaTopMG", "PIMenuSelect2", it_type="ITGround", armed=True)
                repls[shilka_e[0]] = rfa_tool.crlf(new_txt)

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
                    repls[cur_e[0]] = rfa_tool.crlf(txt.replace(old_r, new_r))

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
                repls[bk_e[0]] = rfa_tool.crlf(basekit)

        for e in entries:
            nl = e[0].lower().replace("\\", "/")
            if "vehicles/land/" in nl and nl.endswith("/ai/objects.con"):
                txt = rfa_tool.extract_entry(data, e).decode("latin1", errors="replace")
                new_txt, ch = _patch_vehicle_ai_cover(txt)
                if ch:
                    repls[e[0]] = new_txt.encode("latin1")

        if repls and not dry_run:
            rfa_tool.patch_rfa(dc_obj, repls, backup_path=rfa_tool.backup_path_for(game_dir, backup_dir, dc_obj))
        print(f"  {tag} DesertCombat/OBJECTS.rfa: {len(repls)} AI/cover files updated")

    # 4. DC_Final objects.rfa
    dcf_obj = rfa_tool.find_ci(game_dir, "Mods", "DC_Final", "Archives", "objects.rfa")
    if dcf_obj:
        data, entries = rfa_tool.read_rfa(dcf_obj)
        by_low = {e[0].lower().replace("\\", "/"): e for e in entries}
        repls = {}

        for key, content in [
            ("objects/handweapons/SA-7/AI/Weapons.con", DCF_SA7),
            ("objects/handweapons/Skorpion/AI/Weapons.con", DCF_SKORPION),
            ("objects/handweapons/Binoculars/AI/Weapons.con", DCF_BINO),
            ("objects/handweapons/AK47_nogp30/AI/Weapons.con", DCF_AK47_NOGP30_AI),
            ("objects/vehicles/air/Mirage/AI/Objects.con", DC_MIRAGE_AI_OBJECTS),
            ("objects/vehicles/air/Mirage/AI/Weapons.con", DC_MIRAGE_AI_WEAPONS),
            ("objects/vehicles/land/M6Linebacker/AI/Weapons.con", DCF_M6_AI_WEAPONS),
        ]:
            cur_e = by_low.get(key.lower())
            if cur_e is None or rfa_tool.extract_entry(data, cur_e) != content:
                repls[cur_e[0] if cur_e else key] = content

        for key, reps in [
            ("objects/vehicles/air/f-14a/weapons.con", [("ObjectTemplate.aiTemplate F14AMachineGun", "ObjectTemplate.aiTemplate F14AGun")]),
            ("objects/vehicles/air/f-14b/weapons.con", [("ObjectTemplate.aiTemplate F14BMachineGun", "ObjectTemplate.aiTemplate F14BGun")]),
            ("objects/vehicles/air/mi24d/weapons.con", [("ObjectTemplate.aiTemplate Mi25DS5", "ObjectTemplate.aiTemplate Mi24DS5")]),
            (
                "objects/vehicles/land/m6linebacker/objects.con",
                [
                    ("ObjectTemplate.aiTemplate M6-Linebacker_Passenger1", "ObjectTemplate.aiTemplate M2A3_Passenger1"),
                    ("ObjectTemplate.aiTemplate M6-Linebacker_Passenger2", "ObjectTemplate.aiTemplate M2A3_Passenger2"),
                ],
            ),
            ("objects/vehicles/land/ural_recoilless/objects.con", [("ObjectTemplate.aiTemplate Ural5323recoilless", "ObjectTemplate.aiTemplate Ural_recoilless")]),
            ("objects/vehicles/land/ural_zpu/objects.con", [("ObjectTemplate.aiTemplate Ural5323ZPU", "ObjectTemplate.aiTemplate Ural_ZPU")]),
            ("objects/vehicles/land/howitzer_155/objects.con", [("rem ObjectTemplate.aiTemplate 155_howie", "ObjectTemplate.aiTemplate 155_Howie")]),
            ("objects/vehicles/air/uh-60l/objects.con", [("rem ObjectTemplate.aiTemplate ", "ObjectTemplate.aiTemplate ")]),
            ("objects/vehicles/air/uh-60q/objects.con", [("rem ObjectTemplate.aiTemplate ", "ObjectTemplate.aiTemplate ")]),
        ]:
            cur_e = by_low.get(key)
            if cur_e:
                txt = rfa_tool.extract_entry(data, cur_e).decode("latin1", errors="replace")
                new_txt = txt
                for old_s, new_s in reps:
                    new_txt = new_txt.replace(old_s, new_s)
                if new_txt != txt:
                    repls[cur_e[0]] = rfa_tool.crlf(new_txt)

        for e in entries:
            nl = e[0].lower().replace("\\", "/")
            if "vehicles/land/" in nl and nl.endswith("/ai/objects.con"):
                txt = rfa_tool.extract_entry(data, e).decode("latin1", errors="replace")
                new_txt, ch = _patch_vehicle_ai_cover(txt)
                if ch:
                    repls[e[0]] = new_txt.encode("latin1")

        if repls and not dry_run:
            rfa_tool.patch_rfa(dcf_obj, repls, backup_path=rfa_tool.backup_path_for(game_dir, backup_dir, dcf_obj))
        print(f"  {tag} DC_Final/objects.rfa: {len(repls)} AI/cover files updated")

    # 5. DC & DC_Final level AI.con enhancements
    for mod in ["DesertCombat", "DC_Final"]:
        ldir = rfa_tool.find_ci(game_dir, "Mods", mod, "Archives", "bf1942", "levels")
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
            txt = _dedupe_ai_con_lines(txt)
            if txt != orig_txt:
                patched_lvls += 1
                if not dry_run:
                    rfa_tool.patch_rfa(
                        p,
                        {ai_entry[0]: rfa_tool.crlf(txt)},
                        backup_path=rfa_tool.backup_path_for(game_dir, backup_dir, p),
                    )
        print(f"  {tag} {mod}/levels: {patched_lvls} level AI.con files updated")
