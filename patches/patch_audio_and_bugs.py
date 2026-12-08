"""
Audio clarity, round-end crash (D3D9Snap), and stock DC_Final syntax fixes.

1. Flag-capture / flag-loss voiceover clarity:
   - Smoothly boosts & soft-limits (tanh knee, -6.5 dBFS active RMS, zero harsh clipping)
     all WeNowHaveControlOver*.wav & WeHaveLostControlOf*.wav (11/22/44 kHz, USEnglish & Iraqi)
     into sound_001.rfa for DC_Final and DesertCombat.
   - Raises DirectSound software channels 32 -> 64 in Sound.con / SoundHigh.con so voice
     callouts are never starved during 64-bot / 400% battles.
   - Adds explicit volume 1.0 to GainControlPoint / LoseControlPoint in GamePlay.ssc.
2. Fixes stock DC_Final syntax bug in objects/effects/e_smokegrenade/Effects.con
   ('100/6rem ObjectTemplate.' missing newline).
3. Checks for and removes crashing .NET D3D9Snap shim (d3d9_core.dll + tiny d3d9.dll) if
   d3d9_vk.dll (native DXVK) is available, preventing round-end / map-transition silent CTDs.
"""

import io
import math
import os
import re
import shutil
import struct
import wave

from . import rfa_tool

TARGET_WAV_NAMES = {
    "wenowhavecontrolover.wav",
    "wenowhavecontrolover2.wav",
    "wenowhavecontrolover3.wav",
    "wenowhavecontrolover4.wav",
    "wehavelostcontrolof.wav",
    "wehavelostcontrolof2.wav",
    "wehavelostcontrolof3.wav",
}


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


def boost_wav_pcm16(raw_wav: bytes, target_rms_db: float = -6.5, max_gain_db: float = 9.5) -> tuple[bytes, float, float]:
    """Boost 16-bit PCM WAV to target active-speech RMS dBFS with smooth tanh soft-limiting."""
    with wave.open(io.BytesIO(raw_wav), "rb") as wf:
        params = wf.getparams()
        if wf.getsampwidth() != 2:
            return raw_wav, -99.0, -99.0
        pcm = wf.readframes(wf.getnframes())
    samps = struct.unpack(f"<{len(pcm)//2}h", pcm)
    if not samps:
        return raw_wav, -99.0, -99.0

    active = [x for x in samps if abs(x) > 1000] or samps
    rms = (sum(x * x for x in active) / len(active)) ** 0.5
    cur_db = 20.0 * math.log10(max(1.0, rms) / 32768.0)
    gain_db = max(0.0, min(max_gain_db, target_rms_db - cur_db))
    gain = 10.0 ** (gain_db / 20.0)

    out = bytearray(len(pcm))
    idx = 0
    for x in samps:
        v = (x / 32768.0) * gain
        av = abs(v)
        if av > 0.80:
            excess = (av - 0.80) / 0.16
            nv = 0.80 + 0.16 * math.tanh(excess)
            v = nv if v >= 0 else -nv
        iv = max(-32767, min(32767, int(round(v * 32767.0))))
        struct.pack_into("<h", out, idx, iv)
        idx += 2

    out_samps = struct.unpack(f"<{len(out)//2}h", out)
    new_active = [x for x in out_samps if abs(x) > 1000] or out_samps
    new_rms = (sum(x * x for x in new_active) / len(new_active)) ** 0.5
    new_db = 20.0 * math.log10(max(1.0, new_rms) / 32768.0)

    bio = io.BytesIO()
    with wave.open(bio, "wb") as wf:
        wf.setparams(params)
        wf.writeframes(bytes(out))
    return bio.getvalue(), cur_db, new_db


def _build_boosted_sound001(mod_name: str, src_sound_rfa: str, dst_sound001_rfa: str, backup_dir: str, dry_run: bool) -> int:
    data, entries = rfa_tool.read_rfa(src_sound_rfa)
    boosted_map = {}
    for e in entries:
        nl = e[0].lower().replace("\\", "/")
        base = nl.split("/")[-1]
        if base in TARGET_WAV_NAMES and any(f"/{lang}/" in nl for lang in ("usenglish", "iraqi")):
            raw = rfa_tool.extract_entry(data, e)
            new_raw, _, _ = boost_wav_pcm16(raw)
            boosted_map[nl] = (e[0], new_raw)

    if dry_run:
        return len(boosted_map)

    items = []
    if os.path.exists(dst_sound001_rfa):
        bk = os.path.join(backup_dir, "Mods", mod_name, "Archives", "sound_001.rfa")
        if not os.path.exists(bk):
            os.makedirs(os.path.dirname(bk), exist_ok=True)
            shutil.copy2(dst_sound001_rfa, bk)
        d0, ents0 = rfa_tool.read_rfa(bk)
        hdr = d0[:0x9c]
        for e in ents0:
            nl = e[0].lower().replace("\\", "/")
            if nl in boosted_map:
                items.append(boosted_map.pop(nl))
            else:
                items.append((e[0], rfa_tool.extract_entry(d0, e)))
    else:
        hdr = data[:0x9c]
    for nl in sorted(boosted_map.keys()):
        items.append(boosted_map[nl])

    rfa_tool.write_uncompressed_rfa(dst_sound001_rfa, hdr, items)
    return len(items)


