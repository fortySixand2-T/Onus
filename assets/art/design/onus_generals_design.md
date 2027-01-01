# Onus — The Six Generals: 3D Design Bible & Concept Gallery

> **Phase 1 Status:** Concept art complete & **Art Critic P3-audited** (`4 PASS` initial + `2 REVISE` → revised `1:1` renders verified). Ready for visual review before Phase 2 Blender `.glb` production.

---

## 1. Visual Direction & Pillars

Every General is designed around a **chunky, beveled tabletop-miniature PBR style** engineered specifically for *Onus*'s **55° elevated RTS camera** and a **1,500–2,500 triangle** real-time budget in **Bevy 0.19**:

- **Pillar P3 — Legible at a Glance:** All 6 Generals use distinct body archetypes (asymmetric glaive hero, wide dreadnought, quadruped bio-matriarch, levitating archon, mounted hover-chariot, hooded censer guardian) so every commander is recognizable even as a pure black silhouette during chaotic battles.
- **Domain & Narrative Cohesion:** Each General visibly embodies their house's doctrine—and the **Heir of Vael** literally wears all three arts (**Machine** left arm, **Flesh** bone pauldron, **Energy** ember halo) to telegraph House Vael's forbidden synthesis.
- **Zero-Risk Sim Architecture:** All visuals plug into the thin Bevy presentation layer (`SceneRoot` loading `.glb` assets from `assets/models/`) mapped one-way from sim `Position(Vec2)`. No changes to `src/sim/`, replays, hashes, or lockstep.

---

## 2. Concept Gallery (All 6 Generals)

````carousel
![Heir of Vael — House Vael (Synthesis)](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/general_synthesis.png)
<!-- slide -->
![Forge-Marshal — Forgeborn (Bulwark)](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/general_bulwark.png)
<!-- slide -->
![Brood-Mother — Verdant (Frenzy)](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/general_frenzy.png)
<!-- slide -->
![Ley-Warden — Aetherkin (Focus)](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/general_focus.png)
<!-- slide -->
![Quartermaster — Tollmarch (Logistics)](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/general_logistics.png)
<!-- slide -->
![Ash-Keeper — The Ashen Reach (Endurance)](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/general_endurance.png)
````

---

## 3. Silhouette, Palette & P3 Readability Matrix

All base stats and aura values mirror `assets/data/units.ron` (`mvp_attack_ticks: 80`, `mvp_attack_range: 48.0`). Height scale is relative to a standard `1.0×` combat unit (~`1.7m`).

| General (`id`) | Nation | Spd / Off / Def / Arm | Height Scale | Silhouette Archetype | Primary / Accent / Emissive | Aura Radius & Effect | Diegetic Ground Ring | Critic Status |
|---|---|---:|:---:|---|---|---|---|---|
| **Heir of Vael** (`general_synthesis`) | House Vael | `5 / 5 / 6 / 4` | `1.40×` (`~2.4m`) | Asymmetric heroic human + 7-shard crown + extended glaive | Pale Ash `#A8A099` / Dark Steel `#4E4A47` / Ember `#F27326` | `220.0` — `+1 Off, +1 Arm` × distinct domains (max 3) | 3-segment ring: iron gear, bone-vine, ember arc (each lights up per nearby domain) | **REVISED** (`v2` fixes value overlap & simplifies tris) |
| **Forge-Marshal** (`general_bulwark`) | Forgeborn | `3 / 4 / 8 / 6` | `1.35×` (`~2.3m`, widest) | Ultra-wide dreadnought + twin stacks + maul & tower shield | Forged Iron `#59544D` / Brass `#CC9E40` / Amber-Gold `#F5A623` | `200.0` — `+2 Def, +2 Arm` (Flat) | Interlocking brass hexagonal shield grid | **PASS** (gold standard) |
| **Brood-Mother** (`general_frenzy`) | Verdant | `7 / 6 / 5 / 2` | `1.25×` (`~2.1m`, wide/low) | 4-legged insectoid quadruped + dorsal sacs + scythe arms | Emerald `#2D6E3E` / Ivory Bone `#E8DFC8` / Acid-Lime `#5CE639` | `200.0` — `AttackTicks ×0.8` (Flat) | Jagged organic emerald fissures & thorn spokes | **PASS** (best color separation) |
| **Ley-Warden** (`general_focus`) | Aetherkin | `5 / 7 / 4 / 2` | `1.60×` (`~2.7m`, levitating) | Hovering robed archon + dual crystal staves + concentric halo | Alabaster `#F2F0FA` / Light Gold `#D9B664` / Violet `#8C42F5` | `240.0` — `+2 Off` (Flat) | Concentric geometric violet ley-runes | **PASS** |
| **Quartermaster** (`general_logistics`) | Tollmarch | `8 / 3 / 5 / 3` | `1.45×` (`~2.5m`, longest) | Mounted winged hover-chariot + twin pennants + armillary | Sapphire `#264E8C` / Guild Gold `#E6B83A` / Cyan `#4AD4FF` | `260.0` — `+2 Speed` (Flat; largest aura) | Rotating golden compass rose + cyan directional chevrons | **PASS** (tightest tri budget) |
| **Ash-Keeper** (`general_endurance`) | Ashen Reach | `4 / 4 / 7 / 4` | `1.45×` (`~2.5m`) | Broad hooded monastic knight + upright spiked brazier staff | Obsidian `#22242A` / Slate `#3E414A` / Crimson `#D91E2B` | `200.0` — `+1 Regen` per `60` ticks (Flat) | Cracked basalt stone ring glowing with ruby runes | **REVISED** (`v2` eliminates orange/amber hue collision) |

