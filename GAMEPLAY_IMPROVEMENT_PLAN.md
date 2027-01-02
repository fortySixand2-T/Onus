# Onus — Gameplay Improvement Plan

> **Date:** 2027-01-01 · **Status:** Active — G1 core, G2 readability core & F-105 critic hardening **Done**; Art Steps 1–4 & 6 **Complete** (`171` sheets on `art4-base-resources`)  
> **Scope:** Client UX, RTS controls, combat feel, tactical terrain, AI depth, and strategic balance across skirmish, showcase, and campaign modes.  
> **Invariant:** `src/sim/` remains strictly render-free, 60 Hz fixed-timestep, and deterministic (`CLAUDE.md`). Stats and balance levers stay in `assets/data/*.ron`.

---

## 1. Executive Diagnosis — Why Gameplay Currently Feels Flat

The simulation core of Onus is rock-solid (deterministic replay, lockstep, counter-pentagon math, nations, three-resource economy, campaign conquest, diplomacy), **but the playable experience is still wired like an M1 technical prototype** *(the table below records the pre-G1 baseline before `F-103`/`F-105`/`F-106`; live completion is tracked in §3 and §5)*:

| Area | Current Gap (Observed in Code) | Player Impact |
|---|---|---|
| **Camera** | Static `Camera2d` in `src/setup.rs`; only `Z` toggles `0.3×`/`1.4×` in `src/showcase.rs`. No pan, zoom, edge-scroll, or minimap. | Cannot explore maps, frame skirmishes, or micro fights comfortably. |
| **Unit Selection & Orders** | `src/input.rs` right-click only emits `Order::Gather` or `Order::MoveTo` — **no enemy focus-fire**, **no `A`-click Attack-Move binding** (even though `Order::AttackMove` already exists in `src/sim/` from B4 F-048!), no `S` Stop, no `H` Hold Position, no control groups, no shift-queues, no rally points. `selection()` box-drag and double-click do not filter by `PLAYER_FACTION`. Click hitboxes use fixed `unit_size(*k) * 0.5` squares regardless of sprite scale. | Units feel unresponsive; accidental enemy selection; cannot focus-fire or attack-move cleanly; blind building placement (`B`/`N`/`M` at cursor with no ghost preview). |
| **Combat Readability & Juice** | Zero HP bars on units or buildings. **Nothing on screen shows the 2× Nemesis counter** (`fx_nemesis`) — the core mechanic of the game is invisible. No projectiles, beams, muzzle flashes, slashes, hit-flashes, or order confirmation decals. No General aura radius rings or Synthesis bonus indicator. | Battles look like units poking silently until one disappears; players cannot tell *who* counters *whom* or *why* they lost. |
| **Movement & Formations** | `src/sim/mod.rs::movement` moves units directly to exact `dest` with no formation offset or soft separation. | Squads collapse into overlapping stacks during moves and battles. |
| **Map & Terrain** | M3's `TileGrid`, A*, and `FlowField` (`src/sim/pathfind.rs`, F-002) exist and pass tests, yet skirmish and campaign battles run on an empty flat plane (`TileGrid = None`). | Every battle plays out identically in open space — no flanking lanes, chokepoints, or range positioning. |
| **Audio** | Zero sound effects (`assets/art/design/onus_art_handover.md` §5.6). | Attacks, counters, clicks, captures, and victories have no tactile feedback. |
| **HUD & Campaign UX** | Skirmish shows only a plain-text bottom-left `OptionsPanel` (`src/ui.rs`). Campaign map (`src/campaign_view.rs`, F-099 S14) is keyboard-only and resolves AI battles synchronously on the main thread (brief window stalls). | Hard to read economy, production progress, supply, or counter matchups; campaign feels text-heavy rather than interactive. |
| **Strategic Balance** | Open ledger findings: `F-091` (Tollmarch round-2 capital rush, Ashen Reach round-2 fall, absorption snowball, single seed outcome), `F-096`/`F-097` (Forgeborn locked out of diplomacy, Aetherkin dominance, Tollmarch cannot switch sides). | Campaign wars end too fast (~13 rounds) and lack diplomatic tension. |
| **Showcase Pacing** | `src/showcase.rs` starts ~16 s away from contact (`tick 1005`), has no restart (`R`), pause (`Space`), or speed toggle (`[`/`]`). | Hard to iterate and judge art or combat feel live. |

