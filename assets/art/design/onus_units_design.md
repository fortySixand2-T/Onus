# Onus — Counter-Pentagon Units & Worker: 3D Design Bible

> **Phase 1 Status:** Concept art complete & **Art Critic P3-audited** (`5 PASS` initial + `1 REVISE` → revised `Arclight` verified). Ready for approval before Phase 2 Blender `.glb` modeling.

---

## 1. Visual Direction & Squad-Scale Rules

These 6 rank-and-file units share the exact **chunky beveled tabletop-miniature PBR style** of the 6 Onus Generals while clearly reading as mass-producible RTS squad units:

- **Visualizing the Counter Pentagon (P1 + P3):**  
  **Sentinel → Ripper → Arclight → Bulwark → Ravager → Sentinel**  
  Every unit's silhouette directly telegraphs *why* it beats its prey and *why* its predator beats it—from `Bulwark`'s squat Armor-9 bunker prow and `Arclight`'s fragile floating beam obelisk to `Ravager`'s glowing regenerative dorsal sacs.
- **Scale Hierarchy (Generals vs. Squads):** Generals stand **`2.16–2.81m`** (`1.4×`). Rank-and-file units stay deliberately smaller (**`1.05–2.05m`**, `0.65×–1.15×`) and stand on plain circular ground discs with thin team-color rings—never ornate hero plinths—so commanders always pop instantly in crowded battles.
- **Runtime Team-Color Tinting:** Every unit reserves dedicated **`Mat_Team_Primary`** and **`Mat_Team_Accent`** PBR slots placed on **upper, 55°-visible faces** (shown in House Vael ash-grey & ember-orange below) so Bevy 0.19 can cleanly re-tint squads across all 6 nations (`nations.ron`) without breaking domain readability.

---

## 2. Concept Gallery (All 6 Units)

````carousel
![Bulwark — Machine / Foundry (Walking Fortress)](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/unit_bulwark.png)
<!-- slide -->
![Sentinel — Machine / Foundry (Agile War-Frame)](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/unit_sentinel.png)
<!-- slide -->
![Ripper — Flesh / Gene-Vats (Fragile Swarm)](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/unit_ripper.png)
<!-- slide -->
![Ravager — Flesh / Gene-Vats (Regenerating Bio-Titan)](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/unit_ravager.png)
<!-- slide -->
![Arclight — Energy / Aether Spire (Armor-Melting Channeler)](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/unit_arclight.png)
<!-- slide -->
![Worker — HQ (Harvester & Builder Drone)](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/unit_worker.png)
````

---

## 3. Counter-Pentagon Silhouette & Stats Matrix

All stats match `assets/data/units.ron` verbatim (`mvp_attack_ticks` at 60 Hz; Nemesis deals **2× damage ignoring armor**).

| Unit (`id`) | Barracks (Domain) | Spd / Off / Def / Arm | Cost *(3-res / MVP)* | Train / Atk / Range | Beats (`2×`) | Target Height & Footprint | Tri Budget | Top-Down 55° Beacon (`Mat_Team_Accent`) | Critic Verdict |
|---|---|---:|---|---|---|---:|---:|---|---|
| **Bulwark** (`bulwark`) | Foundry (Machine) | `2 / 4 / 9 / 9` | `95` Alloy | `1300 / 90 / 48.0` | **Ravager** | `1.35m` tall, `1.55m` wide *(squat quad)* | `1,100–1,500` | Broad flat top-carapace armor stripes | **PASS** |
| **Sentinel** (`sentinel`) | Foundry (Machine) | `7 / 6 / 5 / 5` | `90` Alloy | `900 / 60 / 60.0` | **Ripper** | `1.75m` tall, `1.15m` wide *(tall biped)* | `1,000–1,500` | Wide upper shoulder hull panels + crest | **PASS** |
| **Ripper** (`ripper`) | Gene-Vats (Flesh) | `9 / 6 / 3 / 1` | `40` Bio / Alloy | `1040 / 70 / 40.0` | **Arclight** | `1.05m` tall, `1.45m` long *(lean raptor)* | `900–1,300` | Dorsal spine & upper carapace plates | **PASS** |
| **Ravager** (`ravager`) | Gene-Vats (Flesh) | `4 / 7 / 8 / 3` | `95` Bio / Alloy | `1100 / 75 / 44.0` | **Sentinel** | `1.85m` tall, `1.75m` wide *(heavy brute)* | `1,100–1,500` | Broad painted shoulder & forearm war-stripes | **PASS** |
| **Arclight** (`arclight`) | Aether Spire (Energy) | `5 / 9 / 4 / 2` | `65` Aether / Alloy | `1080 / 100 / 120.0` | **Bulwark** | `2.05m` top *(floats at `0.38m`)* | `800–1,200` | Upper outer pylon caps & chevron stripes | **REVISED** (`v3` fixes) |
| **Worker** (`worker`) | HQ (Economy) | `5 / 0 / 3 / 0` | `10` Alloy | `600 / — / —` *(carry `2`, gather `90`)* | *(non-combatant)* | `1.10m` tall, `1.35m` long *(tracked rig)* | `1,000–1,400` | Broad flat cab roof plate + golden Alloy hopper | **PASS** |

