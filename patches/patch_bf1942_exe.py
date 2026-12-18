"""
BF1942.exe (v1.61b) x86 binary patcher.

Applies seven verified binary enhancements to a clean Battlefield 1942 v1.61b executable:
  - Hooks 1-3: Tactical AI radio rally system (250m listen radius, up to 4 friendly bots rally to player)
  - Hook 4:    Anti-shake vehicle wreck freeze + 20-tick grounded dead-soldier physics lock & collision pass-through + wreck registry + hit-wreck slow-slide drag & clean fade/despawn
  - Hook 5:    Neutralizes deprecated ObjectTemplate.sinkInToLandAfterDeathSpeed (0x54baf0 -> ret 4) so it
               never resets timeToLiveAfterDeath back to 10.0s / fade=1
  - Hook 6:    AI soldier wreck-vault detection (0x500359) & boosted arc jump (0x5016e4 -> 9.2 m/s up + 4.2 m/s fwd)
  - Hook 7:    Live vehicles (mass >= 500 kg) gently push destroyed vehicle wrecks and trigger a 2.2s clean disappearance
  - PE LAA:    Sets IMAGE_FILE_LARGE_ADDRESS_AWARE (0x0020) for 4 GB virtual address space on 64-bit Windows
"""

import argparse
import os
import shutil
import struct


