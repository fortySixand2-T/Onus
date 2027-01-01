# Onus — Gameplay Improvement Plan

> **Date:** 2026-12-31 · **Status:** Proposal (parallel track alongside 2.5D art pipeline)  
> **Scope:** Client UX, RTS controls, combat feel, tactical terrain, AI depth, and strategic balance across skirmish, showcase, and campaign modes.  
> **Invariant:** `src/sim/` remains strictly render-free, 60 Hz fixed-timestep, and deterministic (`CLAUDE.md`). Stats and balance levers stay in `assets/data/*.ron`.

---

## 1. Executive Diagnosis — Why Gameplay Currently Feels Flat

The simulation core of Onus is rock-solid (deterministic replay, lockstep, counter-pentagon math, nations, three-resource economy, campaign conquest, diplomacy), **but the playable experience is still wired like an M1 technical prototype**:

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

1. **Skirmish & Battle Camera Controller** *(client-only, zero golden impact)*
   - Add `WASD` / arrow-key panning, middle-mouse drag, optional edge scrolling, scroll-wheel zoom clamped to battlefield bounds, and `Space`/`Home` jump to HQ.
   - Replace static `Camera2d` in `src/setup.rs` and enhance `src/campaign_view.rs` battle camera (`follow_or_overview` stays available in showcase).
   - Add a compact bottom-right clickable **minimap** showing ground bounds, HQs, ley-wells, friendly/enemy dots, and current camera viewport box.
2. **Faction-Filtered Selection & Sprite-Scaled Hitboxes** *(client-only)*
   - `src/input.rs::selection`: filter box-drag and double-click type-select to `PLAYER_FACTION` units only. Single-clicking an enemy selects it in **inspect mode** (red outline, shows stats/HP, cannot receive orders).
   - Update `half_extent` to read from `UnitArt` (`size` / shadow footprint) so `144 px` Generals and `96 px` ordinary units click accurately.
   - Double-click type-select filters to visible viewport (as noted in `src/input.rs` comment once panning lands).
3. **Bind Missing RTS Command Staples** *(mostly client-only; 1–2 small additive `Order` variants)*
   - **`A` + Left-Click → `Order::AttackMove`:** already implemented in `src/sim/` (B4 F-048) for AI — wire human cursor targeting mode in `src/input.rs` immediately!
   - **Right-Click Enemy → `Order::AttackTarget`:** additive sim order so players can focus-fire key enemies (e.g., sniping Arclights with Rippers or targeting a wounded General) instead of right-clicking the ground beneath them.
   - **`S` Stop / `H` Hold Position:** additive lightweight orders/states so units hold chokepoints or cancel unwanted chases.
   - **Control Groups (`Ctrl+1..9` assign, `1..9` recall, double-tap center):** remap building train keys from `Digit1..3` (`src/client.rs::TRAIN_KEYS`) to a `Q`/`W`/`E` grid so number keys are free for armies.
   - **`Shift`-Queued Orders:** client-side waypoint/command queue advancing when units become idle (keeps `src/sim/` minimal).
   - **`.` Idle Worker Cycle** & **Building Rally Points** (right-click while a building is selected sets spawn destination).
4. **Build Placement Ghost Preview** *(client-only)*
   - Replace blind hotkey placement (`B`/`N`/`M` at cursor) with click-to-place ghost mode showing valid/invalid footprint, Alloy cost, and hotkey cancel (`Esc` / right-click).
5. **Showcase Ergonomics** *(client-only, `src/showcase.rs`)*
   - Add `R` instant battle restart, `Space` pause/resume, `[` / `]` sim speed (`0.5×` / `1×` / `2×`), and closer starting spacing so first contact happens in ~4 s instead of ~16 s.

**G1 Touchpoints:** `src/input.rs`, `src/client.rs`, `src/setup.rs`, `src/ui.rs`, `src/showcase.rs`, `src/camera.rs` (new), `src/sim/mod.rs` + `src/sim/replay.rs` (only for additive `AttackTarget`/`Stop`/`Hold` variants, keeping existing goldens green).

---

### P1 — Milestone G2: Combat Feel, Readability & Counter-Pentagon Juice
*Goal: Make every fight visually loud, readable at battle zoom, and unmistakably driven by the 2× counter-pentagon.*

1. **Floating HP Bars** *(client-only)*
   - Crisp world-space HP bars (`src/hud.rs` or `src/ui.rs`) drawn above: Generals (always), HQs/buildings (always or when damaged), selected units (always), and any damaged unit.
   - Segmented tick marks for high-defense/high-HP pools (Bulwarks, Ravagers, HQs) + brief red/white damage-drain trail.
2. **2× Nemesis Counter & Craft Combat VFX** *(client-only, driven from per-tick sim diffs)*
   - Bake and play the sheets specified in `assets/art/design/onus_art_handover.md` §5.4:
     - **`fx_nemesis`** (top priority): bold shield-shatter burst + floating **`"2×!"`** / counter callout on every Nemesis hit (Arclight→Bulwark, Bulwark→Ravager, Ravager→Sentinel, Sentinel→Ripper, Ripper→Arclight).
     - **`fx_beam`**: continuous violet-white laser stretched from Arclight to target.
     - **`fx_muzzle` / `fx_slash` / `fx_slam` / `fx_hit`**: craft-matched hit tells triggered on `AttackCooldown` rise + `Target` position.
     - Brief white hit-flash tint on damaged sprites (`0.08 s`) and subtle micro-hitstop / screen shake on General death & HQ destruction.
3. **Diegetic General Aura Rings & Synthesis Indicator** *(client-only, reading `AuraField`)*
   - Translucent tinted ground ellipse showing each General's live aura radius (wider when ranked up!).
   - Subtle overhead buff pip/icon on units currently boosted by an aura or House Vael's mixed-army Synthesis triad bonus.
4. **Order Confirmation Decals & Target Lines** *(client-only)*
   - Short expanding green chevron on `MoveTo`, red pulsing reticle on `AttackMove`/`AttackTarget`, amber ring on `Gather`.
   - Holding `Shift` or selecting units draws thin faded path/target lines so players know where squads are committed.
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

1. Finish **Step 3 art (`art3-army`)** (`F-100 S6` fix + `_team` layer + `bulwark` & `ripper` sprites).
2. Land **G1 quick wins** right alongside ongoing unit art (`sentinel`, `ravager`, `arclight`, `worker`):
   - Camera pan/zoom + showcase `R`/`Space`/speed + faction-filtered selection + `A`-click `AttackMove` + right-click `AttackTarget` + build placement ghost.
3. Land **G2 readability core** (`fx_nemesis` 2× counter flash + HP bars + General aura rings + order decals) — this single step yields the biggest perceptual jump in gameplay quality.
4. Land **G2 separation/formations + audio**, followed by **G3 terrain maps** and **G4 HUD + `F-091`/`F-096` balance closure**.