def apply_audio_and_bugs(game_dir: str, backup_dir: str, dry_run: bool = False) -> None:
    tag = "[DRY-RUN]" if dry_run else "[OK]"

    # 1. Remove crashing .NET D3D9Snap shim if present and native DXVK d3d9_vk.dll exists
    d3d9_path = os.path.join(game_dir, "d3d9.dll")
    d3d9_core = os.path.join(game_dir, "d3d9_core.dll")
    d3d9_vk = os.path.join(game_dir, "d3d9_vk.dll")
    if os.path.exists(d3d9_core) or (os.path.exists(d3d9_path) and os.path.getsize(d3d9_path) < 100_000 and os.path.exists(d3d9_vk)):
        if not dry_run:
            snap_bk = os.path.join(backup_dir, "d3d9snap_removed")
            os.makedirs(snap_bk, exist_ok=True)
            if os.path.exists(d3d9_core):
                shutil.copy2(d3d9_core, os.path.join(snap_bk, "d3d9_core.dll"))
                os.remove(d3d9_core)
            if os.path.exists(d3d9_path) and os.path.getsize(d3d9_path) < 100_000:
                shutil.copy2(d3d9_path, os.path.join(snap_bk, "d3d9.dll"))
            if os.path.exists(d3d9_vk):
                shutil.copy2(d3d9_vk, d3d9_path)
        print(f"  {tag} Removed crashing .NET D3D9Snap shim and activated native DXVK d3d9.dll")
    else:
        print(f"  {tag} D3D9 renderer clean (no .NET D3D9Snap shim detected)")

    # 2. Boost flag-capture/loss WAVs into sound_001.rfa
    for mod in ["DC_Final", "DesertCombat"]:
        src = _find_ci(game_dir, "Mods", mod, "Archives", "sound.rfa")
        if src:
            dst = os.path.join(os.path.dirname(src), "sound_001.rfa")
            n = _build_boosted_sound001(mod, src, dst, backup_dir, dry_run)
            print(f"  {tag} {mod}/sound_001.rfa: {n} boosted flag-capture/loss WAV entries")

    # 3. Raise Sound.con software channels 32 -> 64
    for rel in [
        ("Mods", "bf1942", "Settings", "Profiles", "Custom", "Sound.con"),
        ("Mods", "bf1942", "Settings", "Profiles", "Default", "Sound.con"),
        ("Mods", "bf1942", "Settings", "Default", "SoundHigh.con"),
    ]:
        sp = _find_ci(game_dir, *rel)
        if not sp:
            continue
        txt = open(sp, "r", encoding="latin1", errors="replace").read()
        new_txt = re.sub(r"(?im)^game\.setChannels\s+\d+", "game.setChannels 64", txt)
        if new_txt != txt:
            if not dry_run:
                bk = os.path.join(backup_dir, *rel)
                if not os.path.exists(bk):
                    os.makedirs(os.path.dirname(bk), exist_ok=True)
                    shutil.copy2(sp, bk)
                open(sp, "w", encoding="latin1").write(new_txt)
            print(f"  {tag} Set game.setChannels 64 in {'/'.join(rel)}")

    # 4. Explicit volume 1.0 on GamePlay.ssc (GainControlPoint & LoseControlPoint)
    for mod in ["DesertCombat", "bf1942"]:
        gp = _find_ci(game_dir, "Mods", mod, "Archives", "bf1942", "Game.rfa")
        if not gp:
            continue
        data, entries = rfa_tool.read_rfa(gp)
        repls = {}
        for e in entries:
            if e[0].lower().endswith("gameplay.ssc"):
                txt = rfa_tool.extract_entry(data, e).decode("latin1", errors="replace")
                if "volume 1.0" not in txt.lower():
                    new_txt = re.sub(r"(?im)^priority\s+11\s*$", "volume 1.0\r\npriority 11", txt)
                    if new_txt != txt:
                        repls[e[0]] = new_txt.encode("latin1")
        if repls and not dry_run:
            rfa_tool.patch_rfa(gp, repls, backup_path=os.path.join(backup_dir, "Mods", mod, "Archives", "bf1942", os.path.basename(gp)))
        print(f"  {tag} {mod}/Game.rfa GamePlay.ssc: {len(repls)} entries updated")

    # 5. Fix stock DC_Final syntax bug in e_smokegrenade/Effects.con
    for fn in ["objects.rfa", "objects.rfa.bodies_stay", "objects.rfa.orig"]:
        dcf_obj = _find_ci(game_dir, "Mods", "DC_Final", "Archives", fn)
        if not dcf_obj:
            continue
        data, entries = rfa_tool.read_rfa(dcf_obj)
        repls = {}
        for e in entries:
            if e[0].lower().replace("\\", "/") == "objects/effects/e_smokegrenade/effects.con":
                txt = rfa_tool.extract_entry(data, e).decode("latin1", errors="replace")
                if "100/6rem ObjectTemplate." in txt:
                    repls[e[0]] = txt.replace("100/6rem ObjectTemplate.", "100/6\r\nrem ObjectTemplate.").encode("latin1")
        if repls and not dry_run:
            bk = os.path.join(backup_dir, "Mods", "DC_Final", "Archives", fn) if fn == "objects.rfa" else None
            rfa_tool.patch_rfa(dcf_obj, repls, backup_path=bk)
        if repls:
            print(f"  {tag} DC_Final/{fn}: fixed e_smokegrenade/Effects.con syntax typo")