---

## 4. Per-General 3D Modeling Blueprints

### 4.1 Heir of Vael — `general_synthesis` (House Vael)

![Heir of Vael](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/general_synthesis.png)

- **Tri Budget Target:** `~2,100 tris` (revised design strips tiny bone charms, loose hoses, and ragged cloth strips into thick beveled panels).
- **Structural Mesh Breakdown:**
  - **Head / Crest:** Chunky stylized bearded head; floating 7-shard ember crystal crown (`Emissive`) orbiting gently behind the head.
  - **Asymmetric Torso:** Pale ash-grey beveled cuirass and thick split coat panels. Right shoulder: sculpted pale ivory horned beast-skull pauldron (**Flesh**). Left shoulder/arm: bulky riveted dark iron gauntlet & pauldron with glowing ember vents (**Machine**).
  - **Weapon:** Long double-ended forged iron glaive with glowing ember-edged blade, held clear of the torso for instant top-down readability.
  - **Base Aura Anchor:** Divided 3-arc plinth (gearwork, carved bone-vine, glowing ember seam). In Bevy, drive the 3 arc emissive intensities individually based on the count of nearby Machine / Flesh / Energy units.
- **Veteran Rank Upgrades (`general_ranks`):**
  - `Rank 0 (×1.00)`: Base 7-shard floating halo, compact glaive edge glow.
  - `Rank 1 (×1.25)`: `Rank1_Upgrade` adds rotating inner ember ring around the floating crown + brighter trim on coat hem.
  - `Rank 2 (×1.50)`: `Rank2_Upgrade` enlarges outer crown shards, adds glowing tri-domain shoulder runes on both pauldrons and trailing ember particles.
- **Animation Beats:** `Idle` (slow breath, halo gently bobs/rotates), `Move` (purposeful striding march, glaive tilted forward), `Attack` (wide sweeping glaive slash), `Death` (drops to one knee, halo shards dim and scatter).

---

### 4.2 Forge-Marshal — `general_bulwark` (Forgeborn)

![Forge-Marshal](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/general_bulwark.png)

- **Tri Budget Target:** `~2,000 tris` (cleanest chunky hard-surface geometry in the lineup).
- **Structural Mesh Breakdown:**
  - **Head / Crest:** Slotted iron visor helmet recessed deeply between high brass collar guards.
  - **Torso / Back:** Massive boxy dreadnought plate with anvil-shaped pauldrons and glowing furnace grate chest. Twin thick vertical brass smokestacks on the back (*painted smoke replaced by live Bevy spark/smoke particles*).
  - **Weapon & Shield:** Left hand: tall hexagonal reinforced iron-and-brass tower shield with extruded anvil-in-gear emblem. Right hand: heavy flanged brass war-maul.
  - **Tuning Note:** Keep visor/vent/grate emissive shifted slightly warmer toward **amber-gold (`#F5A623`)** so it never overlaps with Heir of Vael's ember orange (`#F27326`).
- **Veteran Rank Upgrades:**
  - `Rank 0 (×1.00)`: Standard twin brass stacks and iron shield trim.
  - `Rank 1 (×1.25)`: `Rank1_Upgrade` adds crowned brass exhaust vents + glowing amber trim around anvil shoulder caps.
  - `Rank 2 (×1.50)`: `Rank2_Upgrade` adds raised molten furnace pipes arching over the shoulders + pulsing hexagonal rim flare on the tower shield.
- **Animation Beats:** `Idle` (heavy rhythmic pneumatic breathing, furnace glow pulse), `Move` (stomping armored gait with subtle camera-free weight), `Attack` (overhead war-maul slam + forward shield brace), `Death` (vents flare out, drops forward onto shield).

---

### 4.3 Brood-Mother — `general_frenzy` (Verdant)

![Brood-Mother](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/general_frenzy.png)

