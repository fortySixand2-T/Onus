# Onus art handover: 2.5D look, animation, and the objects still to make

Written 2026-12-28 for whoever makes the art, by hand or with an image/3D tool. You don't need to
read the code. Sections 1–4 are the rules, section 5 is what to make, section 6 is the order.

Companion files: [generals](onus_generals_design.md) · [units](onus_units_design.md) ·
[General models](onus_generals_3d_assets.md). Where they disagree with this file on scale, export or
animation, **this file wins**.

---

## 1. The plan in one minute

**Model in 3D, play in 2D.** Each object is modelled and animated in Blender, then rendered from a
fixed 55° camera into sprite sheets ("baking"). The game draws those sheets. This gives depth,
lighting and turning units, without rebuilding the game around a 3D camera.

| | Today | After this |
|---|---|---|
| Units | coloured squares | animated, facing 8 directions |
| Buildings | one coloured square | sculpted, with working and damaged states |
| Ground | empty | textured, with shadows under everything |
| Game rules, replays, netcode | – | **unchanged** |

The models stay valid if the game ever goes fully 3D, so none of this work is thrown away.

**What exists:** all 6 Generals (`384 px`, 72 sheets), all 6 ordinary units (`256 px`, 48 sheets with `_team`), **all 4 buildings + Alloy deposit + ley-well** (`50` single-row sheets, `src/base_sprites.rs`), and seamless Ashland ground (`171` shipped sheets total; F-100 S9–S10, F-101, F-102, F-104, F-106). **No coloured squares remain.**
**What's missing:** baked effect sheets (Gizmos stand-in shipped in `src/battle_fx.rs`), icons, sound.

---

## 2. Art direction

- **Style:** chunky, bevelled tabletop miniatures. Big shapes and few small details: most things
  appear 20–90 px wide.
- **Three crafts, three shape languages.** You should know the craft from the outline alone.

| Craft | Shapes | Materials | Glow | Used by |
|---|---|---|---|---|
| **Machine** | boxes, hexagons, rivets | dark iron, brass | amber `#F5A623` | Foundry, Bulwark, Sentinel, Alloy |
| **Flesh** | curves, ribs, sacs, thorns | green chitin, bone | acid lime `#5CE639` | Gene-Vats, Ripper, Ravager |
| **Energy** | floating shards, rings, symmetry | alabaster, light gold | violet `#8C42F5` | Aether Spire, Arclight, ley-wells |

- **Glow means "alive or working".** Damaged things flicker and dead things go dark.
- **Ground stays dull.** Low contrast, no glow, so units always stand out.
- **Team colour goes on top-facing surfaces**, because the camera looks down.

### Nation colours

These are linear RGB values from `assets/data/nations.ron`. Blender colour fields take them as they are.

| Nation | Main | Accent | Character |
|---|---|---|---|
| House Vael | ash grey (0.45, 0.42, 0.40) | ember (0.95, 0.45, 0.15) | burned, patched, all three crafts |
| Forgeborn | iron (0.35, 0.33, 0.30) | brass (0.80, 0.62, 0.25) | heavy, zealous |
| Verdant | green (0.30, 0.55, 0.25) | bone (0.90, 0.87, 0.75) | grown, not built |
| Aetherkin | violet (0.55, 0.35, 0.80) | white (0.95, 0.95, 1.00) | calm, precise |
| Tollmarch | gold (0.85, 0.70, 0.20) | blue (0.20, 0.40, 0.85) | rich, banners |
| Ashen Reach | charcoal (0.20, 0.20, 0.22) | red (0.80, 0.15, 0.12) | cracked, monastic |

**Use the accent for the team-colour parts.** Several main colours are similar dark greys.

---

## 3. Technical rules

### Scale and camera

| Setting | Value |
|---|---|
| Scale | 1 metre = 20 game units |
| Bake resolution | 80 px per metre (4 px per game unit, 2× Retina density; updated from 40 px/m in F-100 S9) |
| Camera | orthographic, 55° above the horizon, never moves |
| Model position | feet on Z = 0, centred on the origin, front facing **-Y** |
| Light | one sun from the upper left, plus soft fill; the same for every asset |
| Background | transparent; no plinth, no floor |

**Size limits come from the rules.** Workers deposit within 48 units of an HQ's centre, and Rippers
attack from 40 units. A building much wider than the table below would have units standing inside it.