---

## 2. Roadmap Overview (Milestones G1–G4)

Ordered by **player-feel payoff per line of code**, keeping client-only wins decoupled from sim-touching changes so golden replays stay protected until explicitly updated.

```mermaid
flowchart LR
    G1["G1 (P0): Core RTS Controls\n& Camera Responsiveness"] --> G2["G2 (P1): Combat Readability,\nVFX, Separation & Audio"]
    G2 --> G3["G3 (P2): Terrain Maps,\nStances & Smarter AI"]
    G3 --> G4["G4 (P3): HUD, Campaign UX\n& Balance Closure (B5)"]
```

---

## 3. Priority Breakdown

### P0 — Milestone G1: Core RTS Controls, Camera & Responsiveness
*Goal: Make Onus immediately feel like a crisp, responsive modern RTS.*
> **Status (2027-01-01, `gameplay1-controls-fx` / F-103 + `art4-base-resources` / F-105):** Core shipped and critic-hardened (**Done**: `src/camera.rs`, `src/input.rs`, `src/client.rs`, `src/ui.rs`, `src/showcase.rs`, `src/sim/{mod,combat,battle,replay}.rs`, `src/net.rs` protocol v2). `F-105` added virtual-clock `0.5×`/`1×`/`2×` speed, safe `R` with zoom/input reset, Ctrl/Cmd guards, real-time camera drag & click timers, workers excluded from attack orders, `SpawnSlot` used-world determinism, and campaign sheet teardown. Remaining G1 items: minimap, `H` Hold Position, `Shift`-queued orders, building rally points, optional edge scroll, double-click viewport filter, closer showcase spacing.

1. **Skirmish & Battle Camera Controller** *(client-only, zero golden impact)*
   - **Done (`gameplay1-controls-fx`):** Arrow-key panning (scaled by zoom), middle-mouse drag, scroll-wheel zoom (`Line` + macOS `Pixel`), `+`/`-` zoom, `Home` recenter on player General/HQ, clamped battlefield bounds (`src/camera.rs`), transition-only `frame_camera` in `src/campaign_view.rs`.
   - *Remaining:* optional edge scrolling and compact bottom-right clickable **minimap**.
2. **Faction-Filtered Selection & Sprite-Scaled Hitboxes** *(client-only)*
   - **Done (`gameplay1-controls-fx`):** `src/input.rs::selection` filters box-drag and `UnitDefIdx`-aware double-click to `PLAYER_FACTION` units only; single-clicking an enemy selects it in **inspect mode** (crimson outline in `src/ui.rs`). `half_extent` reads `UnitArt::sprite_size` and building sizes.
   - *Remaining:* double-click viewport filter.
3. **Bind Missing RTS Command Staples** *(mostly client-only; 1–2 small additive `Order` variants)*
   - **Done (`gameplay1-controls-fx`):** **`A` + Left-Click → `Order::AttackMove`** (or `AttackTarget` on enemy); **Right-Click Enemy → `Order::AttackTarget`** (additive sim order with F-008 cleanup); **`S` Stop (`Order::Stop`)**; **Control Groups (`Ctrl+1..9` assign, `1..9` recall, double-tap center)** with **`Q`/`W`/`E` alt train keys** (`TRAIN_ALT_KEYS`); **`.` Idle Worker Cycle**.
   - *Remaining:* `H` Hold Position, **`Shift`-Queued Orders**, **Building Rally Points**.
4. **Build Placement Ghost Preview** *(client-only)*
   - **Done (`gameplay1-controls-fx`):** Click-to-place ghost mode with `Esc`/right-click cancel (`src/input.rs`, `src/battle_fx.rs`).
5. **Showcase Ergonomics** *(client-only, `src/showcase.rs`)*
   - **Done (`gameplay1-controls-fx`):** `R` instant battle restart (full state/FX reset), `Space` pause/resume (`TickGate`), `[` / `]` sim speed (`0.5×`/`1×`/`2×` the ticks per second, each still 1/60 s: F-105), `Z` follow/overview toggle yielding to manual pan.
   - *Remaining:* closer starting spacing (~4 s contact).

**G1 Touchpoints:** `src/input.rs`, `src/client.rs`, `src/setup.rs`, `src/ui.rs`, `src/showcase.rs`, `src/camera.rs` (new), `src/sim/mod.rs` + `src/sim/replay.rs` (only for additive `AttackTarget`/`Stop`/`Hold` variants, keeping existing goldens green).

