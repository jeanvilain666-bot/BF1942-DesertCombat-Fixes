# Changelog

All notable bug fixes and enhancements included in **BF1942-DesertCombat-Fixes**.

## [1.3.0] — All MP-Only Maps in SP/Co-op, Slow-Slide & Vanishing Hit Wrecks, Codebase Audit

### Added
- **All Multiplayer-Only Maps & Exclusive Units Added to Singleplayer / Co-op with AI & A* Pathfinding** ([patches/patch_sp_coop_maps.py](patches/patch_sp_coop_maps.py), [patches/patch_ai_and_cover.py](patches/patch_ai_and_cover.py), `--skip-maps` in [install.py](install.py)):
  - Converted all MP-only maps across `bf1942` (4), `DesertCombat` (13), and `DC_Final` (26, including `DC_Twin_Rivers`, `DC_Al_Nas`, `DC_Coastal_Hammer`, `DC_DustBowl`, `DC_First_Light`, `DC_Sea_Rigs`, `DC_Urban_Siege`, etc.) to full **Singleplayer** (`SinglePlayerAllied.con`, `SinglePlayerAxis.con`, `SinglePlayer/*.con`) and **Co-op** (`Coop.con`, `GameTypes/Coop.con`) support.
  - Added a pure-Python Refractor 2 binary pathfinding generator producing `Pathfinding/*Level{0,1,2}Map.raw` (`TiledBitMap`) and `Pathfinding/*.raw` / `*Info.raw` (`StrategicSearchMap`) for `Tank0`, `Infantry1`, `Car4` (and `Boat2` / `LandingCraft3` on naval maps), plus `AI.con`, `AIpathFinding.con`, and `AI/StrategicAreas.con` with MST + nearest-neighbor graphs, bridge chokepoints, and spawn groups.
  - Added missing AI definitions (`Mirage`, `M6-Linebacker` AA missiles & passengers, `AK47_nogp30`, `Elco80`, `Type38`, `Sub7C`, `Gato`, `CDNRaft`, `SextonCannon`, `Hiryu`, `Hornet`, `nx_M-923`/`nx_M-923c`, `camel1`/`camel2`, `SA342` seats, `ShilkaTopMG`) and synced Conquest-exclusive vehicles into existing Singleplayer maps.

### Changed
- **Hit Vehicle Wrecks Move Slowly & Disappear Cleanly (Hook 7 + Hook 4)** ([patches/patch_bf1942_exe.py](patches/patch_bf1942_exe.py)):
  - Tuned **Hook 7** (`0x5757c0`) for controlled slow sliding (`rLive = 0.08`, `30 ms` nudge rate-limit, `0.35 m/s` nudge, `1.25 m/s` push cap, `0.10 m/s` anti-snag lift) and marked hit wrecks via `[obj+0x107] = 1` with `remainingTTL` capped to `2.2s` on first hit.
  - Updated **Hook 4** (`0x536671`) to keep hit wrecks unfrozen with heavy `0.88x` horizontal drag (`vy <= 0.40 m/s`, `vh <= 1.50 m/s`), evict from `G_WRECKS` and clear `OBJECT_FLAG_COLLISION (0x200)` at `TTL <= 0.25s`, and drive native mesh alpha fade (`TTL / 1.2`) over the final `1.2s` until `Armor::update` deletes the wreck at `0.0s`.
- **Codebase Cleanup & Deduplication**:
  - Consolidated shared RFA/path helpers (`find_ci`, `crlf`, `backup_path_for`) into [patches/rfa_tool.py](patches/rfa_tool.py), deduplicated `ControlInfo` AI blocks across [patches/patch_ai_and_cover.py](patches/patch_ai_and_cover.py) and [patches/patch_sp_coop_maps.py](patches/patch_sp_coop_maps.py), centralized toggle archive syncing in [patches/patch_bodies_stay.py](patches/patch_bodies_stay.py), and removed dead imports, unused arguments, and debug CLI boilerplate.

## [1.2.0] — Pushable Destroyed Tanks & Vehicle Wrecks