---

## 4. Per-Unit 3D Modeling & VFX Blueprints

### 4.1 Bulwark — `bulwark` (Machine Siege-Walker)

![Bulwark](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/unit_bulwark.png)

- **Role Telemetry:** Pure war-machine siege bunker (no humanoid head) — unmistakably distinct from `Forge-Marshal`.
- **Mesh Breakdown:** 4 splayed low-poly armored legs ending in heavy wide bunker-feet grounded at `Z = 0.0`; broad beveled dark-iron hull carapace; thick curved split-slab front blast-shield prow; twin stubby recessed flak-cannons flanking the prow; recessed glowing amber-gold furnace vent slits beneath the belly.
- **`Mat_Team_*` Zones:** `Mat_Team_Primary` on main armored hull carapace; `Mat_Team_Accent` on the broad twin longitudinal top-deck stripes visible from 55°.
- **Attack VFX Tell:** Short, heavy amber muzzle-flash concussion shell (`48.0` range).
- **Animation Beats:** `Idle` (subtle hydraulic crouch breathing, furnace vent glow), `Move` (slow lumbering diagonal quad-step), `Attack` (both flak-cannons kick back sharply in recoil), `Death` (legs buckle outward, belly furnace pops dark).

---

### 4.2 Sentinel — `sentinel` (Machine Scout Mech)

![Sentinel](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/unit_sentinel.png)

- **Role Telemetry:** Fast, agile bipedal chicken-walker scout — unmistakably lighter and taller than `Bulwark`.
- **Mesh Breakdown:** Reverse-jointed brushed gunmetal-steel mechanical legs (`Z = 0.0`); forward-pitched wedge cockpit pod with glowing amber optical sensor slit; swept upper shoulder deck plates with rear twin stub vents; twin long-barreled rotary autocannons mounted cleanly on both flanks with ammo drums.
- **`Mat_Team_*` Zones:** `Mat_Team_Primary` on upper hull cowling and thigh plates; `Mat_Team_Accent` widened slightly over the broad shoulder plates and top crest (per Art Critic note so team ownership pops loudly at far zoom).
- **Attack VFX Tell:** Rapid-fire staccato amber tracer bursts (`60.0` range, `60`-tick cadence) visually shredding `Ripper` swarms.
- **Animation Beats:** `Idle` (springy alert sensor sweep), `Move` (long brisk forward-leaning reverse-joint stride), `Attack` (barrels spin + alternating recoil bursts), `Death` (drops forward onto knees, visor fades out).

---

### 4.3 Ripper — `ripper` (Flesh Scythe Swarmer)

![Ripper](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/unit_ripper.png)