---

### P1 — Milestone G2: Combat Feel, Readability & Counter-Pentagon Juice
*Goal: Make every fight visually loud, readable at battle zoom, and unmistakably driven by the 2× counter-pentagon.*
> **Status (2027-01-01, `gameplay1-controls-fx` / F-103 + F-105 + F-106):** Readability core shipped and critic-hardened (**Done**: zero-entity Gizmos layer in `src/battle_fx.rs`, killing-blow FX and untouched-building HP bars & first hit spark from `F-105`, and roof-scaled building HP bars for baked Step 4 structures from `F-106`). Remaining G2 items: baked sprite-sheet FX (`fx_*`), hit-flash/screen-shake, Synthesis triad indicator, deterministic soft unit separation & formations, and audio SFX.

1. **Floating HP Bars** *(client-only)* — **Done (`gameplay1-controls-fx`):** world-space HP bars above Generals, buildings, selected, and damaged units, segmented ticks for `max >= 160`, and gold aura buff pip (`src/battle_fx.rs`).
2. **2× Nemesis Counter & Craft Combat VFX** *(client-only, driven from per-tick sim diffs)*
   - **Done (`gameplay1-controls-fx`, Gizmos core):** craft-matched attack VFX on `AttackCooldown` rise (`Beam`, `Bolt`, `Slash`, `Slam`), **`NemesisCrit` starburst + rising geometric `2X` glyph**, `HitSpark` on HP drop, and `DeathBurst` on death (`src/battle_fx.rs`).
   - *Remaining:* baked sprite-sheet FX (`assets/sprites/fx/*`), `0.08 s` white hit-flash tint, and subtle micro-hitstop / screen shake on General/HQ death.
3. **Diegetic General Aura Rings & Synthesis Indicator** *(client-only, reading `AuraField`)*
   - **Done (`gameplay1-controls-fx`):** live General aura radius rings + overhead gold buff pip when `AuraField::get(e) != StatBonus::NONE`.
   - *Remaining:* dedicated Synthesis triad indicator.
4. **Order Confirmation Decals & Target Lines** *(client-only)*
   - **Done (`gameplay1-controls-fx`):** expanding order confirmation decals (`Move`, `AttackMove`, `AttackTarget`, `Gather`, `Place`), selected-unit order lines, and `AttackMove`/build-ghost cursor indicators.
5. **Deterministic Soft Unit Separation & Formation Spacing** *(sim-touching — versioned/gated milestone)*
   - Compute deterministic formation grid offsets on group `MoveTo`/`AttackMove` in `apply_commands` so armies spread into readable battle lines instead of stacking on one pixel.
   - Apply gentle deterministic soft push-apart via `SpatialGrid` during `src/sim/mod.rs::movement` (respecting `TileGrid` walkability when active).
6. **Audio Feedback** *(client-only, `assets/art/design/onus_art_handover.md` §5.6)*
   - Selection click, move/attack ack, craft-specific attack SFX (autocannon burst, flak thud, scythe slash, slam, beam hum), distinct **2× Nemesis crunch**, building destruction boom, ley-well capture chime, and subtle victory/defeat sting.

**G2 Touchpoints:** `src/hud.rs` (new), `src/fx.rs` (new), `src/audio.rs` (new), `src/unit_sprites.rs`, `src/ground.rs`, `assets/sprites/fx/*`, `src/sim/mod.rs` (separation/formation only — separate commit with golden re-audit).

---

### P2 — Milestone G3: Tactical Depth, Terrain & Active Agency
*Goal: Turn flat stat-checking into real spatial positioning and moment-to-moment tactical decisions.*

1. **Activate M3 `TileGrid` / A* / `FlowField` in Real Maps** *(sim-touching)*
   - `src/sim/pathfind.rs` is already built and benchmarked (F-002), yet battles run with `TileGrid = None`.
   - Author 3–5 data-driven deterministic map layouts in `assets/data/maps/*.ron`:
     - *Ashland Ridge* (central chokepoint + flanking gullies — favors Bulwarks holding front & Rippers flanking).
     - *Twin Crossings* (two bridges bracketing a central ley-well).
     - *Sunken Courtyard* (pillars providing ranged sight-lines for Arclights).
   - Keep an explicit *Flat Arena* option so existing golden tests remain unchanged.