### Fixed
- **Live Vehicles Can Push Away Destroyed Tanks & Armored Wrecks (Binary Hook 7 + Hook 4)**:
  - Added **Hook 7** (`0x5757c0` in `PhysicsNode::collideWithObject`) in [patches/patch_bf1942_exe.py](patches/patch_bf1942_exe.py): detects collisions in either order between a live vehicle (`mass >= 500 kg`, non-soldier — covering tanks, APCs, armored cars, Humvees, trucks, and jeeps) and a destroyed vehicle wreck.
  - Dynamically unfreezes (`MobilePhysics::setFrozen(0)`), wakes (`wakeUp()`), and re-enables physics response (`PhysicsNode+0xb8 &= ~1`) on the contacted wreck while disabling unstable native multi-contact mesh launch spikes (`rWreck = 0.0`, `rLive = 0.15`) and applying a `25 ms` rate-limited, `3.5 m/s` capped horizontal bulldozer nudge (`0.85 m/s` delta + `0.25 m/s` anti-snag lift).
  - Enhanced **Hook 4** (`0x536671`, `ws_vehicle`) with per-tick heavy steel-on-ground scraping drag (`0.85x`), `vy <= 1.25 m/s` vertical pop clamping, a `5.0 m/s` horizontal speed ceiling, live `G_WRECKS[64]` coordinate synchronization (keeping **Hook 6** AI vaulting aligned with moved wrecks), and automatic re-freezing once the wreck comes to rest (`v^2 <= 1.0` after `1.5s`, or `4.5s` failsafe).
  - Infantry soldiers and objects lighter than `500 kg` cannot push wrecks.

## [1.1.0] — AI Wreck Vaulting & Relocation Portability

### Engine Binary Patches (`BF1942.exe` v1.61b)
- **Hook 6 (`0x500359` & `0x5016e4` in `Soldier::handleAction`) — AI Soldiers Jump Over Destroyed Tanks & Vehicles**:
  - Expanded `.patch` PE section from `0x1000` to `0x2000` RWX (`VA 0xa96000..0xa98000`, `SizeOfImage = 0x698000`) to hold executable code (`0xa96000..0xa96fff`) and zero-initialized runtime state (`0xa97000..0xa97fff`: `G_WRECKS[64]`, `G_JUMP_CD[64]`, `G_VAULT_*`).
  - Updated **Hook 4 (`0x536671`)** so every active destroyed vehicle upserts its `(objPtr, x, y, z, lastTick)` into `G_WRECKS[0..63]` each tick with 1000 ms staleness auto-expiry across round/map transitions.
  - **Hook 6A (`0x500359`, detection)**: Preserves `ActionBuffer` extraction and filters strictly for grounded (`[ebp+0x416] & 0x40`), on-foot (`[ebp+0x50] == 0`), living (`[ebp+0x105] == 0`) AI soldiers (`Player::getIsAIPlayer()` at `vtable[+0x58]` returns `1`, leaving human players completely untouched) moving forward (`c_PIThrottle > 0.1`) toward an active wreck (`|dy| ≤ 3.0 m`, distance `≤ 5.0 m`, facing `dot > 0.35`, `750 ms` per-soldier cooldown). Clears crouch/prone stance bits (`~0x60`) and injects `c_PIAction = 1.0f`.
  - **Hook 6B (`0x5016e4`, vault impulse)**: Replaces the normal `6.0 m/s` vertical jump multiplier with `9.2 m/s` (`C_VAULT_VY`) plus a `4.2 m/s` forward leap (`C_VAULT_FWD`) along the soldier's facing vector, producing a clean ~`2.37 m` peak arc that clears tank/APC hulls and lands alive with zero fall-damage deaths.
- **Portable Launcher Sync**: Synced `$PSScriptRoot` / `%~dp0` launcher scripts for relocated game folders.

## [1.0.0] — Initial Public Release

### Engine Binary Patches (`BF1942.exe` v1.61b)
- **Hook 5 (`0x54baf0`) — Neutralize `ObjectTemplate.sinkInToLandAfterDeathSpeed`**: Replaced the deprecated DICE stub (which ignored its float argument and hard-reset `timeToLiveAfterDeath=10.0`, `fadeStart=8.0`, `fadeAtTimeToLiveAfterDeath=1`) with a clean `ret 4`, preventing silent clobbering of vehicle wreck lifetimes.
- **Hook 4 (`0x536671` → `.patch` section `0xa96000`) — Dead Body & Vehicle Wreck Physics Stabilization**:
  - **Dead Soldiers**: Tracks 20 consecutive grounded frames (`|vy| < 0.15 m/s`, `|vx|+|vz| < 0.5 m/s`) before freezing `MobilePhysics`, locking `PhysicsNode`, and clearing `OBJECT_FLAG_COLLISION (0x200)` — eliminating mid-air frozen bodies from explosions while letting players and vehicles walk/drive smoothly over fallen bodies without pushing them.
  - **Destroyed Vehicles**: Waits 3 seconds post-destruction (12s failsafe + speed ≤ 2 m/s check for falling aircraft), then zeroes velocities, sets `MobilePhysics::setFrozen(1)`, and disables active terrain spring impulses to eliminate infinite wreck jitter while preserving solid cover.
