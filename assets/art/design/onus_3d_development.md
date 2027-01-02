# Onus: developing 3D units

2026-12-31 · Companion to [the art handover](onus_art_handover.md) *(Updated 2027-01-01 through Step 5 / F-107)*

## The approach: model in 3D, play in 2D

Each unit is modelled and animated in Blender, then rendered from a fixed 55° camera into sprite sheets. The game draws the sheets, so units have depth, lighting and eight facings while the map stays flat.

This suits Onus for three reasons:

- **The rules don’t change.** Ranges stay true circles, mouse picking still works, and replays and lockstep are unaffected.
- **Units are small on screen.** The Ley-Warden is about 45 px tall at battle zoom, where real-time 3D detail would be lost.
- **The models keep their value.** The same Blender files can feed a real-time 3D version later.

Real-time 3D is worth its cost only if you want a camera that rotates or tilts, or close-ups during play. It would need a 3D camera, new mouse picking, lights and terrain in the client. The simulation could stay as it is.

## The pipeline, from model to match

1. **Model** in Blender: separate moving parts, pivots at the joints.
2. **Animate** in Blender: four clips, 8 frames each, hit on frame 4.
3. **Bake** with `bake_sprites.py`: render 8 directions into sprite sheets.
4. **List** in `unit_sprites.ron`: one line per unit with its cell, size, ranks and shadow.
5. **Judge in the game** with `cargo run`: does it read at battle zoom? If not, go back to step 2,
   adjust and rebake. If so, start the next unit with the same camera, light and scale.

All **six Generals**, **all six ordinary units** (`bulwark`, `ripper`, `sentinel`, `ravager`, `arclight`, `worker`), and **all six buildings & resource nodes** (`building_hq`, `building_foundry`, `building_gene_vats`, `building_aether_spire`, `node_alloy`, `node_ley_well`) have completed all steps: animated `.blend` files, **171 shipped RGBA sheets** (`72` General + `48` unit + `50` base/resource + `1` Ashland ground at `80 px/m`, zero cropping), and live entries in `assets/data/unit_sprites.ron` and `assets/data/base_sprites.ron` (`FINDINGS.md`, F-100 S9–S10, F-101, F-102, F-104, F-106). No coloured squares remain on the battlefield.

## Model it so it can move

Make every moving part a separate object with its pivot at the joint. Legs, arms, turrets and rings then only need to rotate, so no skeleton or skin weights are required.

| Setting | Value |
| --- | --- |
| Scale | 1 metre in Blender = 20 map units |
| Position | feet on Z = 0, centred on the origin |
| Front | faces -Y; the character’s left is +X |
| Height | ordinary units 1.05–2.05 m; Generals 2.2–2.8 m |
| Sprite cell | ordinary units 256 px; Generals 384 px *(at 80 px/m)* |
| Floor or plinth | none; the game draws the shadow |

Design for the size it will be seen at:

- **Outline first.** It should be recognisable as a solid black shape at 20 px per metre.
- **Exaggerate depth.** The Ley-Warden looks thin from the side, so give new units a strong side view.
- **Keep thin parts thick.** Rings, blades and staves disappear first.
- **Put team colour on top-facing surfaces**, because the camera looks down.
- **Turn glow down.** Sprites have no bloom, and strong violet clips to pink. The Ley-Warden uses 42% of its original glow.

The six General models each have one body mesh and one weapon mesh, so they must be split before they can move. Their builder scripts and shared shape helpers (`kit.py`) are in `assets/art/blender/onus-generals/builders/`.

## Animate four clips of eight frames

Every unit needs `idle`, `move`, `attack` and `death`, each exactly 8 frames long.

| Clip | Speed | Loops | What must read |
| --- | --- | --- | --- |
| `idle` | 6 fps | yes | breathing, hovering or engine shake |
| `move` | 12 fps | yes | weight: a slow stomp or a fast sprint |
| `attack` | 15 fps | no | frames 1–3 wind up, **frame 4 hits**, 5–8 recover |
| `death` | 12 fps | no | it falls and the glow goes out; frame 8 is the wreck |

The game deals damage in a single instant and shows frame 4 at that moment. A hit drawn on any other frame will look out of step.

### Set up the Blender file

The bake script expects three things:

1. An empty object named `root`, with no animation, that everything hangs under. The script turns it to get the eight directions.
2. A timeline marker on the first frame of each clip, named after the clip. The Ley-Warden’s start at frames 1, 11, 21 and 31.
3. A custom property `layer` on every mesh: `base` for the figure, `r1` or `r2` for a General’s rank upgrades.

### Make the motion read

- **Push poses further than feels natural.** At 45 px, small movements disappear.
- **Let loose parts lag.** Cloth, tails and floating pieces should follow the body slightly late.
- **Close the loops.** Frame 8 should lead into frame 1 without repeating it.
- **Add one strong shape on the hit**, such as the Ley-Warden’s flash where the staves cross.

`animate_focus.py` is the worked example. It splits the Ley-Warden into parts, poses each clip and saves `general_focus_anim.blend`. You can retouch that file by hand, but running the script again overwrites your edits.

The other five Generals each have their own `animate_<name>.py`, built on shared helpers in `anim_kit.py`. Start a new unit from one of those.

## Bake it and add it to the game

A unit appears in the game once its sheets are baked and it has one line in `unit_sprites.ron`. No Rust code is needed for a unit that uses the four standard clips.

### 1. Bake the sheets

Run this from `assets/art/blender/onus-generals/anim/`, one clip at a time. Parallel bakes were killed on the Mac, probably for lack of memory.

```bash
blender -b general_focus_anim.blend -P bake_sprites.py -- general_focus 384 attack
```

The values after `--` are the unit’s id, the cell size in pixels and the clip. Leave the clip out to bake all four in turn.

Each finished sheet prints a `BAKED` line with its margin. If a line says `CROPPED`, something touched the cell’s edge: pull the pose in or use a larger cell.

### 2. Check the files

Sheets are saved as `assets/sprites/<id>/<id>_<clip>.png`, with `_r1` and `_r2` versions for a General’s ranks. Each has 8 frames across and 8 directions down: S, SE, E, NE, N, NW, W, SW.

Use the exact id from `units.ron`: `ripper`, not `unit_ripper`.

### 3. List the unit

Add a line to `units` in `assets/data/unit_sprites.ron`. The first line below is the Ley-Warden’s; the second is an example for the Ripper, whose shadow size is a guess to tune by eye.

```rust
(unit: "general_focus", ranks: 2, cell_px: 384, size: 144.0, shadow: (51.0, 27.0)),
(unit: "ripper", ranks: 0, cell_px: 256, size: 96.0, shadow: (36.0, 18.0)),
```

- `ranks` is the number of rank layers: 2 for Generals, 0 for ordinary units.
- `size` is the cell’s width on the map. At `80 px/m`, `cell_px / 4` is `1.0×` modelled scale; `144.0` (Generals) and `96.0` (ordinary units) draw at **`1.5×`** so figures stay readable at battle zoom (`FINDINGS.md`, F-100 S9).
- `shadow` is the width and height of the soft oval underneath.

### 4. Look at it

```bash
cargo run --bin onus -- showcase
```

*(The repo defines three binaries — `balance`, `netpeer`, and `onus` — so pass `--bin onus`.)*

The showcase opens close up on the Ley-Warden, with Bulwarks and Sentinels around it. Press Z for battle zoom and T to order a retreat. See the other Generals in campaign battles with `cargo run --bin onus -- campaign`, and ordinary units in a normal match with `cargo run --bin onus`.

## Check each unit before starting the next

- [ ] Recognisable at battle zoom, not only close up
- [ ] Not confusable with another unit of the same craft
- [ ] Faces the right way in all eight directions
- [ ] Loops have no visible jump, and nothing is cropped
- [ ] The hit lands as the enemy takes damage
- [ ] Death leaves a dark wreck on the ground
- [ ] The full test suite passes on the Ubuntu box

### If something looks wrong

| What you see | Likely cause |
| --- | --- |
| The unit is still a coloured square | a sheet is missing or misnamed, or the unit isn’t listed |
| Every unit is a coloured square | `unit_sprites.ron` has an error; the terminal names it |
| The bake stops with a `layer` error | a mesh has no `layer` property |
| Glow looks pink or white | emission is too strong |
| No assets load when you run the built program directly | start it with `cargo run`, or set `BEVY_ASSET_ROOT` to the repo folder |

### Known limits