| Object | Footprint | Height | Sprite cell |
|---|---|---|---|
| Units and Worker | per the unit design file | 1.05–2.05 m | 256 × 256 |
| Generals | as modelled | 2.2–2.8 m | 384 × 384 |
| HQ | 4.4 m | 4.0 m | 640 × 640 |
| Foundry | 3.6 m | 3.4 m | 512 × 512 |
| Gene-Vats | 3.6 m | 2.6 m | 512 × 512 |
| Aether Spire | 3.0 m | 4.8 m | 512 × 512 |
| Alloy deposit | 2.6 m | 1.4 m | 384 × 384 |
| Ley-well | 3.0 m | 2.2 m | 384 × 384 |

**Where the origin sits in the cell:** centred left to right, and one third of the way up from the
bottom. The six Generals were measured in all 8 directions and fit this in their current pose. A wide
weapon swing may not, so check the attack frames.

### Sprite sheets

One PNG per action. **Columns are frames, rows are directions.** Rows from the top, as seen on
screen: S (facing the viewer), SE, E, NE, N, NW, W, SW. Don't mirror: most designs are asymmetric.
Buildings and resources have one row only.

### Layers

Bake each layer with the same camera and cell so they stack exactly. While baking an upper layer,
keep the rest of the model as a **holdout**, so hidden parts stay hidden.