- **Hooks 1–3 — Tactical AI Radio Rally**: Raised bot radio listen distance (`70m → 200m`) and hooked `BBMoveTo`, `BBPGotoWaypointInfantery`, and `BBPGotoWaypoint2d` so up to 4 nearest friendly bots within 160m rally to the player for 20s on radio calls (`Reinforcements`, `Follow Me`, `Medic`, `Repairs`, `Backup`).
- **Large Address Aware (`IMAGE_FILE_LARGE_ADDRESS_AWARE`)**: Enabled `0x0020` in the PE header so `BF1942.exe` can address up to 4 GB of RAM on 64-bit Windows, preventing `R6025` / OOM crashes in long high-bot matches.

### Vehicle & Body Permanence
- **Permanent Vehicle Wrecks**: Set `timeToLiveAfterDeath 20000`, `fadeAtTimeToLiveAfterDeath 0`, and removed clobbering `sinkInToLandAfterDeathSpeed` lines across:
  - `DC_Final\Archives\objects.rfa` (+ `.bodies_stay` / `.orig`): 56 files / 75 templates fixed (BM-21 Grad, MLRS, Humvee variants, Ural trucks, Shilka, SCUD-B, Stryker, M-109/M-1974/M163, Technicals, tossed turrets, helicopters, jets).
  - `DesertCombat\Archives\OBJECTS.rfa` (+ `.bodies_stay` / `.orig`): 46 files / 62 templates fixed.
  - `bf1942\Archives\Objects.rfa`: 32 WW2 vehicles fixed.
  - Custom DC level vehicles: `M6-Linebacker` (`DC_First_Light.rfa`), `nx_M-923` & `nx_M-923c` (`DC_Al_Nas.rfa`, `DC_Al_Nas_Day2.rfa`).
- **Bodies Stay Mod Sync**: Updated `CommonSoldierData.inc` permanence across `bf1942`, `DesertCombat`, and `DC_Final`, keeping `.bodies_stay` and `.orig` archive pairs synchronized so toggling Bodies Stay never reverts vehicle or AI fixes.

### AI, Cover & Vehicle Physics
- **Tank Wrecks as AI Cover**: Added `aiTemplate.addType ITCover` and boosted `coverValue` (`45.0` heavy/medium armor, `25.0` light vehicles) across all land vehicle `AI/Objects.con` files in all 3 mods; raised `Avoid` and `TakeCover` weights in `AIbehaviours.con`.
- **Core & DesertCombat AI**: Expanded `radio.con`, raised `AIdefault.con` LOD (`200 → 450`), boosted soldier hearing and cover search radius, added missing DC/DC_Final weapon AI templates (`SA-7`, `Skorpion`, `APLandmine`, `SmokeGrenade`, `Binoculars`), tuned sidearm/shotgun AI ranges and `SpecOps`/`Support` battle strengths, and improved DC level `AI.con` sensing & view distance.
- **Railroad Tracks & Tank Torque**: Disabled snagging collision physics on the 7 flat `railroad_*_m1` track pieces in `bf1942/Objects.rfa` and boosted `c_ETTank` engine torque by `1.35×` so tanks drive smoothly over train tracks and low obstacles.

### Audio, Stability & Launcher
- **Flag Capture Audio**: Boosted & smoothly soft-limited (`tanh` knee, `-6.5 dBFS` active RMS) all `WeNowHaveControlOver*` and `WeHaveLostControlOf*` WAVs (`11/22/44 kHz`, `USEnglish` & `Iraqi`) into `sound_001.rfa` (`DC_Final` & `DesertCombat`), increased DirectSound channels `32 → 64`, and added `volume 1.0` to `GamePlay.ssc`.
- **Round-End Crash Fix**: Automatically detects and backs up/removes crashing `.NET` `D3D9Snap` (`d3d9_core.dll` + tiny `d3d9.dll`) shims in favor of pure native DXVK `d3d9.dll`.
- **Stock `DC_Final` Syntax Fix**: Fixed missing newline in `objects/effects/e_smokegrenade/Effects.con` (`100/6rem ObjectTemplate.`).
- **Portable Borderless Fullscreen Launcher**: `BF1942DC_Launcher.ps1` + `.bat` wrappers using `$PSScriptRoot`, featuring a dark military preferences GUI and a persistent `EnumWindows` watcher that keeps borderless fullscreen locked across map aborts, ESC menus, and `BlackScreen.exe` restarts.