- **Role Telemetry:** Narrow hunched bipedal raptor-mantis — reads instantly distinct from the wider 4-legged `Brood-Mother`.
- **Mesh Breakdown:** Lean curved emerald-olive chitin torso with zero heavy armor; angled digitigrade sprinting legs with 3-clawed feet (`Z = 0.0`); serrated curved barbed whip tail streaming aft (`+Y`); fierce fanged skull head with glowing acid-lime eyes; oversized twin swept bleached-ivory bone scythe fore-claws poised forward (`-Y`).
- **`Mat_Team_*` Zones:** Apply bold `Mat_Team_Accent` tinting onto the **upper dorsal spine/carapace ridge plates** (strengthened per Art Critic note for instant swarm readability in large packs!).
- **Attack VFX Tell:** Fast sweeping ivory claw-slash arc (`40.0` range) lunging under `Arclight`'s floating ring.
- **Animation Beats:** `Idle` (crouched coiled breathing, tail flick), `Move` (low horizontal full-speed sprint matching `Spd 9`), `Attack` (snappy alternating forward double-scythe lunge), `Death` (curls sharply inward and tumbles).

---

### 4.4 Ravager — `ravager` (Flesh Bio-Titan Brute)

![Ravager](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/unit_ravager.png)

- **Role Telemetry:** Massive gorilla knuckle-walking bio-titan — meaty high-HP (`Def 8`) low-armor (`Arm 3`) silhouette distinct from both `Ripper` and `Brood-Mother`.
- **Mesh Breakdown:** Broad hunchbacked dark-green muscular torso leaning onto **oversized bone-crusted smashing fists & planted knuckles** (`Z = 0.0`) with stout rear legs tucked behind; rugged craggy bone-plated brow & skull jaw; **plump bulbous cluster of glowing acid-lime regenerating dorsal bio-sacs** erupting across the upper back (modeled cleanly as a unified sculpted dome + protruding bumps).
- **`Mat_Team_*` Zones:** Bold painted `Mat_Team_Accent` war-stripes wrapping cleanly across both broad upper shoulders and forearms — highly visible from 55° top-down.
- **Attack VFX Tell:** Heavy ground-slam shockwave ring (`44.0` range) visually crushing lighter `Sentinel` legs.
- **Animation Beats:** `Idle` (heavy ape-like chest heave, dorsal sacs pulse emerald), `Move` (lumbering knuckle-walk stride), `Attack` (massive overhead two-handed smash), `Death` (slumps heavily forward, sacs dim dark).

---

### 4.5 Arclight — `arclight` (Energy Beam Obelisk)

![Arclight](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/unit_arclight.png)

- **Role Telemetry:** Fragile long-range floating glass-cannon artillery (`Range 120.0`, `Off 9`, `Def 4`) — unmistakably the **only** non-humanoid levitating beam construct (cleanly distinct from the robed `Ley-Warden`).
- **Mesh Breakdown:** Two **cleanly mirrored symmetric** tapered alabaster-white & brushed-gold vertical pylons hovering at `Z = 0.38m` (zero asymmetric spikes!); blazing vertical faceted arcane-violet core diamond prism suspended in the center gap; two tilted concentric gold-and-violet accelerator rings; **symmetric forward-pointing brushed-gold twin-prong beam aperture** cradling a glowing violet lens orb (`-Y` front); compact hanging accent vanes beneath.
- **`Mat_Team_*` Zones:** Bold **`Mat_Team_Accent`** painted top-cap panels and upper chevron stripes on **both** vertical pylons (clearly visible from 55° top-down!), `Mat_Team_Primary` on the alabaster side shells.
- **Attack VFX Tell:** Piercing violet-white **continuous armor-melting laser beam** stretching `120.0` world units from the forward lens fork — accompanied by a bright shield-shatter flash on **2× Nemesis hits vs. `Bulwark`**!
- **Animation Beats:** `Idle` (smooth buoyant hover bob, counter-rotating rings), `Move` (slight forward glide pitch toward target), `Attack` (rings snap align forward, core prism flares bright before beam fire), `Death` (rings stall and drift outward, crystal shatters dark).

---

### 4.6 Worker — `worker` (Economy Harvester & Builder)

![Worker](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/unit_worker.png)