2. **Active General Signature Ability & Unit Stances** *(sim-touching)*
   - One deterministic tick-cooldown active command per General (`Order::GeneralAbility`, hotkey `E`/`F`) mirroring their identity (e.g., Ley-Warden *Aether Surge*, Forge-Marshal *Bastion Brace*, Brood-Mother *Swarm Frenzy*, Quartermaster *Forced March*, Heir of Vael *Synthesis Overdrive*, Ash-Keeper *Cinder Mending*).
   - Army stance toggle (Aggressive / Hold / Focus Nemesis) giving players tactical leverage without punishing micro.
3. **Smarter Battle AI & Difficulty Tiers** *(sim-touching, `src/sim/ai.rs` + `assets/data/strategies.ron`)*
   - Add tactical micro behaviors inside the deterministic AI: Arclights kite backwards when melee closes; Rippers flank around engaged tanks to hit Arclights; wounded Generals pull back behind frontline units.
   - Expose 3 difficulty presets (*Skirmisher* / *Commander* / *Marshal*) on the pre-match screen by scaling AI think interval & tactical micro flags (pure RON data, no hidden stat cheating).
4. **Skirmish Pacing Presets** *(client + setup)*
   - Keep **Standard** (current 5–8 min tempo, F-029) and add **Blitz** (higher starting Alloy + starting squad + faster opening wave) for quick exciting matches.

**G3 Touchpoints:** `assets/data/maps/*.ron` (new), `assets/data/strategies.ron`, `assets/data/units.ron`, `src/sim/pathfind.rs`, `src/sim/ai.rs`, `src/sim/battle.rs`, `src/setup.rs`.

---

### P3 — Milestone G4: HUD, Campaign UX & Balance Closure
*Goal: Deliver a cohesive, legible game shell and close all open campaign/diplomacy balance findings.*

1. **Visual Command Card & Top Status Bar** *(client-only)*
   - Replace raw bottom-left `OptionsPanel` text with a clean diegetic top bar (Alloy / Biomass / Aether banks + income trend, supply/army count, match clock `m:ss`, pause/speed controls) and bottom-right clickable **Command Card** (icons, costs, hotkeys, production progress bars, queue thumbnails).
   - Add toggleable `F1` / `?` **Counter-Pentagon cheat sheet** overlay showing `Sentinel → Ripper → Arclight → Bulwark → Ravager → Sentinel` with unit silhouettes.
2. **Interactive Campaign Map & Async AI Turns** *(client-only, closing `F-099` Mac items)*
   - Add mouse-clickable cities, roads, and armies in `src/campaign_view.rs` alongside existing keyboard controls (`Tab`, `M`, `R`, `D`, `Enter`).
   - Show clear army strength badges, city fortification pips, diplomatic stance icons, and hover tooltips.
   - Move AI battle resolution off the main thread (`F-099 S16`) with a lightweight `"Resolving round..."` progress badge so turns never freeze the window.
   - Add a **post-battle summary card**: units lost, 2× counter kills, damage dealt, General rank/XP progress.
3. **Close Open Campaign & Diplomacy Balance Findings** *(RON data + AI levers)*
   - **`F-091` (Campaign Pacing & Variance):** add capital garrisons / AI home guard rule, tune road march lengths and absorption handover caps in `assets/data/campaign.ron`, and introduce controlled per-seed map variance so wars exceed 15 rounds and don't always collapse to Tollmarch in round 2.
   - **`F-096` / `F-097` (Diplomacy Balance):** make Forgeborn able to participate on shipped thresholds, eliminate Aetherkin's zero-downside dominance, add real trade-offs / side-switching levers in `assets/data/diplomacy.ron`.
   - **B5 Human Playtest Gate:** run structured human playtests across skirmish and campaign once G1–G2 + balance levers land, and record findings in `FINDINGS.md`.

**G4 Touchpoints:** `src/ui.rs`, `src/hud.rs`, `src/campaign_view.rs`, `src/campaign_client.rs`, `assets/data/campaign.ron`, `assets/data/diplomacy.ron`, `assets/sprites/ui/*`, `FINDINGS.md`.

---

## 4. Architectural Boundary & Golden Replay Safety