| Layer | File ending | Contents |
|---|---|---|
| Base | *(none)* | everything except the layers below |
| Team | `_team` | team-colour parts only, in **light grey**; the game tints them |
| Rank 1, Rank 2 | `_r1`, `_r2` | Generals only: the existing upgrade parts |
| Shadow | *(don't bake)* | the game draws a soft oval |

Generals have no team-colour parts and don't need them. A coloured ground ring shows the side.

### Names and folders

```text
assets/models/<name>.glb                      game-ready model
assets/art/blender/<set>/<set>.blend          editable source
assets/sprites/<name>/<name>_<action>.png     base sheet
assets/sprites/<name>/<name>_<action>_team.png
```

Lowercase with underscores, using the exact ids in `units.ron` for units: `ripper`, `general_focus`, `building_hq`,
`building_foundry`, `building_gene_vats`, `building_aether_spire`, `node_alloy`, `node_ley_well`.
Example: `assets/sprites/ripper/ripper_move.png`.

### Building models that can move

**Make every moving part a separate object, with its pivot at the joint.** Legs, arms, turrets, jaws
and rings then just rotate. No skeleton or skin weights are needed at this size, and it suits
the miniature look.

The current Generals don't meet this yet: each is one body mesh plus one weapon mesh, and the weapon
pivots at the floor, not the hand. The builder scripts are where to split them.

---

## 4. Animation

### Actions

All sheets are 8 frames per direction. Speeds are starting points.

| Action | Speed | Loops | What must read |
|---|---|---|---|
| `idle` | 6 fps | yes | breathing, hovering, engine shake |
| `move` | 12 fps | yes | weight: slow stomp or fast sprint |
| `attack` | 15 fps | no | **frame 4 is the hit**; 1–3 wind up, 5–8 recover |
| `death` | 12 fps | no | falls, glow goes out; last frame is the wreck |
| `gather` | 12 fps | yes | Worker only: drill on the ore |
| `idle_loaded`, `move_loaded` | as above | yes | Worker only: ore in the hopper |

The game deals damage in one instant, so the hit must be on frame 4 for every unit. At 15 fps an
attack lasts about half a second, which fits inside the fastest attack rate in the game.

### Motion per character

| Character | Move | Attack |
|---|---|---|
| Bulwark | diagonal pairs of legs, body barely moves | both cannons kick back |
| Sentinel | long bouncy strides | barrels spin, alternate recoil |
| Ripper | low sprint, tail counter-swings | double scythe lunge |
| Ravager | knuckle-walk, shoulders roll | two-fisted overhead slam |
| Arclight | tilts forward and glides | rings line up, core flares |
| Worker | treads roll, body jiggles | *(never attacks)* |
| Heir of Vael | striding, glaive tilted | wide glaive sweep |
| Forge-Marshal | heavy stomp, smoke puffs | hammer drop |
| Brood-Mother | leg pairs ripple | twin scythe stab |
| Ley-Warden | glides, robe trails | staves cross, flash |
| Quartermaster | chariot banks | points baton, chariot jolts |
| Ash-Keeper | slow walk, brazier swings | staff slam, embers |

**Start with the Ley-Warden.** It floats, so it needs no walk cycle, and it will prove the whole
pipeline with the least work. The Quartermaster is the next easiest.

---

## 5. Objects to create

Each entry has a concept and a prompt. For concept images, paste the **style block** first, then the
object's prompt.

> **Style block:** Chunky bevelled tabletop-miniature game asset, stylised PBR, large readable
> shapes, few tiny details. Three-quarter view from 55 degrees above, front facing the viewer. Single
> object, centred, whole object visible, plain dark grey background. No text, no characters, no
> scenery. Must be recognisable as a solid black silhouette.

### 5.1 Buildings

Every building needs these states:

| State | When | Look |
|---|---|---|
| `idle` | standing | slow glow pulse, 8 frames |
| `work` | training a unit | clear motion, 8 frames |
| `damaged` | below 2/3 health | cracks, a missing panel, flicker, 8 frames |
| `critical` | below 1/3 health | broken outline, mostly dark, 8 frames |
| `ruin` | destroyed | low rubble, no glow, 1 frame |

Damage matters: in the campaign a city's buildings stay damaged between rounds. Smoke and fire are
separate effects, so don't model them. Buildings appear instantly in the rules, so a short
rise-from-the-ground effect in the game is enough. No construction model is needed.

#### HQ (`building_hq`), top priority

Losing it loses the match, so it must be the most important-looking thing on screen.

- **Outline:** a squat, eight-sided keep with one tall central beacon. No other building has both.
- **Parts:** stepped stone-and-iron base; four corner buttresses; a wide front gate for Workers; an
  ore chute on one side; the beacon on top.
- **Neutral by craft:** every nation uses it, so avoid strong Machine, Flesh or Energy shapes.
- **Team colour:** roof panels, gate banner, beacon collar.
- **Motion:** beacon turns; when working, the gate opens and light spills out.

> **Prompt:** A squat octagonal fortress keep, stepped stone and dark iron base, four thick corner
> buttresses, one wide arched front gate, an ore chute on the side, a tall central beacon tower with a
> glowing warm white lantern. Broad flat light grey roof panels reserved for team colour.

**Optional later: nation crowns.** Swap only the beacon top, not the whole building.

| Nation | Crown |
|---|---|
| House Vael | broken crown of floating ember shards |
| Forgeborn | brass anvil and twin stacks |
| Verdant | bone horns around a glowing sac |
| Aetherkin | floating violet crystal in a gold ring |
| Tollmarch | golden armillary sphere and pennants |
| Ashen Reach | iron brazier with a crimson flame |

#### Foundry (`building_foundry`): Machine

- **Outline:** a heavy box with **two leaning chimneys** and a sloped front ramp.
- **Parts:** riveted hall, furnace mouth, chimneys, overhead hammer, side gear.
- **Team colour:** roof plates and chimney bands.
- **Motion:** hammer falls, gear turns, furnace flares on each strike.

> **Prompt:** A blocky dark iron foundry with riveted plates and brass trim, two thick leaning
> chimneys at the back, a glowing amber furnace mouth above a sloped front ramp, a large drop hammer on
> an overhead frame, one big exposed gear on the side. Flat light grey roof plates for team colour.

#### Gene-Vats (`building_gene_vats`): Flesh

- **Outline:** **three round pods in a rib cage**, low and wide. The only building with no straight lines.
- **Parts:** root-like base, three vats of different sizes, curved bone ribs, a front birthing opening.
- **Team colour:** shell plates over the top of each vat.
- **Motion:** vats swell in turn; when working, a dark shape twitches in the largest and the opening
  flexes. These also grow Biomass, so they should always look alive.

> **Prompt:** A low organic hatchery, three bulbous translucent vats of different sizes glowing acid
> lime, held in a cage of curved ivory bone ribs, dark green chitin base spreading into thick roots, a
> round muscular opening at the front. Smooth light grey shell plates on top of each vat for team colour.

#### Aether Spire (`building_aether_spire`): Energy

- **Outline:** **tall and thin, with a visible gap** where the upper half floats. The tallest building.
- **Parts:** round stepped base, split lower spire, large floating crystal, one tilted gold ring, three
  small orbiting shards.
- **Team colour:** outer faces of the lower spire and the top step.
- **Motion:** crystal bobs, ring turns; when working, the ring speeds up and light climbs the spire.
- Keep the ring thick. Thin ones vanish at game size.

> **Prompt:** A tall slender arcane spire on a round stepped alabaster base, lower half split into two
> tapered white and gold prongs, a large faceted violet crystal floating in the gap above them, one
> thick tilted gold ring around the crystal, three small floating shards. Light grey outer faces for
> team colour.

### 5.2 Resources

#### Alloy deposit (`node_alloy`)

- **Outline:** a cluster of angular metal slabs bursting from dark rock.
- **Colour:** gold metal, matching the ore in the Worker's hopper. No team colour.
- **States:** `full`, `half`, `low`, `empty`, one still frame each. The pile must visibly shrink. The
  game adds sparkles.

> **Prompt:** A cluster of chunky angular golden metal crystals and slabs bursting out of cracked dark
> grey rock, wide low mound, one tallest slab in the centre, small nuggets around the base.

#### Ley-well (`node_ley_well`)

A wound in the ground that both sides fight over. This is what tore open in the Rupture, so it should
look beautiful and slightly wrong.

- **Outline:** a broken stone ring around a glowing pit, with rock shards floating above.
- **Team colour:** rune stones in the ring. They show the holder.
- **States:** `idle` (nobody: slow violet pulse), `held` (steady column of light), `contested`
  (flickering, shards shake). 8 frames each.
- The game draws the capture circle, so don't model it.

> **Prompt:** A broken ring of ancient carved stones around a glowing violet fissure in the ground,
> light rising from the pit, five jagged rock shards floating above it, cracks spreading outward. Smooth
> light grey rune faces on the ring stones for team colour.

**Biomass has no object on the map.** It grows inside the HQ and Gene-Vats.

### 5.3 Ground and scenery

Scenery is **decoration only**: the shipped match has no obstacles, and units walk straight through
it. Keep props low and small, and don't make cliffs, walls or rivers that look like they block.

| Set | Ground tile (512 × 512, seamless) | Props (3–5 each, under 0.6 m) |
|---|---|---|
| **Ashland** *(first)* | grey-brown ash and dry earth | burnt stumps, stones, broken fence posts |
| Ironfield | packed dirt, rust stains | scrap, bent pipes, old gears |
| Greenrot | moss and dark soil | fungus, roots, half-buried bones |
| Leyglass | pale dust, faint veins | dull crystal stubs, cracked tiles |
| Rupture scar | black cracked rock | leaning shards, melted ruins |

> **Prompt (ground):** Seamless tileable top-down ground texture of dry grey-brown ash and cracked
> earth, soft even lighting, low contrast, no shadows, no objects, no repeating focal point.

Paint tiles from straight above. Only props are baked at 55°.

### 5.4 Effects

Small sheets on transparent backgrounds, one row of 8 frames. Make glow in white where possible so
the game can tint it.

| File | Cell | Use |
|---|---|---|
| `fx_muzzle` | 64 | Bulwark, Sentinel |
| `fx_slash` | 128 | Ripper, blade Generals |
| `fx_slam` | 128 | Ravager, hammer Generals |
| `fx_beam` | 64, tiles sideways | Arclight, stretched to its target |
| `fx_hit` | 64 | any hit |
| `fx_nemesis` | 128 | the 2× counter hit: bigger, unmistakable |
| `fx_smoke`, `fx_fire` | 64 | damaged buildings |
| `fx_explosion` | 256 | building destroyed |
| `fx_dust` | 64 | heavy feet, building placed |

`fx_nemesis` matters most. **Done (2027-01-01, F-107):** all 10 single-row 8-frame RGBA FX sheets are generated in `assets/sprites/fx/` and driven by `src/fx_sprites.rs`, paired with the rising `2X` glyph, `0.08 s` white hit-flash, and General/HQ death camera shake (`src/battle_fx.rs`, `src/camera.rs`).

### 5.5 Interface and campaign

| Item | Size | Notes |
|---|---|---|
| Unit and building icons | 128 × 128 | front view, plain dark background |
| Resource icons (3) | 64 × 64 | gold slab, lime droplet, violet shard |
| General portraits (6) | 512 × 512 | crop from the existing concept images |
| Nation crests (6) | 256 × 256 | simplified HQ crowns, max three colours |
| City markers (3) | 96 × 96 | small, large, capital; tinted by owner |
| Campaign map background | 2048 × 1536 | parchment or ash relief; no city names, roads or borders |

The campaign map is text-only today, so its art comes last. The game already holds positions for all
16 cities: Cinderhold in the centre, Forgeborn north, Verdant south, Aetherkin east, Tollmarch
north-west, Ashen Reach west and south-west.

### 5.6 Sound

None exists. When visuals settle, start with: select, move order, one attack and one death per craft,
building placed, building destroyed, well captured, victory, defeat.

---

## 6. Order of work

Finish each step before the next. Each one leaves the game looking better than before.

**Steps 1, 2, 3, 4, 5, and 6 are complete** (181 shipped sheets; zero coloured squares remain, and all 10 FX sheets + hit-flash + death shake are live — see `FINDINGS.md`, F-100 through F-107). **Next up:** Step 7 (Polish — icons, portraits, crests, campaign map art, props, and sound).

| Step | Art | Game code | Done when |
|---|---|---|---|
| **1. Prove it** | ~~Ley-Warden: `idle`, `move`, `attack`, `death`~~ *(done, 2026-12-31, F-100)* | ~~bake script; sprite player with 8 directions~~ *(done)* | it glides, turns and attacks in a real match |
| **2. Ground it** | ~~Ashland tile~~ *(done, 2026-12-31, F-101)* | ~~ground, oval shadows, side-colour rings, draw order~~ *(done)* | things look like they stand on something |
| **3. Army** | ~~Ripper, Bulwark, Sentinel, Ravager, Arclight, Worker~~ *(done, 2027-01-01, F-102/F-104)* | ~~numbering fix, team tint~~ *(done, F-102)*, wrecks *(done)*, ~~Worker gather clip~~ *(done, F-104)* | you can name every unit at normal zoom |
| **4. Base** | ~~HQ, Foundry, Gene-Vats, Spire, Alloy, ley-well~~ *(done, 2027-01-01, F-106)* | ~~damage and work states~~ *(done, `src/base_sprites.rs`)* | no coloured squares remain |
| **5. Impact** | ~~effects, `fx_nemesis` first~~ *(done, 2027-01-01, F-107)* | ~~baked sheet player (`src/fx_sprites.rs`), hit-flash, death shake~~ *(done)* | you can see who is countering whom |
| **6. Commanders** | ~~other five Generals~~ *(done, 2026-12-31, F-100 S10)* | ~~rank layers, aura rings~~ *(done, F-100/F-103)* | all six nations playable with art |
| **7. Polish** | icons, crests, props, campaign, sound | interface & audio (G4) | – |

See `GAMEPLAY_IMPROVEMENT_PLAN.md` §5 for how Steps 5 and 7 pair with Gameplay milestones G2–G4.

---

## 7. Checklist for every asset

- [ ] Recognisable as a black shape at game size (20 px per metre)
- [ ] Not confusable with anything else of the same craft
- [ ] Feet at Z = 0, centred, front facing -Y
- [ ] Moving parts are separate, with pivots at the joints
- [ ] Team parts are light grey, on top-facing surfaces, in their own layer
- [ ] Attack hits on frame 4
- [ ] Loops have no visible jump; nothing is cut off at the cell edge
- [ ] Layers line up exactly
- [ ] Name and folder match section 3
- [ ] Source `.blend` saved in the repo, with no links to files outside it

---

## 8. Notes for the programmer

- **Client only.** Nothing here touches `src/sim/`, so replays, hashes and lockstep are unaffected.
  Animation reads sim state and never writes it.
- **Keep the map undistorted.** Draw 55° sprites on the existing top-down plane. Ranges stay true
  circles and mouse picking keeps working. Sort by `y`: lower on screen draws in front.
- **Animation triggers**

| Shown | Read from |
|---|---|
| facing | direction to `Target`, else change in `Position`, else keep the last |
| move | `Position` changed since the last tick |
| attack hit | `AttackCooldown` jumps up: play from frame 4 |
| attack wind-up | `Target` present and cooldown at 12 ticks or less: frames 1–3. A first strike has no wind-up |
| gather, loaded | `GatherPhase::Harvesting`, `Carrying` above 0 |
| death, ruin | entity gone: the client must remember its last position and leave a wreck |
| building work, damage | `ProductionQueue` not empty; `Health` current / max |
| well state | `WellState` |
| General rank | `AuraRank` |

- A retreating unit that leaves the field also disappears. Don't play a death for it.
- **Team tint:** a second sprite coloured by the nation's `accent`. `nation_color` uses `colour` today.
- **Side rings:** use `SIDE_COLORS`, not the nation colour, so a same-nation match is readable.
- **Click areas** come from `unit_size` and `RESOURCE_SIZE`, by unit kind. Resize them per object, or
  a large HQ will only be clickable at its centre.
- **Memory:** at `80 px/m`, a unit action is `2048 × 2048`, about 16 MB uncompressed on the GPU; a
  General's is `3072 × 3072`, about 36 MB. The game loads only the units on the field
  and the rank layers they wear (F-100 S11). Consider compressed textures or mipmaps once all squads
  have sheets.
- `SceneRoot` in the older notes is `WorldAssetRoot` in Bevy 0.19. Baked sprites don't need it.