- ~~**Trainable units need one fix first.**~~ **Resolved (2026-12-31, F-102):** `SpawnSlot` + `SimBatch` + `SimOrderKey` decouple same-tick `SimId` numbering and sim iteration order from ECS generations and client entity recycling (104/104 golden tests unchanged).
- ~~**Team colour isn’t drawn yet.**~~ **Shipped (2026-12-31, F-102):** units with `team: true` in `unit_sprites.ron` load `_team` sheets tinted dynamically by `nations.ron` `accent` (falling back to `SIDE_COLORS`).
- **A unit’s first strike has no wind-up**, because nothing in the game announces it.
- ~~**Coloured squares can overlap sprites** until every unit has art.~~ **Resolved (2027-01-01, F-104, F-106):** all 12 units/Generals and all 6 buildings & resource nodes ship with baked RGBA sprite sheets; zero coloured squares remain on the battlefield.
- ~~**Buildings and resources aren’t supported yet.**~~ **Resolved (2027-01-01, F-106):** `src/base_sprites.rs` + `assets/data/base_sprites.ron` drive all 4 buildings (`idle`/`work`/`damaged`/`critical`/`ruin` + `_team`), Alloy deposits (`full`/`half`/`low`/`empty`), and ley-wells (`idle`/`held`/`contested` + tinted rune `_team`).
- **A General is briefly a coloured square when a battle starts.** Sheets load only when a unit takes the field and are freed afterwards, because all 72 together would need 2.5 GiB of graphics memory (`FINDINGS.md`, F-100 S11).

## What to build next

Steps 1, 2, 3, 4, 5, and 6 are complete (**181 shipped sheets**; zero coloured squares remain, and all 10 combat/environment FX sheets, hit-flash, and death shake are live — see `FINDINGS.md`, F-100 through F-107). Next up is **Step 7 (Polish & Interface)**.

1. ~~**Ground:**~~ **Done (2026-12-31, F-101):** seamless `512 × 512` Ashland tile (`assets/sprites/ground/ashland.png`), placeholder oval shadows, foreshortened `SIDE_COLORS` rings, and unified Y-sorting (`src/ground.rs`).
2. ~~**Army:**~~ **Done (2027-01-01, F-102, F-104):** all 6 ordinary units (`bulwark`, `ripper`, `sentinel`, `ravager`, `arclight`, `worker`) animated, baked (`256 px`, `base` + `_team`), and wired with Worker gather/drill looping.
3. ~~**Base:**~~ **Done (2027-01-01, F-106):** HQ, Foundry, Gene-Vats, Aether Spire, Alloy deposit and ley-well (`50` single-row sheets, `src/base_sprites.rs`).
4. ~~**Effects (Step 5):**~~ **Done (2027-01-01, F-107):** 10 single-row 8-frame RGBA FX sheets (`fx_nemesis`, `fx_beam`, `fx_muzzle`, `fx_slash`, `fx_slam`, `fx_hit`, `fx_smoke`, `fx_fire`, `fx_explosion`, `fx_dust`), `src/fx_sprites.rs`, `0.08 s` white hit-flash, and zero-drift General/HQ death shake.
5. ~~**The other five Generals.**~~ **Done (2026-12-31, F-100 S10):** all 6 Generals are animated, baked (`384 px`), and wired in `unit_sprites.ron`.
6. **Polish & Interface (Step 7):** unit/building/resource icons, General portraits, nation crests, city markers, campaign map background, low scenery props, and audio SFX (`onus_art_handover.md` §5.5–5.6).

Concepts and image prompts for the buildings, resources, ground and effects are in `assets/art/design/onus_art_handover.md`.

### Decisions to make

- [x] **Unit size:** keep the Ley-Warden at modelled scale, or draw it 1.5× larger?

  Decided (2026-12-31, F-100 S9): **1.5×** (`size: 144.0`, `shadow: (51.0, 27.0)`), rebaked at `2×` density (`80 px/m`, `384 px` cells, `filter_size: 1.4`) to stay crisp on Retina displays.
- [x] **Look:** are the camera angle, glow and animation speeds right?

  Settled across all 171 baked sheets (2027-01-01, F-100–F-106): 55° ortho at `80 px/m`, `filter_size: 1.4`, calibrated glow (42% baseline), `6`/`12`/`15`/`12` fps unit clips, `1.5×` unit/General draw scale, and `1.0×` base/resource draw scale.