- **Tri Budget Target:** `~2,200 tris` (consolidate fine spikes into 4–6 chunky horn forms; sculpt dorsal egg-sacs as one unified lumpy dome with baked normal + emissive maps).
- **Structural Mesh Breakdown:**
  - **Head / Crest:** Angular faceted emerald chitin visage framed by a sweeping crown of thick curved ivory bone horns.
  - **Body / Limbs:** Four planted insectoid chitin walking legs + curled segmented tail carapace for unmistakable low-wide top-down footprint. Back carries a bulbous cluster of translucent glowing acid-lime brood sacs.
  - **Weapons:** Twin forward-curving ivory bone scythe forelimbs held clear of the flanks.
- **Veteran Rank Upgrades:**
  - `Rank 0 (×1.00)`: Core bone crown and soft emerald dorsal glow.
  - `Rank 1 (×1.25)`: `Rank1_Upgrade` adds thickened secondary bone crest plates + brighter pulsating brood-sac veins.
  - `Rank 2 (×1.50)`: `Rank2_Upgrade` adds extended curved bone shoulder spines + glowing lime bio-spore mist emitter from dorsal sacs.
- **Animation Beats:** `Idle` (skittering stance shift, brood sacs pulse rapidly), `Move` (alternating fast quad-leg gallop), `Attack` (double rapid scythe swipe — visually matches `AttackTicks ×0.8` Frenzy aura), `Death` (legs fold inward, dorsal sacs dim out).

---

### 4.4 Ley-Warden — `general_focus` (Aetherkin)

![Ley-Warden](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/general_focus.png)

- **Tri Budget Target:** `~1,850 tris` (clean geometric robes + regularize the inner halo into two clean symmetric concentric low-poly rings).
- **Structural Mesh Breakdown:**
  - **Head / Crest:** Hooded alabaster cowl framing a smooth faceted violet crystal mask; tilted concentric violet crystal halo rings orbiting behind the shoulders.
  - **Torso / Robes:** Crisp geometric white-and-light-gold ceremonial robes tapering to a hovering crystalline hem (floats cleanly `~0.45m` above `Y = 0` so no feet touch the ground).
  - **Weapons:** Dual hovering crystalline prism staves flanking both outstretched hands, detached slightly so they can orbit/aim independently.
- **Veteran Rank Upgrades:**
  - `Rank 0 (×1.00)`: Twin crystal staves + single outer violet focus ring.
  - `Rank 1 (×1.25)`: `Rank1_Upgrade` adds a second counter-rotating inner focus ring + glowing gold geometric cuff runes.
  - `Rank 2 (×1.50)`: `Rank2_Upgrade` adds 3 orbiting diamond focus shards circling above the shoulders + intense beam-charge glow on both staves.
- **Animation Beats:** `Idle` (smooth vertical sine hover, counter-rotating halo rings), `Move` (forward-leaning glide with trailing sash sway), `Attack` (both crystal staves thrust forward to fire a crisp violet energy lance), `Death` (halo rings shatter outward, robes collapse smoothly downward).

---

### 4.5 Quartermaster — `general_logistics` (Tollmarch)

![Quartermaster](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/general_logistics.png)

- **Tri Budget Target:** `~2,450 tris` (densest model — use flat curved UV planes with clean normals for both pennants and cape, and simplify the brass armillary sphere to 2–3 low-poly octagonal rings + glowing cyan core).
- **Structural Mesh Breakdown:**
  - **Mount / Hull:** Sleek diamond-footprint winged brass-and-steel hover-chariot with glowing cyan undercarriage thruster pods and swept stub wings (instant top-down vehicle silhouette).
  - **Commander:** Armored royal sapphire blue officer standing behind the brass console rail, holding a raised guild command baton and brass spyglass, with a billowing blue-and-gold cape.
  - **Landmarks:** Twin tall aft royal-blue guild signal pennants + bow-mounted rotating brass astrolabe compass beacon.
- **Veteran Rank Upgrades:**
  - `Rank 0 (×1.00)`: Twin standard pennants and single glowing astrolabe core.
  - `Rank 1 (×1.25)`: `Rank1_Upgrade` adds extended swallowtail gold-trimmed banner finials + twin side winglet thrusters.
  - `Rank 2 (×1.50)`: `Rank2_Upgrade` adds outer golden compass halo ring around the armillary beacon + bright cyan exhaust trails.
- **Animation Beats:** `Idle` (gentle buoyant hover bob, armillary spins continuously, banners ripple), `Move` (nose pitches forward slightly, thrusters flare bright cyan), `Attack` (officer points command baton forward, beacon pulses a target lock ping), `Death` (hover pods spark and tilt down sharply to rest on ground).

---

### 4.6 Ash-Keeper — `general_endurance` (The Ashen Reach)

![Ash-Keeper](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/general_endurance.png)

