# Battlefield 1942 & Desert Combat — Bugfix & Enhancement Suite

A zero-dependency Python + PowerShell patcher suite for **Battlefield 1942 (v1.61b)**, **Desert Combat 0.7**, and **Desert Combat Final (DC_Final)**.

Every fix in this repository was engineered via reverse-engineering `BF1942.exe` and `.rfa` archives and verified under live Win32 debugging and multi-map combat stress tests — **no copyrighted game binaries or EA/DICE assets are distributed**; the installer cleanly patches your own local installation with automatic backups and one-command restore.

---

## Highlights — What This Suite Fixes

| Category | Problem Solved | Fix Implemented |
|---|---|---|
| **Round-End & Map Transition CTD** | Game silently closed after winning/finishing a round or loading the next map | Removes crashing `.NET` `D3D9Snap` shim (`d3d9_core.dll` + tiny `d3d9.dll`) in favor of pure native **DXVK** `d3d9.dll`, plus enables **`IMAGE_FILE_LARGE_ADDRESS_AWARE` (4 GB VAS)** in `BF1942.exe` |
| **Windowed Mode on Map Abort** | Aborting a map or hitting ESC dropped the game out of fullscreen into a bordered window | Portable **Borderless Fullscreen Launcher** (`BF1942DC_Launcher.ps1`) with a single-instance persistent `EnumWindows` watcher that survives `D3D8::Reset` and `BlackScreen.exe` PID restarts |
| **Grad Truck (`BM21`) & 63+ Vehicles Vanishing** | Even with `timeToLiveAfterDeath 20000`, BM-21 Grad, MLRS, Humvees, Ural trucks, Shilka, SCUD-B, Stryker, popped tank turrets, and nearly all aircraft vanished after 10s | Reverse-engineered `0x54baf0` (`ObjectTemplate.sinkInToLandAfterDeathSpeed`) — DICE's legacy stub ignores its argument and hard-resets `ttl=10.0s, fade=1`. Neutralized `0x54baf0` (`ret 4`) **and** cleaned all `.con` archives across `DC_Final`, `DesertCombat`, `bf1942`, and custom DC maps |
| **AI Soldiers Vault Over Destroyed Tanks** | Soldiers pushed hopelessly against destroyed tank hulls instead of clearing them | Binary **Hook 6** (`0x500359` & `0x5016e4` in `Soldier::handleAction`): **Hook 4** tracks active wrecks live in `G_WRECKS[64]`; when an on-foot grounded AI soldier (`Player::getIsAIPlayer() != 0`, `[ebp+0x416] & 0x40`, throttle `> 0.1`) approaches within 5.0 m facing a wreck (`dot > 0.35`, `|dy| ≤ 3.0 m`), it automatically stands up and executes a `9.2 m/s` vertical + `4.2 m/s` forward vault leap (750 ms cooldown, human controls untouched, zero fall-damage death) |
| **All MP-Only Maps in Singleplayer / Co-op** | Multiplayer-only maps (such as `DC_Twin_Rivers`, `DC_Al_Nas`, `DC_Sea_Rigs`, `DC_Coastal_Hammer`, `Aberdeen`, `Coral_sea`) and Conquest-only vehicles were unplayable offline | [patches/patch_sp_coop_maps.py](patches/patch_sp_coop_maps.py) generates complete `SinglePlayer/`, `Coop.con`, `AI.con`, `AIpathFinding.con`, `StrategicAreas.con`, and binary Refractor 2 `Pathfinding/*.raw` (`TiledBitMap` + `StrategicSearchMap`) across `bf1942`, `DesertCombat`, and `DC_Final`, plus fixes missing vehicle/weapon AI definitions |
| **Vehicles Push & Clear Destroyed Wrecks** | Destroyed tanks and armored vehicle wrecks froze into immovable walls when rammed by live tanks or armored cars | Binary **Hook 7** (`0x5757c0` in `PhysicsNode::collideWithObject`) + **Hook 4** (`0x536671`): when a live vehicle (`mass >= 500 kg`, non-soldier) hits a destroyed vehicle wreck, Hook 7 unfreezes and wakes it, marks `[obj+0x107] = 1`, caps its remaining lifetime to `2.2s`, and applies a `30 ms` rate-limited slow nudge (`0.35 m/s` delta, `1.25 m/s` cap); Hook 4 applies heavy `0.88×` drag (`vy ≤ 0.40 m/s`, `vh ≤ 1.50 m/s`), clears collision (`0x200`) and `G_WRECKS` at `TTL ≤ 0.25s`, and runs a smooth `1.2s` alpha fade before clean deletion |
| **Floating / Blocking / Pushed Dead Bodies** | Fallen soldiers floated in mid-air after explosions, blocked movement, or got shoved around by boots and vehicles | Binary **Hook 4** (`0x536671` in `Armor::update`, `.patch` section `0xa96000`): waits for **20 consecutive grounded ticks** (`\|vy\| < 0.15 m/s`, `\|vx\|+\|vz\| < 0.5 m/s`) so blast arcs finish naturally on the ground, then freezes `MobilePhysics`, locks `PhysicsNode`, and clears `OBJECT_FLAG_COLLISION (0x200)` so infantry & vehicles pass smoothly over them |
| **Shaking / Jittering Vehicle Wrecks** | Permanent destroyed tanks jittered endlessly on terrain springs | Binary **Hook 4** waits 3s post-death (12s failsafe + speed ≤ 2 m/s check so falling aircraft reach the ground), then cleanly zeroes velocity, calls `MobilePhysics::setFrozen(1)`, and disables active terrain spring impulses |
| **AI Ignoring Destroyed Tanks as Cover** | Bots tried running straight through destroyed tanks instead of using them as cover | Added `aiTemplate.addType ITCover` and boosted `coverValue` (`45.0` heavy/medium armor, `25.0` light vehicles) to all land-vehicle `AI/Objects.con` files across all 3 mods + raised `Avoid` & `TakeCover` weights |
| **Tanks Stuck on Railroad Tracks** | Tracked vehicles snagged and wedged when driving across train tracks | Disabled collision physics on the 7 flat `railroad_*_m1` track pieces in `bf1942/Objects.rfa` and boosted `c_ETTank` engine torque by `1.35×` |
| **Inaudible Flag-Capture Callouts** | Teammate capture/loss declarations (`WeNowHaveControlOver*` / `WeHaveLostControlOf*`) were drowned out in heavy battles | Smoothly boosted & soft-limited (`tanh` knee, `-6.5 dBFS` active RMS, zero harsh clipping) all 11/22/44 kHz `USEnglish` & `Iraqi` voiceovers into `sound_001.rfa`, raised DirectSound channels `32 → 64`, and set explicit `volume 1.0` in `GamePlay.ssc` |
| **Smarter Tactical AI & Radio Rally** | Bots ignored radio backup calls, had short sensing/weapon ranges, and missed DC weapon AI templates | Binary **Hooks 1–3**: expands bot radio range (`70m → 250m`) and dispatches up to 4 nearest friendly bots within message range (`200–600m`) on player radio requests; adds missing DC/DC_Final weapon & vehicle AI templates (`SA-7`, `Skorpion`, `APLandmine`, `SmokeGrenade`, `Binoculars`, `Mirage`, `AK47_nogp30`, naval boats/carriers) and upgrades level `AI.con` sensing & LOD |
| **Stock `DC_Final` Syntax Bug** | `e_smokegrenade/Effects.con` had a missing newline (`100/6rem ObjectTemplate.`) | Fixed cleanly across `DC_Final/Archives/objects.rfa` (+ `.bodies_stay` / `.orig`) |