- **Role Telemetry:** Friendly, compact, unmistakably unarmed utility harvester & construction drone.
- **Mesh Breakdown:** Chunky matte gunmetal-slate utility chassis seated on two wide **solid beveled armored treads** (`Z = 0.0`, avoiding individual link geometry for clean low-poly counts) with brass wheel hubs & exhaust muffler; rounded forward cab with twin warm amber headlights; right (`-X`) articulated **spiral rotary mining drill arm**; left (`+X`) compact **welding/builder pincer arm** with glowing cyan-white tip; wide open **trapezoidal rear iron ore hopper**.
- **Toggleable Cargo Mesh (`Mesh_OreLoad_worker`):** Faceted golden metallic Alloy ore chunk cluster exported as its own child mesh under `Unit_Root_worker` so Bevy toggles visibility instantaneously when a Worker is returning a load to HQ (`mvp_carry_capacity: 2`).
- **`Mat_Team_*` Zones:** Broad flat top cab roof panel (`Mat_Team_Accent`) + hull plates (`Mat_Team_Primary`) sitting right beside the golden ore hopper for instant 55° ownership & task clarity.
- **Animation Beats:** `Idle` (gentle engine idle rumble), `Move` (forward roll; slightly heavier bob when carrying Alloy), `Gather` (drill spins against node; weld pincer flashes blue-white while constructing), `Death` (treads stall, headlights flicker off).

---

## 5. Blender → Bevy 0.19 `.glb` Technical Spec (Phase 2)

- **Output Directory:** `/Users/sirius/.gemini/antigravity/scratch/onus-units/`
  - Editable master scene: `onus_units.blend` (6 squad unit collections + clean RTS ground discs in `00_Studio_Discs`, excluded from `.glb` export)
  - Exported game models: `unit_bulwark.glb`, `unit_sentinel.glb`, `unit_ripper.glb`, `unit_ravager.glb`, `unit_arclight.glb`, `unit_worker.glb`
  - Verification suite: 6 isolated hero renders, **55° RTS Squad Lineup**, **Pure-Black P3 Silhouette Proof**, and a **Scale Comparison Shot** placing the `Heir of Vael` General right beside the squad units to verify the `1.4×` hero hierarchy!
- **Coordinates & Hierarchy (per `.glb`):**
  - Blender `+Z up, -Y front` → exported with `export_yup=True` from `(0, 0, 0)` (grounded units at `Z = 0.0`, `Arclight` hovering at `Z = 0.38m`).
  ```text
  Unit_Root_<id>          (empty at 0,0,0)
  ├── Mesh_Body_<id>      (hull/torso/legs/armor + team-color slots)
  ├── Mesh_Weapon_<id>    (cannons / rotary guns / scythes / beam fork / drill+claw)
  ├── Mesh_OreLoad_worker (Worker only: golden Alloy nuggets, toggled visible when carrying)
  └── TeamRing_Anchor_<id>(empty at Z=0.02 for Bevy selection/faction ground ring)
  ```
- **Materials & Mass-Battle Performance:**
  - Constant glTF-safe `Principled BSDF` slots (matching our Generals pipeline, saturated AgX emissives at `strength 1.5–3.0`).
  - Standardized **`Mat_Team_Primary`** and **`Mat_Team_Accent`** slot names across all 6 units for 1-line runtime faction tinting in Bevy 0.19.
  - Strict **`800–1,500` triangle target** (hard ceiling `1,800` tris) so 100–200 units render effortlessly in real time alongside shadow maps and bloom.

---

## 6. Open Design Decisions (Before Phase 2 3D Modeling)

1. **War-Machine vs. Piloted Feel:** Happy with pure non-humanoid war-machines for `Bulwark`, `Sentinel`, `Arclight`, and `Worker` (keeps them sharply distinct from our humanoid Generals), or would you prefer visible pilots/operators?
2. **Team-Color Balance:** Do you like the bold upper-surface `Mat_Team_Accent` stripes (making faction ownership pop immediately in large battles), with `Sentinel` and `Ripper` boosted slightly in Blender?
3. **Phase 2 Scope:** Ready to model and export all 6 units in Blender next (including a side-by-side scale check next to the `Heir of Vael` General)?