| Milestone | Touches `src/sim/`? | Impact on Existing Goldens | Verification Gate |
|---|---|---|---|
| **G1 (Client slice)** — camera, minimap, faction filter, `A`-click `AttackMove`, control groups, build ghost, showcase keys | No | **Zero** | `cargo test --offline`, `clippy -D warnings`, headless input tests, Mac playtest |
| **G1 (Additive orders)** — `AttackTarget`, `Stop`, `Hold` | Yes (additive only) | **Zero** (unused variants never alter existing matches) | Full `cargo test --offline` + new replay round-trip test for each order |
| **G2 (Visuals & Audio)** — HP bars, `fx_nemesis`, craft VFX, aura rings, order decals, SFX | No | **Zero** | Headless client diff tests + `a_battle_plays_the_same_with_and_without_sprites` + Mac feel check |
| **G2 (Separation & Formations)** — soft push-apart & grid offsets | Yes | **Moves movement goldens** (must re-pin once under documented `F-series` entry with critic review!) | Dedicated `F-series` entry, critic audit, updated replay tests |
| **G3 (Terrain, Abilities, Tactical AI)** | Yes (opt-in map/mode keeps Flat Arena golden intact) | Zero on Flat Arena; new tests for terrain/abilities | A* / `FlowField` integration tests + AI micro assertions + balance sim batch |
| **G4 (HUD, Campaign UX & Balance)** | Mostly RON + client | Campaign balance re-pin after `F-091`/`F-096` tuning | `c5_balance`, `c4_balance`, `c6_live`, B5 human playtest sign-off |

---

## 5. Recommended Next Order of Execution

1. **Done (`art1-ley-warden` → `art4-base-resources`, `F-100`–`F-102`, `F-104`, `F-106`):** Art Steps 1–4 & 6 — Ashland ground, all 6 Generals, all 6 Army/Worker units (with Worker gather/drill loop), all 4 Buildings, Alloy Deposit, and Ley-Well (`171` shipped sheets; zero colored squares remain).
2. **Done (`gameplay1-controls-fx` + `F-105` on `art4-base-resources`, `F-103`, `F-105`):** **G1 core + G2 readability core + 13 critic fixes across 3 passes** (camera, faction-filtered selection, RTS orders, build ghost, showcase ergonomics, zero-entity Gizmos HP bars / `2X` Nemesis burst / craft attacks / aura rings / order decals, killing-blow FX, `SpawnSlot` used-world determinism, campaign sheet teardown).
3. **Next — Art Step 5 & G1/G2 Gameplay Polish (Recommended Immediate Track):**
   - **Art Step 5 (Baked FX Sheets):** bake `fx_nemesis` first, then `fx_beam`, `fx_muzzle`, `fx_slash`, `fx_slam`, `fx_hit`, `fx_smoke`, `fx_fire`, `fx_explosion`, `fx_dust` to upgrade the `src/battle_fx.rs` Gizmos stand-in, plus `0.08 s` white hit-flash and General/HQ death shake.
   - **Audio Feedback (`src/audio.rs`, handover §5.6):** selection/order acks, craft weapon SFX, distinct `2×` Nemesis crunch, building destruction boom, ley-well capture chime, victory/defeat stings.
   - **G1 Tail Controls:** clickable bottom-right **minimap**, `H` Hold Position, `Shift`-queued orders, building rally points, optional edge scroll, closer showcase opening spacing (~4 s contact).
   - **Deterministic Soft Unit Separation & Formations** *(dedicated versioned sim milestone with critic audit & golden re-pin)*: formation grid offsets on group moves + `SpatialGrid` soft push-apart.
4. **Following — G3 Tactical Depth & Active Agency:** activate M3 `TileGrid`/`FlowField` in 3–5 RON maps (*Ashland Ridge*, *Twin Crossings*, *Sunken Courtyard*; keeping *Flat Arena* for golden stability), General active signature abilities & stances, tactical battle AI (kiting, flanking, wounded-General pullback) + difficulty tiers, and *Blitz* skirmish preset.
5. **Final — G4 Shell, Art Step 7 & Balance Closure:** visual top status bar + clickable Command Card (`F1` Counter-Pentagon sheet, Step 7 icons/portraits/crests/city markers/campaign map background), mouse-interactive campaign map + async AI battle resolution (`F-099 S16`), close `F-091` & `F-096`/`F-097` balance findings (`campaign.ron`, `diplomacy.ron`), and complete B5 human playtest sign-off.