def patch_exe(game_dir: str, backup_dir: str, dry_run: bool = False) -> None:
    exe_path = os.path.join(game_dir, "BF1942.exe")
    backup_path = os.path.join(backup_dir, "BF1942.exe")

    if not os.path.exists(exe_path):
        raise FileNotFoundError(f"BF1942.exe not found at {exe_path}")

    if not os.path.exists(backup_path):
        legacy_bk = os.path.join(game_dir, "_ai_backups", "BF1942.exe")
        if os.path.exists(legacy_bk):
            if not dry_run:
                os.makedirs(os.path.dirname(backup_path), exist_ok=True)
                shutil.copy2(legacy_bk, backup_path)
            src_exe = legacy_bk
        else:
            with open(exe_path, "rb") as f:
                probe = f.read()
            sink_off = 0x54baf0 - 0x401000 + 0x1000
            if probe[sink_off : sink_off + 3] == b"\xc2\x04\x00":
                raise RuntimeError(
                    f"{exe_path} appears already patched and no clean backup was found at {backup_path}. "
                    "Restore a clean BF1942.exe v1.61b or pass --skip-exe."
                )
            if not dry_run:
                os.makedirs(os.path.dirname(backup_path), exist_ok=True)
                shutil.copy2(exe_path, backup_path)
            src_exe = exe_path
    else:
        src_exe = backup_path

    with open(src_exe, "rb") as f:
        buf = bytearray(f.read())

    def va_to_raw(va: int) -> int:
        if 0x401000 <= va < 0x8c3000:
            return va - 0x401000 + 0x1000
        if 0x8c3000 <= va < 0x952000:
            return va - 0x8c3000 + 0x4c3000
        raise ValueError(f"Unexpected VA {va:#x}")

    def expect_bytes(va: int, expected_hex: str):
        raw = va_to_raw(va)
        exp = bytes.fromhex(expected_hex)
        got = bytes(buf[raw:raw+len(exp)])
        assert got == exp, f"Mismatch at {va:#x}: got {got.hex()} expected {exp.hex()}"

    # Verify all hook sites against original backup
    expect_bytes(0x8d8438, "00008c42")  # 70.0f
    expect_bytes(0x48a66e, "e86d4b2900")  # call 0x71f1e0
    expect_bytes(0x754abe, "8b068bced84c2418d95c2418ff90cc000000")  # BBMoveTo urgency + vtable+0xcc
    expect_bytes(0x754ed5, "8b168bceff523c8a480484c90f846a060000")  # BBPGotoWaypointInfantery Order->valid
    expect_bytes(0x754f6c, "8b07d95c24508bcfff500c")  # BBPGotoWaypointInfantery fstp [esp+50]; Order->getType
    expect_bytes(0x755160, "8b078d4c2420518bcfc744243000000000c744243400000000ff5008")  # Inf Order->getPos
    expect_bytes(0x756d90, "8b168bceff523c8a480484c90f8411080000")  # BBPGotoWaypoint2d Order->valid
    expect_bytes(0x756e1e, "8b07d95c24148bcfff500c")  # BBPGotoWaypoint2d fstp [esp+14]; Order->getType
    expect_bytes(0x7570f2, "8b178d442438508bcfc744242800000000c744242c00000000ff5208")  # 2d Order->getPos

    # Ensure .data VirtualSize >= 0x141000
    pe_off = struct.unpack_from("<I", buf, 0x3c)[0]
    num_sec = struct.unpack_from("<H", buf, pe_off + 6)[0]
    opt_sz = struct.unpack_from("<H", buf, pe_off + 20)[0]
    sec_off = pe_off + 24 + opt_sz
    for _ in range(num_sec):
        name = buf[sec_off:sec_off+8].rstrip(b"\x00")
        if name == b".data":
            vsz = struct.unpack_from("<I", buf, sec_off + 8)[0]
            if vsz < 0x141000:
                struct.pack_into("<I", buf, sec_off + 8, 0x141000)
        sec_off += 40

    # Check .text padding 0x8c2b40..0x8c3000 is zero
    assert all(b == 0 for b in buf[va_to_raw(0x8c2b40):va_to_raw(0x8c3000)])

    # --- BSS State Layout in .data (0xa92a00..0xa92d00) ---
    # 0xa92a00: float g_callPos[3] (12 bytes)
    # 0xa92a0c: uint32 g_callTeam
    # 0xa92a10: uint32 g_inReply
    # 0xa92a20: uint32 g_botRallyExpire[64] (256 bytes, ends 0xa92b20)
    # 0xa92b20: float  g_candDist[4] (16 bytes)
    # 0xa92b30: uint32 g_candBotId[4] (16 bytes)
    # 0xa92b40: uint32 g_candPlayerId[4] (16 bytes)
    # 0xa92b50: uint32 g_maxCand
    # 0xa92b54: float  g_rangeSq
    # 0xa92b58: uint32 g_expireTick
    # 0xa92b5c: uint32 g_radioMgr
    # 0xa92b60: float  g_minDistSq (144.0f = 12m^2) -> in .text constants!

    G_CALL_POS    = 0xa92a00
    G_CALL_TEAM   = 0xa92a0c
    G_IN_REPLY    = 0xa92a10
    G_RALLY_EXP   = 0xa92a20
    G_CAND_DIST   = 0xa92b20
    G_CAND_BOTID  = 0xa92b30
    G_CAND_PLRID  = 0xa92b40
    G_MAX_CAND    = 0xa92b50
    G_RANGE_SQ    = 0xa92b54
    G_EXP_TICK    = 0xa92b58
    G_RADIO_MGR   = 0xa92b5c

    GET_TICK_COUNT_IAT = 0x8c3414
    BOT_MGR_PTR        = 0xa897d4
    AI_RADIO_RECEIVE   = 0x71f1e0
    RADIO_MGR_HANDLE   = 0x48a430

    # Tiny x86 assembler helper with labels
    class Asm:
        def __init__(self, base_va: int):
            self.base_va = base_va
            self.code = bytearray()
            self.labels = {}
            self.fixups = []  # (offset, label, kind) kind='rel32' or 'rel8' or 'abs32'

        def cur_va(self) -> int:
            return self.base_va + len(self.code)

        def label(self, name: str):
            assert name not in self.labels
            self.labels[name] = self.cur_va()

        def emit(self, bs: bytes):
            self.code.extend(bs)

        def db(self, *vals):
            self.code.extend(bytes(vals))

        def dd(self, val: int):
            self.code.extend(struct.pack("<I", val & 0xffffffff))

        def df(self, val: float):
            self.code.extend(struct.pack("<f", val))

        def jmp_abs(self, target_va: int):
            rel = target_va - (self.cur_va() + 5)
            self.code.append(0xe9)
            self.code.extend(struct.pack("<i", rel))

        def call_abs(self, target_va: int):
            rel = target_va - (self.cur_va() + 5)
            self.code.append(0xe8)
            self.code.extend(struct.pack("<i", rel))

        def jmp(self, lbl: str):
            self.code.append(0xe9)
            self.fixups.append((len(self.code), lbl, "rel32"))
            self.code.extend(b"\x00\x00\x00\x00")

        def jcc(self, op2: int, lbl: str):
            # 0x0f <op2> rel32
            self.code.extend(bytes([0x0f, op2]))
            self.fixups.append((len(self.code), lbl, "rel32"))
            self.code.extend(b"\x00\x00\x00\x00")

        def call(self, lbl: str):
            self.code.append(0xe8)
            self.fixups.append((len(self.code), lbl, "rel32"))
            self.code.extend(b"\x00\x00\x00\x00")

        def jcc8(self, op: int, lbl: str):
            self.code.append(op)
            self.fixups.append((len(self.code), lbl, "rel8"))
            self.code.append(0)

        def jmp8(self, lbl: str):
            self.code.append(0xeb)
            self.fixups.append((len(self.code), lbl, "rel8"))
            self.code.append(0)

        def finalize(self) -> bytes:
            for off, lbl, kind in self.fixups:
                target = self.labels[lbl]
                if kind == "rel32":
                    src_next = self.base_va + off + 4
                    struct.pack_into("<i", self.code, off, target - src_next)
                elif kind == "rel8":
                    src_next = self.base_va + off + 1
                    disp = target - src_next
                    assert -128 <= disp <= 127, f"rel8 overflow for {lbl}: {disp}"
                    struct.pack_into("<b", self.code, off, disp)
                elif kind == "abs32":
                    struct.pack_into("<I", self.code, off, target)
            return bytes(self.code)

    a = Asm(0x8c2b40)

    # Constants in .text cave (read-only)
    a.label("CONST_144F")
    a.df(144.0)      # 12m^2
    a.label("CONST_2_5F")
    a.df(2.5)        # MoveTo rally urgency

    # Message dispatch table: (uint8 msg_id, uint8 max_cand, uint16 dur_sec, float range_sq) -> 8 bytes/entry
    a.label("MSG_TABLE")
    msg_entries = [
        (0x09, 4, 25, 600.0 * 600.0),  # RMReinforcement
        (0x08, 2, 25, 500.0 * 500.0),  # RMPickup
        (0x30, 3, 20, 250.0 * 250.0),  # RMLocalFollowMe
        (0x2f, 3, 20, 250.0 * 250.0),  # RMLocalStickTogether
        (0x2b, 2, 18, 200.0 * 200.0),  # RMLocalCoverMe
        (0x31, 2, 15, 200.0 * 200.0),  # RMLocalGo
        (0x28, 2, 20, 250.0 * 250.0),  # RMLocalMedic
        (0x36, 2, 20, 250.0 * 250.0),  # RMLocalNeedRepairs
        (0x0a, 2, 20, 400.0 * 400.0),  # RMAntitankSupport
        (0x00, 0,  0, 0.0),            # sentinel
    ]
    for mid, mc, dsec, rsq in msg_entries:
        a.db(mid, mc)
        a.emit(struct.pack("<Hf", dsec, rsq))

    # ---------------------------------------------------------
    # Helper: check_rally_active(esi = Bot*) -> al = 1 if active & > 12m else 0
    # Preserves: ebx, esi, edi, ebp. Clobbers: eax, ecx, edx.
    # ---------------------------------------------------------
    a.label("fn_check_rally")
    a.emit(b"\x8b\x16")                          # mov edx, [esi]
    a.emit(b"\x8b\xce")                          # mov ecx, esi
    a.emit(b"\xff\x92\xdc\x00\x00\x00")          # call [edx+0xdc] -> bot_id
    a.emit(b"\x83\xf8\x40")                      # cmp eax, 64
    a.jcc8(0x73, "rally_false")                  # jae rally_false
    a.emit(b"\x8b\x0c\x85" + struct.pack("<I", G_RALLY_EXP)) # mov ecx, [G_RALLY_EXP + eax*4]
    a.emit(b"\x85\xc9")                          # test ecx, ecx
    a.jcc8(0x74, "rally_false")                  # jz rally_false
    a.emit(b"\x50")                              # push eax (save bot_id)
    a.emit(b"\x51")                              # push ecx (save expire)
    a.emit(b"\xff\x15" + struct.pack("<I", GET_TICK_COUNT_IAT)) # call [GetTickCount]
    a.emit(b"\x59")                              # pop ecx
    a.emit(b"\x3b\xc1")                          # cmp eax, ecx
    a.jcc8(0x73, "rally_expired")                # jae rally_expired
    # Check BotState->pos distance > 12m
    a.emit(b"\x8b\x16")                          # mov edx, [esi]
    a.emit(b"\x8b\xce")                          # mov ecx, esi
    a.emit(b"\xff\x52\x5c")                      # call [edx+0x5c] -> BotState*
    a.emit(b"\x85\xc0")                          # test eax, eax
    a.jcc8(0x74, "rally_pop_false")              # jz
    # Check Bot->team == g_callTeam
    a.emit(b"\x50")                              # push eax (BotState*)
    a.emit(b"\x8b\x16\x8b\xce\xff\x92\xd4\x00\x00\x00") # call bot->getTeam()
    a.emit(b"\x3b\x05" + struct.pack("<I", G_CALL_TEAM)) # cmp eax, [G_CALL_TEAM]
    a.emit(b"\x58")                              # pop eax (BotState*)
    a.jcc8(0x75, "rally_expired")                # jne rally_expired
    # Compute 2D dist^2 (x, z) to g_callPos
    a.emit(b"\xd9\x40\x20")                      # fld [eax+0x20] (x)
    a.emit(b"\xd8\x25" + struct.pack("<I", G_CALL_POS))     # fsub [g_callPos.x]
    a.emit(b"\xd8\xc8")                          # fmul st(0), st(0)
    a.emit(b"\xd9\x40\x28")                      # fld [eax+0x28] (z)
    a.emit(b"\xd8\x25" + struct.pack("<I", G_CALL_POS + 8)) # fsub [g_callPos.z]
    a.emit(b"\xd8\xc8")                          # fmul st(0), st(0)
    a.emit(b"\xde\xc1")                          # faddp st(1), st(0)
    a.emit(b"\xd8\x1d")                          # fcomp [CONST_144F]
    a.fixups.append((len(a.code), "CONST_144F", "abs32"))
    a.code.extend(b"\x00\x00\x00\x00")
    a.emit(b"\xdf\xe0")                          # fnstsw ax
    a.emit(b"\xf6\xc4\x41")                      # test ah, 0x41 (C0|C3 -> <= 144.0)
    a.jcc8(0x75, "rally_expired")                # jnz rally_expired
    a.emit(b"\x58")                              # pop eax (bot_id)
    a.emit(b"\xb0\x01\xc3")                      # mov al, 1; ret

    a.label("rally_expired")
    a.emit(b"\x58")                              # pop eax (bot_id)
    a.emit(b"\xc7\x04\x85" + struct.pack("<I", G_RALLY_EXP) + b"\x00\x00\x00\x00") # mov [G_RALLY_EXP+eax*4], 0
    a.label("rally_false")
    a.emit(b"\x32\xc0\xc3")                      # xor al, al; ret
    a.label("rally_pop_false")
    a.emit(b"\x58\x32\xc0\xc3")                  # pop eax; xor al, al; ret

    # ---------------------------------------------------------
    # Hook 1: Replaces call 0x71f1e0 at 0x48a66e
    # Stack on entry: [ret, msg_id, team, sender_id, pos*, radius, use_dist]
    # At [esp+0x1c + 0x18] = [esp+0x34] is RadioManager* (saved at [esp+0x18] in 0x48a430)
    # ---------------------------------------------------------
    a.label("hook_radio_dispatch")
    # Save RadioManager* from caller's [esp+0x18] -> [esp+0x18 + 0x1c] = [esp+0x34]
    a.emit(b"\x8b\x44\x24\x34")                  # mov eax, [esp+0x34]
    a.emit(b"\xa3" + struct.pack("<I", G_RADIO_MGR)) # mov [G_RADIO_MGR], eax
    # Save args locally before tail/forwarding: msg_id, team, sender_id, pos*
    a.emit(b"\xff\x74\x24\x18")                  # push [esp+0x18] (use_dist)
    a.emit(b"\xff\x74\x24\x18")                  # push [esp+0x18] (radius)
    a.emit(b"\xff\x74\x24\x18")                  # push [esp+0x18] (pos*)
    a.emit(b"\xff\x74\x24\x18")                  # push [esp+0x18] (sender_id)
    a.emit(b"\xff\x74\x24\x18")                  # push [esp+0x18] (team)
    a.emit(b"\xff\x74\x24\x18")                  # push [esp+0x18] (msg_id)
    a.call_abs(AI_RADIO_RECEIVE)                 # call 0x71f1e0 (cleans 24 bytes)

    # Check g_inReply
    a.emit(b"\x83\x3d" + struct.pack("<I", G_IN_REPLY) + b"\x00")
    a.jcc(0x85, "hook1_ret")                     # jnz hook1_ret

    # Check msg_id ([esp+4])
    a.emit(b"\x8b\x44\x24\x04")                  # mov eax, [esp+4] (msg_id)
    # Handle Cancel orders: RMLocalWait (0x24) or RMLocalHoldPosition (0x2c)
    a.emit(b"\x83\xf8\x24")                      # cmp eax, 0x24
    a.jcc(0x84, "hook1_check_human_cancel")
    a.emit(b"\x83\xf8\x2c")                      # cmp eax, 0x2c
    a.jcc(0x84, "hook1_check_human_cancel")

    # Match call-for-backup messages via MSG_TABLE
    a.emit(b"\xba")
    a.fixups.append((len(a.code), "MSG_TABLE", "abs32")); a.dd(0)
    a.label("msg_tbl_loop")
    a.emit(b"\x0f\xb6\x0a")                      # movzx ecx, byte ptr [edx]
    a.emit(b"\x85\xc9")                          # test ecx, ecx
    a.jcc(0x84, "hook1_ret")
    a.emit(b"\x3b\xc1")                          # cmp eax, ecx
    a.jcc8(0x74, "msg_tbl_hit")
    a.emit(b"\x83\xc2\x08")                      # add edx, 8
    a.jmp8("msg_tbl_loop")

    a.label("msg_tbl_hit")
    a.emit(b"\x0f\xb6\x42\x01")                  # movzx eax, byte ptr [edx+1] (max_cand)
    a.emit(b"\xa3" + struct.pack("<I", G_MAX_CAND))
    a.emit(b"\x8b\x4a\x04")                      # mov ecx, [edx+4] (range_sq)
    a.emit(b"\x89\x0d" + struct.pack("<I", G_RANGE_SQ))
    a.emit(b"\x0f\xb7\x42\x02")                  # movzx eax, word ptr [edx+2] (dur_sec)
    a.emit(b"\x69\xc0\xe8\x03\x00\x00")          # imul eax, eax, 1000
    a.jmp8("hook1_verify_human")

    # Verify sender is NOT a bot (if sender_id matches any bot, ignore!)
    a.label("hook1_check_human_cancel")
    a.emit(b"\x33\xc0")                          # eax = 0 (signal cancel)
    a.label("hook1_verify_human")
    a.emit(b"\x53\x56\x57\x55")                  # save ebx, esi, edi, ebp (stack +16)
    a.emit(b"\x8b\xe8")                          # ebp = duration (or 0 for cancel)
    a.emit(b"\x8b\x35" + struct.pack("<I", BOT_MGR_PTR)) # esi = BotManager*
    a.emit(b"\x85\xf6")
    a.jcc(0x84, "hook1_pop_ret")
    a.emit(b"\x8b\x06\x8b\xce\xff\x50\x04")      # eax = BotManager->getCount()
    a.emit(b"\x85\xc0")
    a.jcc(0x8e, "hook1_pop_ret")
    a.emit(b"\x8b\xd8")                          # ebx = count
    a.emit(b"\x33\xff")                          # edi = 0 (index)
    a.label("human_chk_loop")
    a.emit(b"\x8b\x06\x57\x8b\xce\xff\x50\x14")  # call getBot(edi)
    a.emit(b"\x85\xc0")
    a.jcc(0x84, "human_chk_next")
    a.emit(b"\x8b\x10\x8b\xc8\xff\x92\xa8\x00\x00\x00") # call bot->getPlayerId()
    a.emit(b"\x3b\x44\x24\x1c")                  # cmp eax, [esp + 0x1c] (sender_id)
    a.jcc(0x84, "hook1_pop_ret")                 # sender is a bot -> ignore!
    a.label("human_chk_next")
    a.emit(b"\x47\x3b\xfb")                      # inc edi; cmp edi, ebx
    a.jcc(0x8c, "human_chk_loop")

    # If ebp == 0 -> cancel all active rally timers on this team
    a.emit(b"\x85\xed")
    a.jcc(0x85, "hook1_do_dispatch")
    a.emit(b"\x8b\x44\x24\x18")                  # team ([esp+0x18])
    a.emit(b"\x3b\x05" + struct.pack("<I", G_CALL_TEAM))
    a.jcc(0x85, "hook1_pop_ret")
    a.emit(b"\x33\xc9")                          # ecx = 0
    a.label("cancel_loop")
    a.emit(b"\xc7\x04\x8d" + struct.pack("<I", G_RALLY_EXP) + b"\x00\x00\x00\x00")
    a.emit(b"\x41\x83\xf9\x40")
    a.jcc(0x8c, "cancel_loop")
    a.jmp("hook1_pop_ret")

    # Sender is human! Save g_callPos, g_callTeam, compute g_expireTick
    a.label("hook1_do_dispatch")
    a.emit(b"\x8b\x44\x24\x18")                  # team
    a.emit(b"\xa3" + struct.pack("<I", G_CALL_TEAM))
    a.emit(b"\x8b\x4c\x24\x20")                  # pos* ([esp + 16 + 16] = [esp+0x20])
    a.emit(b"\x85\xc9")
    a.jcc(0x84, "hook1_pop_ret")
    a.emit(b"\x8b\x01\xa3" + struct.pack("<I", G_CALL_POS))     # x
    a.emit(b"\x8b\x41\x04\xa3" + struct.pack("<I", G_CALL_POS+4)) # y
    a.emit(b"\x8b\x41\x08\xa3" + struct.pack("<I", G_CALL_POS+8)) # z
    a.emit(b"\xff\x15" + struct.pack("<I", GET_TICK_COUNT_IAT))
    a.emit(b"\x03\xc5")                          # add eax, ebp
    a.emit(b"\xa3" + struct.pack("<I", G_EXP_TICK))

    # Init 4 candidate slots with HUGE dist (0x7f7fffff)
    a.emit(b"\x33\xc9")
    a.label("init_cand_loop")
    a.emit(b"\xc7\x04\x8d" + struct.pack("<I", G_CAND_DIST) + b"\xff\xff\x7f\x7f")
    a.emit(b"\xc7\x04\x8d" + struct.pack("<I", G_CAND_BOTID) + b"\xff\xff\xff\xff")
    a.emit(b"\x41\x83\xf9\x04")
    a.jcc(0x8c, "init_cand_loop")

    # Loop bots in BotManager (esi = BotManager*, ebx = count)
    a.emit(b"\x33\xff")                          # edi = 0
    a.label("cand_bot_loop")
    a.emit(b"\x8b\x06\x57\x8b\xce\xff\x50\x14")  # call getBot(edi)
    a.emit(b"\x85\xc0")
    a.jcc(0x84, "cand_next")
    a.emit(b"\x8b\xe8")                          # ebp = Bot*
    # Check alive
    a.emit(b"\x8b\x55\x00\x8b\xcd\xff\x92\xb8\x00\x00\x00") # call bot->isAlive()
    a.emit(b"\x84\xc0")
    a.jcc(0x84, "cand_next")
    # Check team
    a.emit(b"\x8b\x55\x00\x8b\xcd\xff\x92\xd4\x00\x00\x00") # call bot->getTeam()
    a.emit(b"\x3b\x05" + struct.pack("<I", G_CALL_TEAM))
    a.jcc(0x85, "cand_next")
    # Check BotState* (vehicleType & pos)
    a.emit(b"\x8b\x55\x00\x8b\xcd\xff\x52\x5c")  # call bot->getState()
    a.emit(b"\x85\xc0")
    a.jcc(0x84, "cand_next")
    a.emit(b"\x8b\x48\x10")                      # ecx = vehicleType
    # Allow only ground/infantry: Tank(0), Infantery(3), Car(5), UnarmedTank(6), AmphibiousCar(16) -> mask 0x10069
    a.emit(b"\x83\xf9\x12")                      # cmp ecx, 18
    a.jcc(0x83, "cand_next")                     # jae cand_next
    a.emit(b"\xba\x01\x00\x00\x00\xd3\xe2")      # mov edx, 1; shl edx, cl
    a.emit(b"\xf7\xc2\x69\x00\x01\x00")          # test edx, 0x10069
    a.jcc(0x84, "cand_next")                     # jz cand_next

    # Compute 2D dist_sq to g_callPos
    a.emit(b"\xd9\x40\x20\xd8\x25" + struct.pack("<I", G_CALL_POS) + b"\xd8\xc8")
    a.emit(b"\xd9\x40\x28\xd8\x25" + struct.pack("<I", G_CALL_POS+8) + b"\xd8\xc8")
    a.emit(b"\xde\xc1")                          # st(0) = dist_sq
    a.emit(b"\x51")                              # push dummy slot for dist_sq
    a.emit(b"\xd9\x1c\x24")                      # fstp dword ptr [esp]
    a.emit(b"\xd9\x04\x24")                      # fld [esp]
    a.emit(b"\xd8\x1d" + struct.pack("<I", G_RANGE_SQ)) # fcomp [G_RANGE_SQ]
    a.emit(b"\xdf\xe0\xf6\xc4\x41")              # <= range_sq?
    a.jcc(0x84, "cand_pop_dist_next")            # jz (> range_sq)

    # Get bot_id and player_id
    a.emit(b"\x8b\x55\x00\x8b\xcd\xff\x92\xdc\x00\x00\x00") # bot_id
    a.emit(b"\x83\xf8\x40")
    a.jcc(0x83, "cand_pop_dist_next")
    a.emit(b"\x50")                              # push bot_id
    a.emit(b"\x8b\x55\x00\x8b\xcd\xff\x92\xa8\x00\x00\x00") # player_id
    a.emit(b"\x5a")                              # pop edx (bot_id)
    a.emit(b"\x59")                              # pop ecx (dist_sq)
    # Insert (dist_sq=ecx, bot_id=edx, player_id=eax) into sorted g_cand arrays [0..g_maxCand-1]
    a.emit(b"\x50\x53")                          # save player_id, count
    a.emit(b"\x33\xdb")                          # idx = 0
    a.label("ins_loop")
    a.emit(b"\x3b\x1d" + struct.pack("<I", G_MAX_CAND))
    a.jcc(0x8d, "ins_done")
    # Compare float dist_sq (ecx) < g_candDist[idx] (both positive IEEE floats -> uint32 cmp works!)
    a.emit(b"\x3b\x0c\x9d" + struct.pack("<I", G_CAND_DIST))
    a.jcc(0x83, "ins_next")                      # jae ins_next
    # Shift down from g_maxCand-1 to idx+1 (swap-push down!)
    a.emit(b"\x87\x0c\x9d" + struct.pack("<I", G_CAND_DIST))
    a.emit(b"\x87\x14\x9d" + struct.pack("<I", G_CAND_BOTID))
    a.emit(b"\x8b\x6c\x24\x04")                  # ebp_tmp = player_id at [esp+4]
    a.emit(b"\x87\x2c\x9d" + struct.pack("<I", G_CAND_PLRID))
    a.emit(b"\x89\x6c\x24\x04")                  # store shifted-out player_id back
    a.label("ins_next")
    a.emit(b"\x43")                              # inc idx
    a.jmp("ins_loop")
    a.label("ins_done")
    a.emit(b"\x5b\x58")                          # restore count(ebx), discard player_id
    a.jmp("cand_next")

    a.label("cand_pop_dist_next")
    a.emit(b"\x59")                              # pop dist_sq
    a.label("cand_next")
    a.emit(b"\x47\x3b\xfb")
    a.jcc(0x8c, "cand_bot_loop")

    # Apply g_expireTick to all valid chosen candidates [0..g_maxCand-1]
    a.emit(b"\x33\xc9")
    a.emit(b"\x8b\x15" + struct.pack("<I", G_EXP_TICK))
    a.label("apply_cand_loop")
    a.emit(b"\x3b\x0d" + struct.pack("<I", G_MAX_CAND))
    a.jcc(0x8d, "send_roger")
    a.emit(b"\x8b\x04\x8d" + struct.pack("<I", G_CAND_BOTID))
    a.emit(b"\x83\xf8\x40")
    a.jcc(0x83, "apply_cand_next")
    a.emit(b"\x89\x14\x85" + struct.pack("<I", G_RALLY_EXP))
    a.label("apply_cand_next")
    a.emit(b"\x41")
    a.jmp("apply_cand_loop")

    # Closest candidate (index 0) replies "Roger that!" (0x1f) if valid
    a.label("send_roger")
    a.emit(b"\x83\x3d" + struct.pack("<I", G_CAND_BOTID) + b"\x40")
    a.jcc(0x83, "hook1_pop_ret")
    a.emit(b"\x8b\x0d" + struct.pack("<I", G_RADIO_MGR))
    a.emit(b"\x85\xc9")
    a.jcc(0x84, "hook1_pop_ret")
    a.emit(b"\xc7\x05" + struct.pack("<I", G_IN_REPLY) + struct.pack("<I", 1))
    a.emit(b"\x6a\x1f")                          # RMLocalRoger (0x1f)
    a.emit(b"\x6a\x00")                          # param2 = 0
    a.emit(b"\xff\x35" + struct.pack("<I", G_CAND_PLRID)) # bot player_id
    a.call_abs(RADIO_MGR_HANDLE)                 # call RadioManager::handleMessage (stdcall ret 0x0c)
    a.emit(b"\xc7\x05" + struct.pack("<I", G_IN_REPLY) + struct.pack("<I", 0))

    a.label("hook1_pop_ret")
    a.emit(b"\x5d\x5f\x5e\x5b")                  # pop ebp, edi, esi, ebx
    a.label("hook1_ret")
    a.emit(b"\xc2\x18\x00")                      # ret 0x18 (matching 0x71f1e0!)

    # ---------------------------------------------------------
    # Hook 2: BBMoveTo::getUrgency at 0x754abe (18 bytes -> 5-byte jmp + 13 nops)
    # Original at 0x754abe:
    #   8b 06           mov eax, [esi]
    #   8b ce           mov ecx, esi
    #   d8 4c 24 18     fmul dword ptr [esp+0x18]
    #   d9 5c 24 18     fstp dword ptr [esp+0x18]
    #   ff 90 cc 000000 call [eax+0xcc]
    # Total = 18 bytes! We replace 0x754abe with jmp hook_bbmoveto + 13 nops.
    # ---------------------------------------------------------
    a.label("hook_bbmoveto")
    a.emit(b"\xd8\x4c\x24\x18")                  # fmul dword ptr [esp+0x18]
    a.emit(b"\xd9\x5c\x24\x18")                  # fstp dword ptr [esp+0x18]
    a.call("fn_check_rally")
    a.emit(b"\x84\xc0")                          # test al, al
    a.jcc(0x84, "bbmoveto_orig")                 # jz orig
    # Active rally: return max([esp+0x18], 2.5f) directly to BBMoveTo epilogue!
    a.emit(b"\xd9\x44\x24\x18")                  # fld dword ptr [esp+0x18]
    a.emit(b"\xd8\x1d")
    a.fixups.append((len(a.code), "CONST_2_5F", "abs32")); a.dd(0)
    a.emit(b"\xdf\xe0\xf6\xc4\x41")              # <= 2.5?
    a.jcc(0x84, "bbmoveto_use_orig_val")         # jz (> 2.5)
    a.emit(b"\xd9\x05")
    a.fixups.append((len(a.code), "CONST_2_5F", "abs32")); a.dd(0)
    a.jmp("bbmoveto_ret_st0")
    a.label("bbmoveto_use_orig_val")
    a.emit(b"\xd9\x44\x24\x18")                  # fld [esp+0x18]
    a.label("bbmoveto_ret_st0")
    a.emit(b"\x5f\x5e\x5b\x59\xc2\x0c\x00")      # pop edi, esi, ebx, ecx; ret 0x0c

    a.label("bbmoveto_orig")
    a.emit(b"\x8b\x06\x8b\xce\xff\x90\xcc\x00\x00\x00")
    a.jmp_abs(0x754ad0)

    # ---------------------------------------------------------
    # Hook 3a: BBPGotoWaypointInfantery
    # 3a-1 at 0x754ed5 (18 bytes: 8b16 8bce ff523c 8a4804 84c9 0f84 6a060000)
    # ---------------------------------------------------------
    a.label("hook_inf_skip_order")
    a.call("fn_check_rally")
    a.emit(b"\x84\xc0")
    a.jcc(0x84, "inf_skip_orig")
    a.jmp_abs(0x754f08)                          # jump straight to BotState->vtable+0x18 == 1!
    a.label("inf_skip_orig")
    a.emit(b"\x8b\x16\x8b\xce\xff\x52\x3c\x8a\x48\x04\x84\xc9")
    a.jcc(0x84, "inf_fail_6a06")
    a.jmp_abs(0x754ee7)
    a.label("inf_fail_6a06")
    a.jmp_abs(0x755551)                          # 0x754ee7 + 0x66a = 0x755551

    # Shared Order->getType & Order->getPos hooks
    a.label("hook_order_type")
    a.call("fn_check_rally")
    a.emit(b"\x84\xc0")
    a.jcc8(0x74, "order_type_orig")
    a.emit(b"\xb8\x01\x00\x00\x00\xc3")
    a.label("order_type_orig")
    a.emit(b"\x8b\x07\x8b\xcf\xff\x60\x0c")

    a.label("hook_order_pos")
    a.call("fn_check_rally")
    a.emit(b"\x84\xc0")
    a.jcc8(0x74, "order_pos_orig")
    a.emit(b"\x8b\x4c\x24\x04")
    a.emit(b"\xa1" + struct.pack("<I", G_CALL_POS) + b"\x89\x01")
    a.emit(b"\xa1" + struct.pack("<I", G_CALL_POS+4) + b"\x89\x41\x04")
    a.emit(b"\xa1" + struct.pack("<I", G_CALL_POS+8) + b"\x89\x41\x08")
    a.emit(b"\xb0\x01\xc2\x04\x00")
    a.label("order_pos_orig")
    a.emit(b"\xff\x74\x24\x04")                  # push outVec3*
    a.emit(b"\x8b\x07\x8b\xcf\xff\x50\x08")      # Order->getPos(outVec3*)
    a.emit(b"\xc2\x04\x00")

    # ---------------------------------------------------------
    # Hook 3b: BBPGotoWaypoint2d
    # 3b-1 at 0x756d90 (18 bytes)
    # ---------------------------------------------------------
    a.label("hook_2d_skip_order")
    a.call("fn_check_rally")
    a.emit(b"\x84\xc0")
    a.jcc8(0x74, "d2_skip_orig")
    a.jmp_abs(0x756dc3)
    a.label("d2_skip_orig")
    a.emit(b"\x8b\x16\x8b\xce\xff\x52\x3c\x8a\x48\x04\x84\xc9")
    a.jcc8(0x74, "d2_fail_1108")
    a.jmp_abs(0x756da2)
    a.label("d2_fail_1108")
    a.jmp_abs(0x7575b3)

    cave_bytes = a.finalize()
    print(f"Code cave size: {len(cave_bytes)} / {0x8c3000 - 0x8c2b40} bytes")
    assert len(cave_bytes) <= (0x8c3000 - 0x8c2b40), "Cave overflow!"

    # Write cave into .text padding
    buf[va_to_raw(0x8c2b40):va_to_raw(0x8c2b40)+len(cave_bytes)] = cave_bytes

    def patch_bytes(va: int, data: bytes):
        r = va_to_raw(va)
        buf[r:r+len(data)] = data

    def make_jmp(from_va: int, to_va: int, total_len: int) -> bytes:
        assert total_len >= 5
        rel = to_va - (from_va + 5)
        return b"\xe9" + struct.pack("<i", rel) + b"\x90" * (total_len - 5)

    def make_call(from_va: int, to_va: int, total_len: int) -> bytes:
        assert total_len >= 5
        rel = to_va - (from_va + 5)
        return b"\xe8" + struct.pack("<i", rel) + b"\x90" * (total_len - 5)

    # 1. Patch 70.0f -> 250.0f
    patch_bytes(0x8d8438, struct.pack("<f", 250.0))

    # 2. Patch Hook 1 at 0x48a66e (5 bytes)
    patch_bytes(0x48a66e, make_call(0x48a66e, a.labels["hook_radio_dispatch"], 5))

    # 3. Patch Hook 2 at 0x754abe (18 bytes)
    patch_bytes(0x754abe, make_jmp(0x754abe, a.labels["hook_bbmoveto"], 18))

    # 4. Patch Hook 3a (BBPGotoWaypointInfantery)
    patch_bytes(0x754ed5, make_jmp(0x754ed5, a.labels["hook_inf_skip_order"], 18))
    patch_bytes(0x754f6c, b"\xd9\x5c\x24\x50" + make_call(0x754f70, a.labels["hook_order_type"], 7))
    # At 0x755160 (28 bytes): keep [esp+30]=0, [esp+34]=0, then lea ecx, [esp+20]; push ecx; call hook_order_pos; 2 nops
    patch_bytes(0x755160,
        b"\xc7\x44\x24\x30\x00\x00\x00\x00\xc7\x44\x24\x34\x00\x00\x00\x00"
        + b"\x8d\x4c\x24\x20\x51"
        + make_call(0x755160 + 21, a.labels["hook_order_pos"], 7)
    )

    # 5. Patch Hook 3b (BBPGotoWaypoint2d)
    patch_bytes(0x756d90, make_jmp(0x756d90, a.labels["hook_2d_skip_order"], 18))
    patch_bytes(0x756e1e, b"\xd9\x5c\x24\x14" + make_call(0x756e22, a.labels["hook_order_type"], 7))
    patch_bytes(0x7570f2,
        b"\xc7\x44\x24\x28\x00\x00\x00\x00\xc7\x44\x24\x2c\x00\x00\x00\x00"
        + b"\x8d\x44\x24\x38\x50"
        + make_call(0x7570f2 + 21, a.labels["hook_order_pos"], 7)
    )

    # ---------------------------------------------------------
    # 6. Add .patch PE section (VA 0xa96000, size 0x2000, RWX):
    #    - 0xa96000..0xa96fff: Hook 4 (wreck freeze & body ground-lock) + Hook 6A/6B (AI wreck jump)
    #    - 0xa97000..0xa97fff: Runtime BSS state (G_WRECKS[64], G_JUMP_CD[64], G_VAULT_*)
    # ---------------------------------------------------------
    pe_off = struct.unpack_from("<I", buf, 0x3c)[0]
    nsec = struct.unpack_from("<H", buf, pe_off + 6)[0]
    opt_sz = struct.unpack_from("<H", buf, pe_off + 20)[0]
    sec_off = pe_off + 24 + opt_sz
    assert nsec == 5, f"Unexpected section count {nsec}"

    PATCH_RVA = 0x696000
    PATCH_VA = 0x400000 + PATCH_RVA
    PATCH_RAW_SIZE = 0x2000
    # Pad file to 0x1000 alignment if needed
    if len(buf) % 0x1000 != 0:
        buf.extend(b"\x00" * (0x1000 - (len(buf) % 0x1000)))
    PATCH_RAW_OFF = len(buf)

    # Update NumberOfSections = 6, SizeOfImage = PATCH_RVA + 0x2000, and enable IMAGE_FILE_LARGE_ADDRESS_AWARE (0x0020 -> 4GB RAM)
    struct.pack_into("<H", buf, pe_off + 6, 6)
    chars = struct.unpack_from("<H", buf, pe_off + 22)[0]
    struct.pack_into("<H", buf, pe_off + 22, chars | 0x0020)
    struct.pack_into("<I", buf, pe_off + 24 + 56, PATCH_RVA + PATCH_RAW_SIZE)
    # Write 6th section header (.patch, RWX so 0xa97000..0xa97fff serves as zeroed state)
    sec_hdr = struct.pack(
        "<8sIIIIIIHHI",
        b".patch\x00\x00",
        PATCH_RAW_SIZE,  # VirtualSize (0x2000)
        PATCH_RVA,       # VirtualAddress (0x696000 -> VA 0xa96000)
        PATCH_RAW_SIZE,  # SizeOfRawData (0x2000)
        PATCH_RAW_OFF,   # PointerToRawData
        0, 0, 0, 0,
        0xE0000060       # IMAGE_SCN_CNT_CODE | INITIALIZED_DATA | MEM_EXECUTE | MEM_READ | MEM_WRITE
    )
    new_hdr_off = sec_off + 5 * 40
    assert buf[new_hdr_off:new_hdr_off+40] == b"\x00" * 40, "Section header slot not empty!"
    buf[new_hdr_off:new_hdr_off+40] = sec_hdr

    # Read-only float constants in .patch + 0x00..0x5f (24 deduplicated floats = 0x60 bytes)
    C_0_0      = PATCH_VA + 0x00
    C_0_0625   = PATCH_VA + 0x04
    C_0_08     = PATCH_VA + 0x08
    C_0_1      = PATCH_VA + 0x0c
    C_0_15     = PATCH_VA + 0x10
    C_0_25     = PATCH_VA + 0x14
    C_0_35     = PATCH_VA + 0x18
    C_0_40     = PATCH_VA + 0x1c
    C_0_8333   = PATCH_VA + 0x20
    C_0_88     = PATCH_VA + 0x24
    C_1_0      = PATCH_VA + 0x28
    C_1_2      = PATCH_VA + 0x2c
    C_1_25     = PATCH_VA + 0x30
    C_1_5      = PATCH_VA + 0x34
    C_2_2      = PATCH_VA + 0x38
    C_2_25     = PATCH_VA + 0x3c
    C_3_0      = PATCH_VA + 0x40
    C_4_0      = PATCH_VA + 0x44
    C_4_2      = PATCH_VA + 0x48
    C_9_2      = PATCH_VA + 0x4c
    C_12_0     = PATCH_VA + 0x50
    C_25_0     = PATCH_VA + 0x54
    C_500_0    = PATCH_VA + 0x58
    C_NEG_1_25 = PATCH_VA + 0x5c

    # Runtime state table in .patch + 0x1000..0x1fff (VA 0xa97000..0xa97fff, zero-initialized)
    PATCH_DATA_VA  = PATCH_VA + 0x1000
    G_WRECKS       = PATCH_DATA_VA + 0x000  # 64 slots * 24B = 0x600 {objPtr, x, y, z, lastTick, lastPushTick}
    G_WRECKS_END   = G_WRECKS + 64 * 24
    G_VAULT_ACTIVE = PATCH_DATA_VA + 0x600  # uint32 (1 if current jump is an AI wreck vault)
    G_VAULT_FX     = PATCH_DATA_VA + 0x604  # float forward X
    G_VAULT_FZ     = PATCH_DATA_VA + 0x608  # float forward Z
    G_JUMP_CD      = PATCH_DATA_VA + 0x610  # 64 slots * 8B = 0x200 {soldierPtr, lastJumpTick}
    G_JUMP_CD_END  = G_JUMP_CD + 64 * 8

    p = Asm(PATCH_VA)
    p.emit(struct.pack(
        "<24f",
        0.0, 0.0625, 0.08, 0.1, 0.15, 0.25,
        0.35, 0.40, 1.0 / 1.2, 0.88, 1.0, 1.2,
        1.25, 1.5, 2.2, 2.25, 3.0, 4.0,
        4.2, 9.2, 12.0, 25.0, 500.0, -1.25,
    ))  # 96 bytes = 0x60 bytes -> code aligned to +0x60

    # ---------------------------------------------------------
    # Hook 4 at 0x536671 (Armor::update):
    #   - Dead Soldiers (template->getClassID() == [0x8dcd10]):
    #       Grounded dead soldiers in BF1942 sit at vy = -0.982 m/s, vx = vz = 0.
    #       A body launched by an explosion passes briefly through vy ~ 0 at the apex of its arc,
    #       so we NEVER freeze on a single frame! Instead we require:
    #         1. elapsed >= 1.0s
    #         2. horizontal speed^2 (vx^2 + vz^2) <= 0.25 (<= 0.5 m/s)
    #         3. -1.25 <= vy <= 0.0 (not rising, not falling fast)
    #         4. ALL of the above held for 20 CONSECUTIVE ticks (~0.67s) counted in unused [esi+0x107]!
    #            (Under g=-9.82 m/s^2, free-fall crosses [-1.25, 0.0] in 0.127s = ~4 ticks, so freezing
    #            in mid-air at an explosion apex is physically impossible!)
    #       Once confirmed grounded for 20 consecutive ticks:
    #         1. Lock MobilePhysics (clearVel + setFrozen(1) + sleepTimer=0) and PhysicsNode+0xb8 |= 1
    #            so the corpse stays anchored to the floor like a rock.
    #         2. Clear OBJECT_FLAG_COLLISION (0x200) via Object::setFlags(0, 0x200) so players walk
    #            smoothly over/through it and vehicles drive right through without pushing it.
    #   - Dead Vehicles (template->getClassID() != [0x8dcd10]):
    #       Wait until elapsed >= 3.0s AND v^2 <= 4.0 (or 12.0s failsafe).
    #       Freeze MobilePhysics + PhysicsNode to stop tank wreck shaking (keep collision 0x200 solid!).
    # ---------------------------------------------------------
    p.label("hook_wreck_stabilize")
    p.emit(b"\x51\x52")                                      # push ecx; push edx
    p.emit(b"\x80\xbe\x05\x01\x00\x00\x00")                  # cmp byte ptr [esi+0x105], 0 (isDestroyed?)
    p.jcc(0x84, "ws_done")                                   # je ws_done

    # Check if esi is a Soldier: template = [esi+0x4c], template->getClassID() == [0x8dcd10]
    p.emit(b"\x8b\x4e\x4c")                                  # mov ecx, [esi+0x4c]
    p.emit(b"\x85\xc9")                                      # test ecx, ecx
    p.jcc(0x84, "ws_vehicle")                                # jz ws_vehicle
    p.emit(b"\x8b\x01\xff\x50\x0c")                          # mov eax, [ecx]; call [eax+0xc] (getClassID)
    p.emit(b"\x3b\x05" + struct.pack("<I", 0x8dcd10))        # cmp eax, [0x8dcd10] (SoldierTemplate)
    p.jcc(0x85, "ws_vehicle")                                # jne ws_vehicle

    # --- DEAD SOLDIER PATH ---
    p.label("ws_soldier")
    p.emit(b"\x8b\x4e\x60")                                  # mov ecx, [esi+0x60] (MobilePhysics*)
    p.emit(b"\x85\xc9")                                      # test ecx, ecx
    p.jcc(0x84, "ws_sol_nocoll")                             # jz ws_sol_nocoll
    p.emit(b"\x81\x39" + struct.pack("<I", 0x8f7218))        # cmp dword ptr [ecx], 0x8f7218
    p.jcc(0x85, "ws_sol_nocoll")                             # jne ws_sol_nocoll
    p.emit(b"\x80\xb9\x90\x00\x00\x00\x00")                  # cmp byte ptr [ecx+0x90], 0 (already frozen?)
    p.jcc(0x85, "ws_sol_nocoll")                             # jne ws_sol_nocoll

    # 1. elapsed = [ebx+0x158] - [esi+0x114] > 1.0s?
    p.emit(b"\xd9\x83\x58\x01\x00\x00")                      # fld dword ptr [ebx+0x158]
    p.emit(b"\xd8\xa6\x14\x01\x00\x00")                      # fsub dword ptr [esi+0x114]
    p.emit(b"\xd8\x1d" + struct.pack("<I", C_1_0))           # fcomp dword ptr [C_1_0] (pops elapsed)
    p.emit(b"\xdf\xe0\xf6\xc4\x41")                          # fnstsw ax; test ah, 0x41 (<= 1.0f?)
    p.jcc(0x85, "ws_done")                                   # jne ws_done

    # 2. Horizontal speed^2 = vx^2 + vz^2 <= 0.25f (<= 0.5 m/s)?
    p.emit(b"\xd9\x41\x10\xd8\xc8")                          # fld [ecx+0x10] (vx); fmul st(0), st(0)
    p.emit(b"\xd9\x41\x18\xd8\xc8\xde\xc1")                  # fld [ecx+0x18] (vz); fmul st(0), st(0); faddp
    p.emit(b"\xd8\x1d" + struct.pack("<I", C_0_25))          # fcomp dword ptr [C_0_25] (pops vh^2)
    p.emit(b"\xdf\xe0\xf6\xc4\x41")                          # fnstsw ax; test ah, 0x41 (> 0.25f -> ZF=1)
    p.jcc(0x84, "ws_sol_reset_cnt")                          # je ws_sol_reset_cnt (flying/sliding horizontally!)

    # 3. Vertical velocity -1.25f <= vy <= 0.0f? (Not rising, not falling fast!)
    p.emit(b"\xd9\x41\x14")                                  # fld [ecx+0x14] (vy)
    p.emit(b"\xd9\xe4")                                      # ftst (compare vy vs 0.0)
    p.emit(b"\xdf\xe0\xf6\xc4\x41")                          # fnstsw ax; test ah, 0x41 (vy > 0.0 -> ZF=1)
    p.jcc(0x84, "ws_sol_pop1_reset")                         # je ws_sol_pop1_reset (still rising upward!)
    p.emit(b"\xd8\x1d" + struct.pack("<I", C_NEG_1_25))      # fcomp dword ptr [C_NEG_1_25] (pops vy)
    p.emit(b"\xdf\xe0\xf6\xc4\x01")                          # fnstsw ax; test ah, 0x01 (vy < -1.25f -> C0=1 -> ZF=0)
    p.jcc(0x85, "ws_sol_reset_cnt")                          # jne ws_sol_reset_cnt (still falling fast!)

    # 4. Require 20 consecutive grounded ticks (~0.67s) in [esi+0x107]
    p.emit(b"\xfe\x86\x07\x01\x00\x00")                      # inc byte ptr [esi+0x107]
    p.emit(b"\x80\xbe\x07\x01\x00\x00\x14")                  # cmp byte ptr [esi+0x107], 20
    p.jcc(0x82, "ws_done")                                   # jb ws_done

    # Lock dead soldier physics like a rock on the ground/floor
    p.label("ws_sol_lock")
    p.emit(b"\x51")                                          # push ecx
    p.emit(b"\x8b\x01\xff\x90\xc8\x00\x00\x00")              # clearVel()
    p.emit(b"\x8b\x0c\x24")                                  # mov ecx, [esp]
    p.emit(b"\x8b\x01\x6a\x01\xff\x90\xb8\x00\x00\x00")      # setFrozen(1)
    p.emit(b"\x59")                                          # pop ecx
    p.emit(b"\xc7\x81\x94\x00\x00\x00\x00\x00\x00\x00")      # sleepTimer = 0
    p.emit(b"\x8b\x4e\x64\x85\xc9")                          # mov ecx, [esi+0x64]; test ecx, ecx
    p.jcc(0x84, "ws_sol_nocoll")
    p.emit(b"\x81\x39" + struct.pack("<I", 0x8fd770))        # cmp dword ptr [ecx], 0x8fd770
    p.jcc(0x85, "ws_sol_nocoll")
    p.emit(b"\x83\x89\xb8\x00\x00\x00\x01")                  # or dword ptr [ecx+0xb8], 1

    # Clear OBJECT_FLAG_COLLISION (0x200) on dead soldier so players/AI/vehicles pass right through/over it!
    p.label("ws_sol_nocoll")
    p.emit(b"\xf7\x46\x04\x00\x02\x00\x00")                  # test dword ptr [esi+4], 0x200
    p.jcc(0x84, "ws_done")                                   # jz ws_done (already cleared)
    p.emit(b"\x8b\x06\x68\x00\x02\x00\x00\x6a\x00\x8b\xce\xff\x50\x28")  # Object::setFlags(0, 0x200)
    p.jmp("ws_done")

    p.label("ws_sol_pop1_reset")
    p.emit(b"\xdd\xd8")                                      # fstp st(0)
    p.label("ws_sol_reset_cnt")
    p.emit(b"\xc6\x86\x07\x01\x00\x00\x00")                  # mov byte ptr [esi+0x107], 0
    p.jmp("ws_done")

    # --- DEAD VEHICLE PATH ---
    # [esi+0x107] == 1 marks a wreck that was hit by a live vehicle (Hook 7).
    # When [esi+0x107] != 0 and remainingTTL <= 0.25s, evict from G_WRECKS and clear collision (0x200)
    # without re-registering or re-freezing, then continue through ws_pushed to fade cleanly to 0.0s.
    p.label("ws_vehicle")
    p.emit(b"\x80\xbe\x07\x01\x00\x00\x00")                  # cmp byte ptr [esi+0x107], 0
    p.jcc8(0x74, "ws_veh_register")                          # jz ws_veh_register
    p.emit(b"\xd9\x86\x14\x01\x00\x00")                      # fld dword ptr [esi+0x114] (remainingTTL)
    p.emit(b"\xd8\x1d" + struct.pack("<I", C_0_25))          # fcomp [C_0_25]
    p.emit(b"\xdf\xe0\xf6\xc4\x41")                          # > 0.25 -> ZF=1
    p.jcc8(0x74, "ws_veh_register")                          # jz ws_veh_register

    p.emit(b"\xb8" + struct.pack("<I", G_WRECKS))            # mov eax, G_WRECKS
    p.label("ws_vanish_slot_loop")
    p.emit(b"\x39\x30")                                      # cmp [eax], esi
    p.jcc8(0x75, "ws_vanish_slot_next")
    p.emit(b"\xc7\x00\x00\x00\x00\x00")                      # mov dword ptr [eax], 0
    p.emit(b"\xc7\x40\x14\x00\x00\x00\x00")                  # mov dword ptr [eax+0x14], 0
    p.jmp8("ws_vanish_nocoll")
    p.label("ws_vanish_slot_next")
    p.emit(b"\x83\xc0\x18")                                  # add eax, 24
    p.emit(b"\x3d" + struct.pack("<I", G_WRECKS_END))        # cmp eax, G_WRECKS_END
    p.jcc8(0x72, "ws_vanish_slot_loop")

    p.label("ws_vanish_nocoll")
    p.emit(b"\xf7\x46\x04\x00\x02\x00\x00")                  # test dword ptr [esi+4], 0x200
    p.jcc(0x84, "ws_veh_check_phys")                         # jz ws_veh_check_phys
    p.emit(b"\x8b\x06\x68\x00\x02\x00\x00\x6a\x00\x8b\xce\xff\x50\x28")  # Object::setFlags(0, 0x200)
    p.jmp("ws_veh_check_phys")

    # Register/refresh active destroyed vehicle world position in G_WRECKS[0..63]
    # so AI soldiers know to vault/jump over it and Hook 7 can rate-limit nudges.
    p.label("ws_veh_register")
    p.emit(b"\x50\x51\x52")                                  # push eax; push ecx; push edx
    p.emit(b"\x8b\x16\x8b\xce\xff\x52\x3c")                  # mov edx, [esi]; mov ecx, esi; call [edx+0x3c] (getAbsXform)
    p.emit(b"\x85\xc0")                                      # test eax, eax
    p.jcc(0x84, "ws_veh_reg_pop3")                           # jz ws_veh_reg_pop3
    p.emit(b"\x53\x57")                                      # push ebx; push edi
    p.emit(b"\x8b\xf8")                                      # mov edi, eax (Matrix4*)
    p.emit(b"\xff\x15" + struct.pack("<I", GET_TICK_COUNT_IAT))  # eax = GetTickCount()
    p.emit(b"\x33\xc9")                                      # xor ecx, ecx (best fallback slot)
    p.emit(b"\xbb" + struct.pack("<I", G_WRECKS))            # mov ebx, G_WRECKS

    p.label("ws_veh_reg_loop")
    p.emit(b"\x39\x33")                                      # cmp [ebx], esi
    p.jcc8(0x74, "ws_veh_reg_store_keep")                    # je ws_veh_reg_store_keep (preserve lastPushTick)
    p.emit(b"\x85\xc9")                                      # test ecx, ecx
    p.jcc8(0x75, "ws_veh_reg_next")                          # jnz ws_veh_reg_next
    p.emit(b"\x83\x3b\x00")                                  # cmp dword ptr [ebx], 0
    p.jcc8(0x74, "ws_veh_reg_fb")                            # je ws_veh_reg_fb
    p.emit(b"\x8b\xd0\x2b\x53\x10")                          # mov edx, eax; sub edx, [ebx+0x10]
    p.emit(b"\x81\xfa\xe8\x03\x00\x00")                      # cmp edx, 1000
    p.jcc8(0x76, "ws_veh_reg_next")                          # jbe ws_veh_reg_next
    p.label("ws_veh_reg_fb")
    p.emit(b"\x8b\xcb")                                      # mov ecx, ebx
    p.label("ws_veh_reg_next")
    p.emit(b"\x83\xc3\x18")                                  # add ebx, 24
    p.emit(b"\x81\xfb" + struct.pack("<I", G_WRECKS_END))    # cmp ebx, G_WRECKS_END
    p.jcc8(0x72, "ws_veh_reg_loop")                          # jb ws_veh_reg_loop
    p.emit(b"\x85\xc9")                                      # test ecx, ecx
    p.jcc8(0x74, "ws_veh_reg_pop5")                          # jz ws_veh_reg_pop5
    p.emit(b"\x8b\xd9")                                      # mov ebx, ecx
    p.emit(b"\xc7\x43\x14\x00\x00\x00\x00")                  # mov dword ptr [ebx+0x14], 0 (clear lastPushTick on new/stale slot)

    p.label("ws_veh_reg_store_keep")
    p.emit(b"\x89\x33")                                      # mov [ebx], esi
    p.emit(b"\x8b\x57\x30\x89\x53\x04")                      # x = [edi+0x30] -> [ebx+0x04]
    p.emit(b"\x8b\x57\x34\x89\x53\x08")                      # y = [edi+0x34] -> [ebx+0x08]
    p.emit(b"\x8b\x57\x38\x89\x53\x0c")                      # z = [edi+0x38] -> [ebx+0x0c]
    p.emit(b"\x89\x43\x10")                                  # lastTick = eax -> [ebx+0x10]

    p.label("ws_veh_reg_pop5")
    p.emit(b"\x5f\x5b")                                      # pop edi; pop ebx
    p.label("ws_veh_reg_pop3")
    p.emit(b"\x5a\x59\x58")                                  # pop edx; pop ecx; pop eax

    p.label("ws_veh_check_phys")
    p.emit(b"\x8b\x4e\x60")                                  # mov ecx, [esi+0x60] (MobilePhysics*)
    p.emit(b"\x85\xc9")                                      # test ecx, ecx
    p.jcc(0x84, "ws_done")                                   # jz ws_done
    p.emit(b"\x81\x39" + struct.pack("<I", 0x8f7218))        # cmp dword ptr [ecx], 0x8f7218
    p.jcc(0x85, "ws_done")                                   # jne ws_done

    # Check hit-wreck state [esi+0x107] BEFORE frozen early-out so hit wrecks always glide slowly & fade
    p.emit(b"\x80\xbe\x07\x01\x00\x00\x00")                  # cmp byte ptr [esi+0x107], 0
    p.jcc(0x85, "ws_pushed")                                 # jnz ws_pushed
    p.emit(b"\x80\xb9\x90\x00\x00\x00\x00")                  # cmp byte ptr [ecx+0x90], 0 (already frozen?)
    p.jcc(0x85, "ws_done")                                   # jne ws_done
    p.jmp("ws_normal_elapsed")

    # Hit wreck path: keep unfrozen, apply heavy 0.88x drag, clamp vy <= 0.40 & vh <= 1.50 m/s,
    # and run native alpha fade when remainingTTL < 1.2s.
    p.label("ws_pushed")
    p.emit(b"\x80\xb9\x90\x00\x00\x00\x00")                  # cmp byte ptr [ecx+0x90], 0
    p.jcc8(0x74, "ws_pushed_unfrozen")
    p.emit(b"\x51\x8b\x01\x6a\x00\xff\x90\xb8\x00\x00\x00\x59")  # push ecx; setFrozen(0); pop ecx
    p.label("ws_pushed_unfrozen")
    p.emit(b"\xd9\x41\x10\xd8\x0d" + struct.pack("<I", C_0_88) + b"\xd9\x59\x10")  # vx *= 0.88
    p.emit(b"\xd9\x41\x18\xd8\x0d" + struct.pack("<I", C_0_88) + b"\xd9\x59\x18")  # vz *= 0.88
    p.emit(b"\xd9\x41\x14\xd8\x1d" + struct.pack("<I", C_0_40) + b"\xdf\xe0\xf6\xc4\x41")  # vy > 0.40 -> ZF=1
    p.jcc8(0x75, "ws_p_vy_ok")
    p.emit(b"\xa1" + struct.pack("<I", C_0_40) + b"\x89\x41\x14")  # vy = 0.40
    p.label("ws_p_vy_ok")
    p.emit(b"\xd9\x41\x10\xd8\xc8")                          # fld vx; fmul st(0), st(0)
    p.emit(b"\xd9\x41\x18\xd8\xc8\xde\xc1")                  # fld vz; fmul st(0), st(0); faddp
    p.emit(b"\xd8\x15" + struct.pack("<I", C_2_25))          # fcom [C_2_25] (1.5^2)
    p.emit(b"\xdf\xe0\xf6\xc4\x41")                          # > 2.25 -> ZF=1
    p.jcc8(0x75, "ws_p_vh_pop1")
    p.emit(b"\xd9\xfa\xd8\x3d" + struct.pack("<I", C_1_5))   # fsqrt; fdivr [C_1_5] (1.5 / vh)
    p.emit(b"\xd9\x41\x10\xd8\xc9\xd9\x59\x10")              # vx *= scale
    p.emit(b"\xd9\x41\x18\xd8\xc9\xd9\x59\x18")              # vz *= scale
    p.label("ws_p_vh_pop1")
    p.emit(b"\xdd\xd8")                                      # fstp st(0)

    # If remainingTTL ([esi+0x114]) < 1.2s: alpha = ttl * (1/1.2) -> [esp+0x10] after pop edx; pop ecx -> jmp 0x5366aa
    p.emit(b"\xd9\x86\x14\x01\x00\x00")                      # fld dword ptr [esi+0x114]
    p.emit(b"\xd8\x1d" + struct.pack("<I", C_1_2))           # fcomp [C_1_2]
    p.emit(b"\xdf\xe0\xf6\xc4\x01")                          # < 1.2 -> C0=1 -> ZF=0
    p.jcc(0x84, "ws_done")                                   # jz ws_done
    p.emit(b"\xd9\x86\x14\x01\x00\x00")                      # fld dword ptr [esi+0x114]
    p.emit(b"\xd8\x0d" + struct.pack("<I", C_0_8333))        # fmul [C_0_8333]
    p.emit(b"\x5a\x59")                                      # pop edx; pop ecx
    p.emit(b"\xd9\x5c\x24\x10")                              # fstp dword ptr [esp+0x10]
    p.jmp_abs(0x5366aa)                                      # run native alpha fade in Armor::update

    # elapsed = [ebx+0x158] - [esi+0x114]
    p.label("ws_normal_elapsed")
    p.emit(b"\xd9\x83\x58\x01\x00\x00")                      # fld dword ptr [ebx+0x158]
    p.emit(b"\xd8\xa6\x14\x01\x00\x00")                      # fsub dword ptr [esi+0x114]
    p.emit(b"\xd8\x15" + struct.pack("<I", C_3_0))           # fcom dword ptr [C_3_0]
    p.emit(b"\xdf\xe0\xf6\xc4\x41")                          # fnstsw ax; test ah, 0x41 (<= 3.0f?)
    p.jcc(0x85, "ws_pop1_done")                              # jne ws_pop1_done
    p.emit(b"\xd8\x1d" + struct.pack("<I", C_12_0))          # fcomp dword ptr [C_12_0] (pops elapsed)
    p.emit(b"\xdf\xe0\xf6\xc4\x41")                          # fnstsw ax; test ah, 0x41 (> 12.0f -> ZF=1)
    p.jcc(0x84, "ws_freeze")                                 # je ws_freeze (failsafe >= 12s)

    # Check velocity^2 <= 4.0f (speed <= 2 m/s, so falling aircraft don't freeze mid-air)
    p.emit(b"\xd9\x41\x10\xd8\xc8")                          # fld [ecx+0x10]; fmul st(0), st(0)
    p.emit(b"\xd9\x41\x14\xd8\xc8\xde\xc1")                  # fld [ecx+0x14]; fmul st(0), st(0); faddp
    p.emit(b"\xd9\x41\x18\xd8\xc8\xde\xc1")                  # fld [ecx+0x18]; fmul st(0), st(0); faddp
    p.emit(b"\xd8\x1d" + struct.pack("<I", C_4_0))           # fcomp dword ptr [C_4_0] (pops v2)
    p.emit(b"\xdf\xe0\xf6\xc4\x41")                          # fnstsw ax; test ah, 0x41 (> 4.0f -> ZF=1)
    p.jcc(0x84, "ws_done")                                   # je ws_done (still moving fast)

    p.label("ws_freeze")
    p.emit(b"\x51")                                          # push ecx (save phys)
    p.emit(b"\x8b\x01\xff\x90\xc8\x00\x00\x00")              # mov eax, [ecx]; call [eax+0xc8] (clearVel)
    p.emit(b"\x8b\x0c\x24")                                  # mov ecx, [esp]
    p.emit(b"\x8b\x01\x6a\x01\xff\x90\xb8\x00\x00\x00")      # mov eax, [ecx]; push 1; call [eax+0xb8] (setFrozen(1))
    p.emit(b"\x59")                                          # pop ecx
    p.emit(b"\xc7\x81\x94\x00\x00\x00\x00\x00\x00\x00")      # mov dword ptr [ecx+0x94], 0 (sleepTimer = 0)
    # Also disable active terrain/spring collision impulses on [esi+0x64] if it is a PhysicsNode (0x8fd770)
    p.emit(b"\x8b\x4e\x64")                                  # mov ecx, [esi+0x64]
    p.emit(b"\x85\xc9")                                      # test ecx, ecx
    p.jcc(0x84, "ws_done")                                   # jz ws_done
    p.emit(b"\x81\x39" + struct.pack("<I", 0x8fd770))        # cmp dword ptr [ecx], 0x8fd770
    p.jcc(0x85, "ws_done")                                   # jne ws_done
    p.emit(b"\x83\x89\xb8\x00\x00\x00\x01")                  # or dword ptr [ecx+0xb8], 1
    p.jmp("ws_done")

    p.label("ws_pop1_done")
    p.emit(b"\xdd\xd8")                                      # fstp st(0)

    p.label("ws_done")
    p.emit(b"\x5a\x59")                                      # pop edx; pop ecx
    p.emit(b"\x8a\x83\x5c\x01\x00\x00")                      # original: mov al, byte ptr [ebx+0x15c]
    p.jmp_abs(0x536677)                                      # return to Armor::update

    # ---------------------------------------------------------
    # Hook 6A at 0x500359 (Soldier::handleAction, 34 bytes -> returns to 0x50037b):
    #   Detect grounded AI soldiers walking forward into an active destroyed vehicle wreck
    #   and trigger a vault jump over it instead of getting stuck.
    #   MUST preserve edx ([ebp+0x416] flags), esi (actionBuf->flags), edi, ebp, ebx.
    # ---------------------------------------------------------
    p.label("hook_soldier_jump_detect")
    p.emit(b"\xc7\x05" + struct.pack("<I", G_VAULT_ACTIVE) + b"\x00\x00\x00\x00")  # mov [G_VAULT_ACTIVE], 0
    # Execute original 0x500359..0x50037b jump-input extraction
    p.emit(b"\x8b\xc6\x25\x00\x02\x00\x00")                  # mov eax, esi; and eax, 0x200
    p.jcc8(0x74, "jdet_zero_6c")                             # jz jdet_zero_6c
    p.emit(b"\x8b\x8c\x24\xb8\x00\x00\x00")                  # mov ecx, [esp+0xb8]
    p.emit(b"\x89\x4c\x24\x6c")                              # mov [esp+0x6c], ecx
    p.emit(b"\xf7\xc1\xff\xff\xff\x7f")                      # test ecx, 0x7fffffff (jump float != +/-0.0f?)
    p.jcc(0x85, "jdet_ret_orig")                             # jnz jdet_ret_orig (already jumping natively)
    p.jmp8("jdet_after_6c")                                  # jmp jdet_after_6c (channel present, value 0.0f)
    p.label("jdet_zero_6c")
    p.emit(b"\xc7\x44\x24\x6c\x00\x00\x00\x00")              # mov dword ptr [esp+0x6c], 0
    p.label("jdet_after_6c")

    # Fast eligibility checks (do not alter edx/esi before pushing!)
    p.emit(b"\x83\x7d\x50\x00")                              # cmp dword ptr [ebp+0x50], 0 (in vehicle?)
    p.jcc(0x85, "jdet_ret_orig")
    p.emit(b"\x80\xbd\x05\x01\x00\x00\x00")                  # cmp byte ptr [ebp+0x105], 0 (dead?)
    p.jcc(0x85, "jdet_ret_orig")
    p.emit(b"\xf6\xc2\x40")                                  # test dl, 0x40 (isOnGround?)
    p.jcc(0x84, "jdet_ret_orig")
    p.emit(b"\xd9\x44\x24\x30")                              # fld dword ptr [esp+0x30] (c_PIThrottle)
    p.emit(b"\xd8\x1d" + struct.pack("<I", C_0_1))           # fcomp [C_0_1] (0.1f)
    p.emit(b"\xdf\xe0\xf6\xc4\x41")                          # fnstsw ax; test ah, 0x41 (<= 0.1f?)
    p.jcc(0x85, "jdet_ret_orig")

    # Save 5 regs -> stack shift S = 0x14 bytes
    p.emit(b"\x52\x51\x56\x57\x53")                          # push edx; push ecx; push esi; push edi; push ebx
    # Verify AI bot (never hijack local human player!) -> [esp + 0x14 + 0x264] = [esp + 0x278]
    p.emit(b"\x8b\x8c\x24\x78\x02\x00\x00")                  # mov ecx, [esp+0x278] (Player*)
    p.emit(b"\x85\xc9")                                      # test ecx, ecx
    p.jcc(0x84, "jdet_pop_ret")
    p.emit(b"\x8b\x01\xff\x50\x58")                          # call player->vtable[+0x58] (getIsAIPlayer: 1=AI bot, 0=human)
    p.emit(b"\x84\xc0")                                      # test al, al
    p.jcc(0x84, "jdet_pop_ret")                              # je jdet_pop_ret (human -> exit)

    # Get soldier Matrix4* into edi, GetTickCount into esi
    p.emit(b"\x8b\x45\x00\x8b\xcd\xff\x50\x3c")              # ebp->getAbsoluteTransformation()
    p.emit(b"\x85\xc0")
    p.jcc(0x84, "jdet_pop_ret")
    p.emit(b"\x8b\xf8")                                      # mov edi, eax (Matrix4*)
    p.emit(b"\xff\x15" + struct.pack("<I", GET_TICK_COUNT_IAT))
    p.emit(b"\x8b\xf0")                                      # mov esi, eax (now)

    # Scan G_WRECKS[0..63] for nearby wreck directly ahead
    p.emit(b"\xbb" + struct.pack("<I", G_WRECKS))
    p.label("jdet_w_loop")
    p.emit(b"\x83\x3b\x00")                                  # cmp dword ptr [ebx], 0
    p.jcc(0x84, "jdet_w_next")
    p.emit(b"\x8b\xc6\x2b\x43\x10\x3d\xe8\x03\x00\x00")      # now - lastTick > 1000?
    p.jcc(0x87, "jdet_w_next")
    # |wreck.y - soldier.y| <= 3.0f  (fcomp sets ZF=1 after test ah,0x41 ONLY when st(0) > 3.0)
    p.emit(b"\xd9\x43\x08\xd8\x67\x34\xd9\xe1")              # fld [ebx+8]; fsub [edi+0x34]; fabs
    p.emit(b"\xd8\x1d" + struct.pack("<I", C_3_0))           # fcomp [C_3_0]
    p.emit(b"\xdf\xe0\xf6\xc4\x41")
    p.jcc(0x84, "jdet_w_next")
    # dx^2 + dz^2 <= 25.0f (5.0 m radius from wreck center; ZF=1 when > 25.0)
    p.emit(b"\xd9\x43\x04\xd8\x67\x30\xd8\xc8")              # fld [ebx+4]; fsub [edi+0x30]; fmul st(0), st(0)
    p.emit(b"\xd9\x43\x0c\xd8\x67\x38\xd8\xc8\xde\xc1")      # fld [ebx+0xc]; fsub [edi+0x38]; fmul st(0), st(0); faddp
    p.emit(b"\xd8\x1d" + struct.pack("<I", C_25_0))          # fcomp [C_25_0]
    p.emit(b"\xdf\xe0\xf6\xc4\x41")
    p.jcc(0x84, "jdet_w_next")
    # Facing check: dx*fx + dz*fz > 0.35f (fx=[edi+0x20], fz=[edi+0x28])
    p.emit(b"\xd9\x43\x04\xd8\x67\x30\xd8\x4f\x20")          # fld [ebx+4]; fsub [edi+0x30]; fmul [edi+0x20]
    p.emit(b"\xd9\x43\x0c\xd8\x67\x38\xd8\x4f\x28\xde\xc1")  # fld [ebx+0xc]; fsub [edi+0x38]; fmul [edi+0x28]; faddp
    p.emit(b"\xd8\x1d" + struct.pack("<I", C_0_35))          # fcomp [C_0_35]
    p.emit(b"\xdf\xe0\xf6\xc4\x41")
    p.jcc(0x85, "jdet_w_next")
    p.jmp8("jdet_cd_check")

    p.label("jdet_w_next")
    p.emit(b"\x83\xc3\x18")                                  # add ebx, 24
    p.emit(b"\x81\xfb" + struct.pack("<I", G_WRECKS_END))
    p.jcc(0x82, "jdet_w_loop")                               # jb jdet_w_loop
    p.jmp("jdet_pop_ret")

    # Per-soldier 750ms cooldown check in G_JUMP_CD[0..63]
    p.label("jdet_cd_check")
    p.emit(b"\x33\xc9")                                      # xor ecx, ecx
    p.emit(b"\xbb" + struct.pack("<I", G_JUMP_CD))
    p.label("jdet_cd_loop")
    p.emit(b"\x39\x2b")                                      # cmp [ebx], ebp
    p.jcc8(0x74, "jdet_cd_hit")
    p.emit(b"\x85\xc9")                                      # test ecx, ecx
    p.jcc8(0x75, "jdet_cd_next")
    p.emit(b"\x83\x3b\x00")                                  # cmp dword ptr [ebx], 0
    p.jcc8(0x74, "jdet_cd_fb")
    p.emit(b"\x8b\xc6\x2b\x43\x04\x3d\xee\x02\x00\x00")      # now - lastJumpTick < 750?
    p.jcc8(0x72, "jdet_cd_next")
    p.label("jdet_cd_fb")
    p.emit(b"\x8b\xcb")                                      # mov ecx, ebx
    p.label("jdet_cd_next")
    p.emit(b"\x83\xc3\x08")                                  # add ebx, 8
    p.emit(b"\x81\xfb" + struct.pack("<I", G_JUMP_CD_END))
    p.jcc8(0x72, "jdet_cd_loop")
    p.emit(b"\x85\xc9")
    p.jcc8(0x74, "jdet_pop_ret")
    p.emit(b"\x8b\xd9")                                      # mov ebx, ecx
    p.jmp8("jdet_cd_store")

    p.label("jdet_cd_hit")
    p.emit(b"\x8b\xc6\x2b\x43\x04\x3d\xee\x02\x00\x00")      # now - lastJumpTick < 750?
    p.jcc8(0x72, "jdet_pop_ret")

    p.label("jdet_cd_store")
    p.emit(b"\x89\x2b\x89\x73\x04")                          # mov [ebx], ebp; mov [ebx+4], esi

    # Trigger vault jump (S = 0x14 -> [esp+0x50] at +0x64, [esp+0x6c] at +0x80)
    p.emit(b"\x83\x64\x24\x64\x9f")                          # and dword ptr [esp+0x64], ~0x60 (stand up from crouch/prone)
    p.emit(b"\xc7\x84\x24\x80\x00\x00\x00\x00\x00\x80\x3f")  # mov dword ptr [esp+0x80], 1.0f (c_PIAction jump)
    p.emit(b"\xc7\x05" + struct.pack("<I", G_VAULT_ACTIVE) + b"\x01\x00\x00\x00")
    p.emit(b"\x8b\x47\x20\xa3" + struct.pack("<I", G_VAULT_FX))
    p.emit(b"\x8b\x47\x28\xa3" + struct.pack("<I", G_VAULT_FZ))

    p.label("jdet_pop_ret")
    p.emit(b"\x5b\x5f\x5e\x59\x5a")                          # pop ebx; pop edi; pop esi; pop ecx; pop edx
    p.label("jdet_ret_orig")
    p.jmp_abs(0x50037b)

    # ---------------------------------------------------------
    # Hook 6B at 0x5016e4 (Soldier::handleAction, 12 bytes -> returns to 0x5016f0):
    #   Apply 9.2 m/s vault height + 4.2 m/s forward leap when G_VAULT_ACTIVE == 1.
    # ---------------------------------------------------------
    p.label("hook_soldier_jump_boost")
    p.emit(b"\xd8\x8d\x04\x04\x00\x00")                      # fmul dword ptr [ebp+0x404] (ground normal Y)
    p.emit(b"\x83\x3d" + struct.pack("<I", G_VAULT_ACTIVE) + b"\x00")
    p.jcc8(0x74, "jboost_normal")
    p.emit(b"\xc7\x05" + struct.pack("<I", G_VAULT_ACTIVE) + b"\x00\x00\x00\x00")
    p.emit(b"\xd8\x0d" + struct.pack("<I", C_9_2))           # fmul [C_9_2] (9.2f)
    p.emit(b"\xd9\x05" + struct.pack("<I", G_VAULT_FX))      # fld [G_VAULT_FX]
    p.emit(b"\xd8\x0d" + struct.pack("<I", C_4_2))           # fmul [C_4_2] (4.2f)
    p.emit(b"\xd9\xe0\xd9\x5c\x24\x18")                      # fchs; fstp [esp+0x18] (negated for fchs at 0x5016f4)
    p.emit(b"\xd9\x05" + struct.pack("<I", G_VAULT_FZ))      # fld [G_VAULT_FZ]
    p.emit(b"\xd8\x0d" + struct.pack("<I", C_4_2))           # fmul [C_4_2] (4.2f)
    p.emit(b"\xd9\xe0\xd9\x5c\x24\x20")                      # fchs; fstp [esp+0x20] (negated for fchs at 0x501704)
    p.jmp_abs(0x5016f0)

    p.label("jboost_normal")
    p.emit(b"\xd8\x0d\x5c\xb2\x8e\x00")                      # original: fmul dword ptr [0x8eb25c] (6.0f)
    p.jmp_abs(0x5016f0)

    # ---------------------------------------------------------
    # Hook 7 at 0x5757c0 (PhysicsNode::collideWithObject, 7 bytes -> 0x5757c7 / 0x5757da):
    #   Allow live vehicles (mass >= 500 kg: tanks, APCs, Humvees, trucks, jeeps)
    #   to push destroyed vehicle wrecks cleanly instead of hitting an immovable wall.
    #   Stack on entry: ebx=mpB, [esp+0x1c]=rB, [esp+0x38]=mpA, [esp+0x60]=matID, [esp+0x70]=rA.
    #   MUST preserve ebx, ebp, esi, edi on exit.
    # ---------------------------------------------------------
    p.label("hook_wreck_push")
    p.emit(b"\x85\xdb")                                      # test ebx, ebx
    p.jcc(0x84, "wp_orig")                                   # jz wp_orig
    p.emit(b"\x83\x7c\x24\x38\x00")                          # cmp dword ptr [esp+0x38], 0
    p.jcc(0x84, "wp_orig")                                   # jz wp_orig

    # Save 7 regs -> stack shift S = 0x1c: rB=[esp+0x38], mpA=[esp+0x54], rA=[esp+0x8c]
    p.emit(b"\x50\x51\x52\x56\x57\x55\x53")
    p.emit(b"\x8b\x44\x24\x54")                              # mov eax, [esp+0x54] (mpA)
    p.emit(b"\x81\x38" + struct.pack("<I", 0x8f7218))        # cmp dword ptr [eax], 0x8f7218
    p.jcc(0x85, "wp_pop_orig")
    p.emit(b"\x81\x3b" + struct.pack("<I", 0x8f7218))        # cmp dword ptr [ebx], 0x8f7218
    p.jcc(0x85, "wp_pop_orig")
    p.emit(b"\x8b\x48\x0c\x85\xc9")                          # mov ecx, [eax+0x0c] (objA); test ecx, ecx
    p.jcc(0x84, "wp_pop_orig")
    p.emit(b"\x8b\x53\x0c\x85\xd2")                          # mov edx, [ebx+0x0c] (objB); test edx, edx
    p.jcc(0x84, "wp_pop_orig")
    p.emit(b"\x3b\xca")                                      # cmp ecx, edx
    p.jcc(0x84, "wp_pop_orig")

    # Classify live vs destroyed: eax/ecx -> (mpA,objA), ebx/edx -> (mpB,objB)
    p.emit(b"\x80\xb9\x05\x01\x00\x00\x00")                  # cmp byte ptr [ecx+0x105], 0
    p.jcc8(0x75, "wp_a_dest")
    p.emit(b"\x80\xba\x05\x01\x00\x00\x00")                  # cmp byte ptr [edx+0x105], 0
    p.jcc(0x84, "wp_pop_orig")                               # both alive -> exit
    p.emit(b"\x8b\xf0\x8b\xe9")                              # esi = mpA (live), ebp = objA (live)
    p.emit(b"\x8b\xfb\x8b\xda")                              # edi = mpB (wreck), ebx = objB (wreck)
    p.jmp8("wp_check_classes")

    p.label("wp_a_dest")
    p.emit(b"\x80\xba\x05\x01\x00\x00\x00")                  # cmp byte ptr [edx+0x105], 0
    p.jcc(0x85, "wp_pop_orig")                               # both destroyed -> exit
    p.emit(b"\x8b\xf3\x8b\xea")                              # esi = mpB (live), ebp = objB (live)
    p.emit(b"\x8b\xf8\x8b\xd9")                              # edi = mpA (wreck), ebx = objA (wreck)

    # Reject soldiers ([0x8dcd10]) and light objects (mass < 500 kg)
    p.label("wp_check_classes")
    p.emit(b"\x8b\x4d\x4c\x85\xc9")                          # ecx = [ebp+0x4c] (objLive template)
    p.jcc(0x84, "wp_pop_orig")
    p.emit(b"\x8b\x01\xff\x50\x0c")                          # call getClassID()
    p.emit(b"\x3b\x05" + struct.pack("<I", 0x8dcd10))
    p.jcc(0x84, "wp_pop_orig")
    p.emit(b"\x8b\x4b\x4c\x85\xc9")                          # ecx = [ebx+0x4c] (objWreck template)
    p.jcc(0x84, "wp_pop_orig")
    p.emit(b"\x8b\x01\xff\x50\x0c")                          # call getClassID()
    p.emit(b"\x3b\x05" + struct.pack("<I", 0x8dcd10))
    p.jcc(0x84, "wp_pop_orig")
    p.emit(b"\xd9\x46\x6c")                                  # fld dword ptr [esi+0x6c] (mpLive mass)
    p.emit(b"\xd8\x1d" + struct.pack("<I", C_500_0))         # fcomp dword ptr [C_500_0]
    p.emit(b"\xdf\xe0\xf6\xc4\x01")                          # fnstsw ax; test ah, 0x01 (< 500.0 -> C0=1)
    p.jcc(0x85, "wp_pop_orig")

    # Rebalance mesh-contact impulse ratios (0.08 live resistance / 0.0 wreck native spike disabled)
    p.emit(b"\x3b\x74\x24\x54")                              # cmp esi, [esp+0x54] (mpLive == mpA?)
    p.jcc8(0x75, "wp_ratio_swapped")
    p.emit(b"\xa1" + struct.pack("<I", C_0_08) + b"\x89\x84\x24\x8c\x00\x00\x00")
    p.emit(b"\xa1" + struct.pack("<I", C_0_0) + b"\x89\x44\x24\x38")
    p.jmp8("wp_unfreeze")
    p.label("wp_ratio_swapped")
    p.emit(b"\xa1" + struct.pack("<I", C_0_0) + b"\x89\x84\x24\x8c\x00\x00\x00")
    p.emit(b"\xa1" + struct.pack("<I", C_0_08) + b"\x89\x44\x24\x38")

    # Unfreeze & wake wreck (edi=mpWreck, ebx=objWreck)
    p.label("wp_unfreeze")
    p.emit(b"\x80\xbf\x90\x00\x00\x00\x00")                  # cmp byte ptr [edi+0x90], 0
    p.jcc8(0x74, "wp_wake")
    p.emit(b"\x8b\x07\x6a\x00\x8b\xcf\xff\x90\xb8\x00\x00\x00")  # mpWreck->setFrozen(0)
    p.label("wp_wake")
    p.emit(b"\x8b\x07\x8b\xcf\xff\x90\xd4\x00\x00\x00")      # mpWreck->wakeUp()
    p.emit(b"\x8b\x4b\x64\x85\xc9")                          # ecx = [ebx+0x64] (PhysicsNode*)
    p.jcc8(0x74, "wp_find_slot")
    p.emit(b"\x81\x39" + struct.pack("<I", 0x8fd770))        # cmp dword ptr [ecx], 0x8fd770
    p.jcc8(0x75, "wp_find_slot")
    p.emit(b"\x83\xa1\xb8\x00\x00\x00\xfe")                  # and dword ptr [ecx+0xb8], ~1

    # Mark objWreck (ebx) hit in [ebx+0x107], cap remainingTTL <= 2.2s on first hit,
    # and use G_WRECKS[0..63] to rate-limit nudges (30 ms) without failing if unregistered.
    p.label("wp_find_slot")
    p.emit(b"\xc6\x83\x07\x01\x00\x00\x01")                  # mov byte ptr [ebx+0x107], 1
    p.emit(b"\xd9\x83\x14\x01\x00\x00")                      # fld dword ptr [ebx+0x114] (remainingTTL)
    p.emit(b"\xd8\x1d" + struct.pack("<I", C_2_2))           # fcomp [C_2_2] (2.2f)
    p.emit(b"\xdf\xe0\xf6\xc4\x41")                          # > 2.2f -> ZF=1
    p.jcc8(0x75, "wp_ttl_ok")
    p.emit(b"\xa1" + struct.pack("<I", C_2_2) + b"\x89\x83\x14\x01\x00\x00")  # remainingTTL = 2.2f
    p.label("wp_ttl_ok")
    p.emit(b"\xff\x15" + struct.pack("<I", GET_TICK_COUNT_IAT))  # eax = now (keep ebp = objLive!)
    p.emit(b"\xb9" + struct.pack("<I", G_WRECKS))            # ecx = G_WRECKS
    p.label("wp_slot_loop")
    p.emit(b"\x39\x19")                                      # cmp [ecx], ebx
    p.jcc8(0x74, "wp_slot_hit")
    p.emit(b"\x83\xc1\x18")                                  # add ecx, 24
    p.emit(b"\x81\xf9" + struct.pack("<I", G_WRECKS_END))
    p.jcc8(0x72, "wp_slot_loop")
    p.jmp8("wp_do_nudge")

    p.label("wp_slot_hit")
    p.emit(b"\x8b\x51\x14")                                  # edx = [ecx+0x14] (oldTick)
    p.emit(b"\x89\x41\x14")                                  # [ecx+0x14] = now (refresh lastPushTick)
    p.emit(b"\x85\xd2")                                      # test edx, edx
    p.jcc8(0x74, "wp_do_nudge")
    p.emit(b"\x2b\xc2\x83\xf8\x1e")                          # sub eax, edx; cmp eax, 30
    p.jcc(0x82, "wp_pop_orig")                               # jb wp_pop_orig (< 30ms)

    # Apply bounded horizontal slow-slide nudge using world X/Z from getAbsXform(): stack +8 bytes ([esp]=ux, [esp+4]=uz)
    p.label("wp_do_nudge")
    p.emit(b"\x8b\x45\x00\x8b\xcd\xff\x50\x3c")              # objLive->getAbsXform()
    p.emit(b"\x85\xc0")
    p.jcc(0x84, "wp_pop_orig")
    p.emit(b"\x50")                                          # push liveXform*
    p.emit(b"\x8b\x03\x8b\xcb\xff\x50\x3c")                  # objWreck->getAbsXform()
    p.emit(b"\x59")                                          # pop ecx (liveXform*)
    p.emit(b"\x85\xc0")
    p.jcc(0x84, "wp_pop_orig")
    p.emit(b"\x83\xec\x08")                                  # sub esp, 8
    p.emit(b"\xd9\x40\x30\xd8\x61\x30")                      # fld [eax+0x30]; fsub [ecx+0x30] -> st0=dx
    p.emit(b"\xd9\x40\x38\xd8\x61\x38")                      # fld [eax+0x38]; fsub [ecx+0x38] -> st0=dz, st1=dx
    p.emit(b"\xd9\xc1\xd8\xc8")                              # fld st(1); fmul st(0), st(0) -> dx^2, dz, dx
    p.emit(b"\xd9\xc1\xd8\xc8\xde\xc1")                      # fld st(1); fmul st(0), st(0); faddp -> distSq, dz, dx
    p.emit(b"\xd8\x15" + struct.pack("<I", C_0_0625))        # fcom dword ptr [C_0_0625]
    p.emit(b"\xdf\xe0\xf6\xc4\x01")                          # fnstsw ax; test ah, 0x01 (< 0.0625 -> C0=1)
    p.jcc(0x85, "wp_nudge_pop3")
    p.emit(b"\xd9\xfa")                                      # fsqrt -> dist, dz, dx
    p.emit(b"\xd8\x3d" + struct.pack("<I", C_1_0))           # fdivr dword ptr [C_1_0] -> invDist, dz, dx
    p.emit(b"\xd9\xca\xd8\xca\xd9\x1c\x24")                  # fxch st(2); fmul st(0), st(2); fstp [esp] (ux)
    p.emit(b"\xde\xc9\xd9\x5c\x24\x04")                      # fmulp st(1), st(0); fstp [esp+4] (uz)

    # Push intent check: closing speed vDot > 0.15 m/s OR drive force fDot > 500
    p.emit(b"\xd9\x46\x10\xd8\x0c\x24")                      # fld [esi+0x10]; fmul [esp]
    p.emit(b"\xd9\x46\x18\xd8\x4c\x24\x04\xde\xc1")          # fld [esi+0x18]; fmul [esp+4]; faddp
    p.emit(b"\xd8\x1d" + struct.pack("<I", C_0_15))          # fcomp [C_0_15]
    p.emit(b"\xdf\xe0\xf6\xc4\x41")                          # > 0.15f -> ZF=1
    p.jcc8(0x74, "wp_check_cap")
    p.emit(b"\xd9\x46\x28\xd8\x0c\x24")                      # fld [esi+0x28]; fmul [esp]
    p.emit(b"\xd9\x46\x30\xd8\x4c\x24\x04\xde\xc1")          # fld [esi+0x30]; fmul [esp+4]; faddp
    p.emit(b"\xd8\x1d" + struct.pack("<I", C_500_0))         # fcomp [C_500_0]
    p.emit(b"\xdf\xe0\xf6\xc4\x41")                          # > 500.0f -> ZF=1
    p.jcc8(0x75, "wp_nudge_done")

    # Speed cap check: vW_along < 1.25 m/s (slow, heavy slide)
    p.label("wp_check_cap")
    p.emit(b"\xd9\x47\x10\xd8\x0c\x24")                      # fld [edi+0x10]; fmul [esp]
    p.emit(b"\xd9\x47\x18\xd8\x4c\x24\x04\xde\xc1")          # fld [edi+0x18]; fmul [esp+4]; faddp
    p.emit(b"\xd8\x1d" + struct.pack("<I", C_1_25))          # fcomp [C_1_25]
    p.emit(b"\xdf\xe0\xf6\xc4\x01")                          # < 1.25f -> C0=1 -> ZF=0
    p.jcc8(0x74, "wp_nudge_done")

    # Add slow horizontal push velocity (0.35 m/s) & minimal anti-snag lift (0.10 m/s)
    p.emit(b"\xd9\x04\x24\xd8\x0d" + struct.pack("<I", C_0_35) + b"\xd8\x47\x10\xd9\x5f\x10")
    p.emit(b"\xd9\x44\x24\x04\xd8\x0d" + struct.pack("<I", C_0_35) + b"\xd8\x47\x18\xd9\x5f\x18")
    p.emit(b"\xd9\x47\x14\xd8\x1d" + struct.pack("<I", C_0_1) + b"\xdf\xe0\xf6\xc4\x01")  # [edi+0x14] < 0.1?
    p.jcc8(0x74, "wp_nudge_done")
    p.emit(b"\xa1" + struct.pack("<I", C_0_1) + b"\x89\x47\x14")
    p.jmp8("wp_nudge_done")

    p.label("wp_nudge_pop3")
    p.emit(b"\xdd\xd8\xdd\xd8\xdd\xd8")                      # pop 3 floats
    p.label("wp_nudge_done")
    p.emit(b"\x83\xc4\x08")                                  # add esp, 8

    p.label("wp_pop_orig")
    p.emit(b"\x5b\x5d\x5f\x5e\x5a\x59\x58")                  # pop ebx, ebp, edi, esi, edx, ecx, eax
    p.label("wp_orig")
    p.emit(b"\x83\x7c\x24\x60\x5a")                          # original: cmp dword ptr [esp+0x60], 0x5a
    p.jcc8(0x75, "wp_take_5757da")
    p.jmp_abs(0x5757c7)
    p.label("wp_take_5757da")
    p.jmp_abs(0x5757da)

    patch_sec_bytes = p.finalize()
    print(f".patch section code size: {len(patch_sec_bytes)} / 4096 bytes (VA 0x{PATCH_VA:x}, state @ 0x{PATCH_DATA_VA:x})")
    assert len(patch_sec_bytes) <= 0x1000, ".patch code overlapped state table at +0x1000!"
    buf.extend(patch_sec_bytes + b"\x00" * (PATCH_RAW_SIZE - len(patch_sec_bytes)))

    # Hook 4 at 0x536671 (6 bytes: mov al, [ebx+0x15c])
    patch_bytes(0x536671, make_jmp(0x536671, p.labels["hook_wreck_stabilize"], 6))

    # Hook 5 at 0x54baf0: neutralize deprecated ObjectTemplate.sinkInToLandAfterDeathSpeed
    # Original function ignored its float arg and hard-reset ttl=10.0, fadeStart=8.0, fade=1,
    # silently clobbering timeToLiveAfterDeath 20000 on 63+ vehicles (including BM21 Grad!).
    expect_bytes(0x54baf0, "c7815801000000002041c7816001000000000041c6815c01000001c20400")
    patch_bytes(0x54baf0, b"\xc2\x04\x00" + b"\x90" * 27)

    # Hook 6A at 0x500359 (34 bytes -> 0x50037b): AI wreck vault jump detection
    expect_bytes(0x500359, "8bc6250002000033c90bc1740d8b8c24b8000000894c246ceb08c744246c00000000")
    patch_bytes(0x500359, make_jmp(0x500359, p.labels["hook_soldier_jump_detect"], 34))

    # Hook 6B at 0x5016e4 (12 bytes -> 0x5016f0): AI wreck vault height + forward impulse boost
    expect_bytes(0x5016e4, "d88d04040000d80d5cb28e00")
    patch_bytes(0x5016e4, make_jmp(0x5016e4, p.labels["hook_soldier_jump_boost"], 12))

    # Hook 7 at 0x5757c0 (7 bytes -> 0x5757c7 / 0x5757da): Live vehicles push destroyed tank wrecks
    expect_bytes(0x5757c0, "837c24605a7513")
    patch_bytes(0x5757c0, make_jmp(0x5757c0, p.labels["hook_wreck_push"], 7))

    if dry_run:
        print(f"[DRY-RUN] Verified BF1942.exe patch bytes ({len(buf):,} bytes output) — not written.")
        return

    with open(exe_path, "wb") as f:
        f.write(buf)
    print(f"[OK] Patched {exe_path} (LAA enabled, Hooks 1-7 applied, backup at {backup_path})")


def main() -> None:
    ap = argparse.ArgumentParser(description="Apply BF1942.exe v1.61b binary fixes.")
    ap.add_argument("--game-dir", required=True, help="Path to BF1942 installation directory")
    ap.add_argument("--backup-dir", default=None, help="Backup directory (default: <game-dir>/_bf1942dc_fixes_backup)")
    ap.add_argument("--dry-run", action="store_true", help="Validate binary signatures without modifying BF1942.exe")
    args = ap.parse_args()
    bk = args.backup_dir or os.path.join(args.game_dir, "_bf1942dc_fixes_backup")
    patch_exe(args.game_dir, bk, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