- **Tri Budget Target:** `~1,900 tris` (bold chunky basalt plates and simple spiked iron cage ideal for crisp PBR bevels).
- **Structural Mesh Breakdown:**
  - **Head / Hood:** Deep shadowed matte obsidian cowl with void-black face interior and twin sharp glowing ruby-red eyes.
  - **Armor / Robes:** Cool matte obsidian-charcoal (`#22242A`) fractured basalt shoulder plates, chest guard, and gauntlets threaded with **strictly pure crimson/ruby emissive veins** (zero orange or amber highlights). Thick draped robe skirts grounded cleanly on the stone base.
  - **Weapon:** Tall upright blackened-iron relic staff crowned with an ornate spiked iron brazier-censer holding a blazing **ruby-crimson** flame core (*rising ember wisps driven by Bevy particles*).
- **Veteran Rank Upgrades:**
  - `Rank 0 (×1.00)`: Single glowing brazier crown and subtle basalt fissure veins.
  - `Rank 1 (×1.25)`: `Rank1_Upgrade` intensifies crimson armor rune lines + adds ornate iron chain talismans on the brazier cage.
  - `Rank 2 (×1.50)`: `Rank2_Upgrade` adds a floating shattered crimson-veined obsidian halo arch behind the hood + warm pulsing ruby healing aura embers.
- **Animation Beats:** `Idle` (solemn slow sway, brazier flame gently pulses in rhythm with the `60`-tick Regen clock), `Move` (measured heavy stride, staff held upright like a beacon), `Attack` (sweeps brazier staff forward casting a crimson wave), `Death` (kneels upright planting staff, flame dims from ruby to cold ash).

---

## 5. Technical Spec: Blender → Bevy 0.19 `.glb` Pipeline

When approved for Phase 2 modeling in Blender:

- **Output Directory:** `/Users/sirius/.gemini/antigravity/scratch/onus-generals/`
  - Master editable file: `onus_generals.blend` (6 organized collections, 1 per General)
  - Exported game assets: `general_synthesis.glb`, `general_bulwark.glb`, `general_frenzy.glb`, `general_focus.glb`, `general_logistics.glb`, `general_endurance.glb`
  - Verification renders: `lineup_55deg_rts.png` (side-by-side at true 55° camera pitch + pure-silhouette P3 check) and per-General hero turnarounds.
- **Coordinates & Scale:**
  - Blender `+Z up, -Y forward` → export glTF 2.0 with `export_yup=True` → Bevy `+Y up`.
  - Origin at ground center `(0, 0, 0)` directly under feet/hover shadow; `1.0` Blender unit = `1.0` Bevy world unit (scale to Onus battle world units in `src/setup.rs` / `src/ui.rs`).
- **Modular Scene Hierarchy (per `.glb`):**
  ```text
  General_Root          (empty at 0,0,0)
  ├── Mesh_Body         (base Rank 0 body, armor/robes, mount)
  ├── Mesh_Weapon       (glaive / maul+shield / scythes / staves / baton / brazier)
  ├── Rank1_Upgrade     (hidden at Rank 0; toggled visible at Rank 1+)
  ├── Rank2_Upgrade     (hidden at Rank 0–1; toggled visible at Rank 2)
  └── Aura_Anchor       (empty at Y=0.02 for Bevy ground-plane aura decal/ring)
  ```
- **Materials & Shading:**
  - Standardized `Principled BSDF` PBR (`Base Color`, `Metallic`, `Roughness`, `Emission Color`, `Emission Strength`) so Bevy's glTF loader imports identically with bloom enabled.
  - Consistent named slots (`Mat_Nation_Primary`, `Mat_Nation_Accent`, `Mat_Emissive_Aura`, `Mat_Metal_Neutral`) so future Bevy tinting or damage flash shaders stay trivial.
  - Baked/procedural color + roughness; replace painted smoke/fire wisps (`Forge-Marshal`, `Ash-Keeper`) with clean emissive cores so Bevy drives crisp animated particles.
- **Geometry Budget:** `1,500–2,500 tris` per General (LOD0), clean flat/smooth split normals, zero ngons, applied transforms before export.

---

## 6. Open Design Decisions (Before Phase 2 Modeling)

1. **Overall Proportions:** Do you like this **chunky beveled tabletop-miniature style** (matching `Forge-Marshal` and revised `Heir of Vael`), or would you prefer sleeker, taller, more realistic proportions?
2. **Any Individual Adjustments:** Would you like to tweak any single General's silhouette, weapon, mount, or color palette before we lock the blueprints? *(One minor note from revision: `Heir of Vael`'s glaive sits cleanly clear of the right leg — happy with that pose, or would you like it raised higher like a banner-pole?)*
3. **Phase 2 Build Scope:** Should we model and export **all 6 Generals at once** in Blender (with a 55° RTS lineup + silhouette render), or start with a **2-General vertical slice** (`Heir of Vael` + `Forge-Marshal`) first to approve the 3D look in Blender?