---

## Requirements

- **Windows 10 / 11 (64-bit)**
- **Python 3.10+** (standard library only — **zero external `pip` packages required**)
- A clean local installation of **Battlefield 1942 v1.61b** (and optionally **Desert Combat 0.7** and/or **DC_Final**)
- Recommended for modern GPUs: **[DXVK](https://github.com/doitsujin/dxvk/releases)** 32-bit `d3d9.dll` (and `d3d8.dll` / `dxgi.dll` if using D3D8-to-Vulkan) placed in your BF1942 directory — avoids Windows 10/11 Direct3D 8 fullscreen crashes.

---

## Quick Start

### 1. Preview with `--dry-run` (Optional)
Validate all binary signatures and archive entries without modifying any files:
```powershell
python install.py --game-dir "D:\BF1942DC" --dry-run
```

### 2. Install All Fixes
```powershell
python install.py --game-dir "D:\BF1942DC"
```
Original files are automatically backed up to `<game-dir>\_bf1942dc_fixes_backup\` before any modification.

### 3. Launch the Game
Double-click **`Play_DesertCombat_Launcher.bat`** (or `Play_DesertCombat_Final.bat`, `Play_DesertCombat_07.bat`, `Play_BF1942_Vanilla.bat`) in your game folder.

- Select **Borderless Fullscreen** to keep fullscreen locked across menus, map loads, ESC pauses, and map aborts.
- Toggle **Bodies Stay Mod** on or off anytime — both `.bodies_stay` and `.orig` archives keep all vehicle permanence, AI, and track fixes intact!

### Selective Installation Flags
```powershell
python install.py --game-dir "D:\BF1942DC" --skip-exe       # Skip BF1942.exe binary hooks & LAA
python install.py --game-dir "D:\BF1942DC" --skip-ai        # Skip AI & tank wreck cover patches
python install.py --game-dir "D:\BF1942DC" --skip-maps      # Skip SP/Co-op conversion & AI pathfinding
python install.py --game-dir "D:\BF1942DC" --skip-wrecks    # Skip permanent vehicle wrecks
python install.py --game-dir "D:\BF1942DC" --skip-bodies    # Skip permanent fallen soldiers
python install.py --game-dir "D:\BF1942DC" --skip-tracks    # Skip railroad & tank torque patch
python install.py --game-dir "D:\BF1942DC" --skip-audio     # Skip flag audio boost & misc fixes
python install.py --game-dir "D:\BF1942DC" --no-launcher    # Do not copy launcher scripts
```

### Uninstall / Restore Original Files
```powershell
python restore.py --game-dir "D:\BF1942DC"
```

---

## Repository Structure

```text
BF1942-DesertCombat-Fixes/
├── install.py                      # Unified CLI installer with automatic backups & --dry-run
├── restore.py                      # One-command backup restorer
├── launcher/
│   ├── BF1942DC_Launcher.ps1       # Dark military GUI + persistent Borderless Fullscreen watcher
│   ├── Play_DesertCombat_Launcher.bat
│   ├── Play_DesertCombat_Final.bat
│   ├── Play_DesertCombat_07.bat
│   └── Play_BF1942_Vanilla.bat
└── patches/
    ├── rfa_tool.py                 # Pure-Python RFA reader, LZO1X-1 decompressor & verified patcher
    ├── patch_bf1942_exe.py         # BF1942.exe v1.61b x86 binary hooks (Hooks 1–7) + LAA flag
    ├── patch_vehicles_stay.py      # Permanent vehicle wrecks + sinkInToLandAfterDeathSpeed clobber fix
    ├── patch_bodies_stay.py        # Permanent fallen soldiers + .bodies_stay/.orig toggle archive sync
    ├── patch_ai_and_cover.py       # Core AI, DC/DC_Final weapon/vehicle/level AI & tank wreck ITCover
    ├── patch_sp_coop_maps.py       # SP/Co-op conversion, exclusive vehicles & A* Pathfinding/*.raw
    ├── patch_tracks_and_tanks.py   # Railroad track collision fix & c_ETTank 1.35x torque boost
    └── patch_audio_and_bugs.py     # Flag VO boost, 64-ch sound, GamePlay.ssc, smoke syntax & D3D9Snap check
```

---

## Technical Deep Dive: The `sinkInToLandAfterDeathSpeed` Engine Bug

While auditing why destroyed **BM-21 Grad** trucks disappeared after 10 seconds despite having `ObjectTemplate.timeToLiveAfterDeath 20000` in `BM21/Objects.con`, disassembly of `BF1942.exe` at **`0x54baf0`** (`ObjectTemplate.sinkInToLandAfterDeathSpeed`) uncovered a hidden engine bug:

```asm
0054baf0: mov dword ptr [ecx + 0x158], 0x41200000  ; resets timeToLiveAfterDeath = 10.0f!
0054bafa: mov dword ptr [ecx + 0x160], 0x41000000  ; resets fadeStart = 8.0f!
0054bb04: mov byte ptr  [ecx + 0x15c], 1           ; resets fadeAtTimeToLiveAfterDeath = 1!
0054bb0b: ret 4                                    ; completely ignores its float parameter!
```

Any vehicle `.con` file where `sinkInToLandAfterDeathSpeed` appeared *after* `timeToLiveAfterDeath` (63 templates in `DC_Final`, 54 in `DesertCombat`, and all 32 WW2 vehicles in `bf1942`) had its wreck lifetime silently reset back to 10 seconds with fade-out. This suite fixes both the `.con` archives **and** neutralizes `0x54baf0` (`ret 4`) in `BF1942.exe` so custom maps can never trigger the bug either.

---

## License

Released under the [MIT License](LICENSE). Battlefield 1942 and Desert Combat are trademarks of their respective owners; this project contains only original community patches and tools.
