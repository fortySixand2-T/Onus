# Onus — The Six Generals: 3D Models & Bevy `.glb` Showcase

All **6 Onus Generals** and **all 6 sculpted showcase plinths** have completed a full high-detail sculptural pass in **Blender 5.3.1**, exported as clean Bevy 0.19-ready **glTF 2.0 `.glb`** files, and passed **`art-critic` 6/6 visual QA sign-off** across hero shots, 45° close-ups, true **55° RTS gameplay pitch**, and pure-black P3 silhouettes. Your `Onus` game repo was not modified.

- **Master Blender File:** [onus_generals.blend](file:///Users/sirius/.gemini/antigravity/scratch/onus-generals/onus_generals.blend) *(opens directly to the 55° lineup in full-color Material Preview; press **Spacebar** for looping idle animations)*
- **Shared Sculpting Kit:** [kit.py](file:///Users/sirius/.gemini/antigravity/scratch/onus-generals/builders/kit.py)

---

## 1. Individual 3D Hero Renders

````carousel
![Heir of Vael — House Vael (Synthesis)](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/3d_synthesis.png)
<!-- slide -->
![Forge-Marshal — Forgeborn (Bulwark)](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/3d_bulwark.png)
<!-- slide -->
![Brood-Mother — Verdant (Frenzy)](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/3d_frenzy.png)
<!-- slide -->
![Ley-Warden — Aetherkin (Focus)](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/3d_focus.png)
<!-- slide -->
![Quartermaster — Tollmarch (Logistics)](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/3d_logistics.png)
<!-- slide -->
![Ash-Keeper — The Ashen Reach (Endurance)](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/3d_endurance.png)
````

---

## 2. Sculptural Plinth & Detail Close-Ups (All 6)

````carousel
![Heir of Vael — Tri-Domain Synthesis Plinth Close-Up](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/3d_synthesis_plinth_closeup.png)
<!-- slide -->
![Forge-Marshal — Hex Forge Plinth & Riveted Armor Close-Up](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/3d_bulwark_closeup.png)
<!-- slide -->
![Brood-Mother — Bio-Emerald Fissure Plinth & Crown Close-Up](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/3d_frenzy_closeup.png)
<!-- slide -->
![Ley-Warden — Star-of-Ley Sanctum Plinth & Filigree Close-Up](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/3d_focus_closeup.png)
<!-- slide -->
![Quartermaster — Compass Rose Plinth & Armillary Close-Up](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/3d_logistics_closeup.png)
<!-- slide -->
![Ash-Keeper — Fractured Obsidian Magma Plinth Close-Up](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/3d_endurance_closeup.png)
````

---

## 3. True 55° RTS Gameplay Lineup & P3 Silhouette Proof

![55° RTS Lineup — All 6 Onus Generals](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/3d_lineup_55deg.png)

![55° Pure-Black P3 Silhouette Readability Proof](/Users/sirius/.gemini/antigravity/brain/54743c5c-ead9-4e10-a8cb-a35048a853fe/3d_silhouette_55deg.png)

From left to right: **Heir of Vael** · **Forge-Marshal** · **Brood-Mother** · **Ley-Warden** · **Quartermaster** · **Ash-Keeper**.

---

## 4. Asset Inventory & Export Specs

Each `.glb` is exported from local origin `(0, 0, 0)` with **`export_yup=True`**, **studio plinth excluded**, and the exact modular Bevy 0.19 hierarchy: `General_Root_<id>` → `Mesh_Body_<id>`, `Mesh_Weapon_<id>`, `Rank1_Upgrade_<id>`, `Rank2_Upgrade_<id>`, `Aura_Anchor_<id>`.

| General | Builder Script | Exported `.glb` | File Size | General Tris *(Rank 0 / R1+R2)* | Plinth Tris | Bounds `W × D × H` (m) | Floor Clearance (`Z`) |
|---|---|---|---:|---:|---:|---:|---:|
| **Heir of Vael** (`synthesis`) | [build_synthesis.py](file:///Users/sirius/.gemini/antigravity/scratch/onus-generals/builders/build_synthesis.py) | [general_synthesis.glb](file:///Users/sirius/.gemini/antigravity/scratch/onus-generals/glb/general_synthesis.glb) | `186.1 KB` | `3,582` *(`3,530` + `52`)* | `6,632` | `2.09 × 1.57 × 2.64` | `0.000m` (grounded) |
| **Forge-Marshal** (`bulwark`) | [build_bulwark.py](file:///Users/sirius/.gemini/antigravity/scratch/onus-generals/builders/build_bulwark.py) | [general_bulwark.glb](file:///Users/sirius/.gemini/antigravity/scratch/onus-generals/glb/general_bulwark.glb) | `230.4 KB` | `5,168` *(`4,604` + `564`)* | `3,420` | `2.36 × 1.47 × 2.81` | `0.000m` (grounded) |
| **Brood-Mother** (`frenzy`) | [build_frenzy.py](file:///Users/sirius/.gemini/antigravity/scratch/onus-generals/builders/build_frenzy.py) | [general_frenzy.glb](file:///Users/sirius/.gemini/antigravity/scratch/onus-generals/glb/general_frenzy.glb) | `198.0 KB` | `4,002` *(`3,674` + `328`)* | `2,328` | `1.95 × 1.95 × 2.16` | `0.000m` (grounded) |
| **Ley-Warden** (`focus`) | [build_focus.py](file:///Users/sirius/.gemini/antigravity/scratch/onus-generals/builders/build_focus.py) | [general_focus.glb](file:///Users/sirius/.gemini/antigravity/scratch/onus-generals/glb/general_focus.glb) | `229.2 KB` | `4,474` *(`3,830` + `644`)* | `2,976` | `2.01 × 0.82 × 2.42` | `0.360m` (levitating) |
| **Quartermaster** (`logistics`) | [build_logistics.py](file:///Users/sirius/.gemini/antigravity/scratch/onus-generals/builders/build_logistics.py) | [general_logistics.glb](file:///Users/sirius/.gemini/antigravity/scratch/onus-generals/glb/general_logistics.glb) | `215.6 KB` | `4,832` *(`4,296` + `536`)* | `3,160` | `1.97 × 2.58 × 2.37` | `0.359m` (hovering) |
| **Ash-Keeper** (`endurance`) | [build_endurance.py](file:///Users/sirius/.gemini/antigravity/scratch/onus-generals/builders/build_endurance.py) | [general_endurance.glb](file:///Users/sirius/.gemini/antigravity/scratch/onus-generals/glb/general_endurance.glb) | `220.3 KB` | `4,182` *(`3,882` + `300`)* | `2,224` | `1.91 × 1.11 × 2.76` | `-0.005m` (grounded) |

---

## 5. High-Detail Sculptural Upgrades Applied

- **Heir of Vael + `synthesis_3arc`:** Floating 7+2 diamond ember crown (no wire arch or stray hex rings), faceted iron boiler arm, stepped central iron medallion, recessed inner ember ring with dark-steel lips, notched divider clasps, **Machine** cogwheel arc (9 alternating teeth + rivets), **Energy** jagged magma cracks & circuit traces, and **Flesh** double-strand braided bone-vine knotwork.
- **Forge-Marshal + `bulwark_hex`:** Bolted flanged industrial furnace exhaust nozzles replacing castle-crown spikes, brass rivet studs & armor seam ribs across dark-iron pauldrons and tower shield, thicker layered knee shields, beveled brass furnace grate arch, and tightly packed dark hex flagstones with razor-thin amber molten seams + bolted brass outer gear rim.
- **Brood-Mother + `frenzy_cracks`:** Wider cheek/jaw bone spikes exposing all 6 glowing acid-lime eyes, thickened bone knuckle collars on primary horns & scythe bases, plumper dorsal glowing brood sacs peeking boldly past ribs, serrated femur/tail ridge fins, and fractured stone ring with branching emerald fissures, clutching chitin root tendrils, and bone rim thorns.
- **Ley-Warden + `focus_runes`:** Thickened crystal staff shafts with gold grip collars & orbiting guard shards, 4 bold gold-framed diamond rune shards replacing the hairline waist ring, enriched hood brow/pauldron/tabard filigree, 11-crystal floating hem cluster, and stepped sanctum disc with Star-of-Ley hexagram, 12 glyph bars, and 4 violet crystal boundary pylons.
- **Quartermaster + `logistics_compass`:** Armillary astrolabe shifted starboard (`+0.10m`) so the blue chest & gold sash read unobstructed, wind-swept aft cape matching the twin pennants, louvered side intake fins, hull rivet strips, cockpit dial/throttle console, heraldic diamond medallions on banners, and sculpted 8-point gold compass rose plinth with alternating chevrons.
- **Ash-Keeper + `endurance_runes`:** Proud surface-mounted fractured basalt plates & branching pure blood-crimson cracks across pauldrons, chest, tassets, and gauntlet, smooth layered peaked monastic hood, multi-tier faceted ruby flame core, **`-2,044` tris optimization**, and tightly packed beveled obsidian sector flagstones with narrow ruby magma seams + 12 rune curb stones.
- **Non-Destructive Material Preservation:** Silhouette proofs use `view_layer.material_override`, preserving all multi-material PBR face slots permanently in [onus_generals.blend](file:///Users/sirius/.gemini/antigravity/scratch/onus-generals/onus_generals.blend).

---

## 6. Ready for Bevy 0.19 Integration

1. Copy all 6 `.glb` files from `/Users/sirius/.gemini/antigravity/scratch/onus-generals/glb/` into `Onus/assets/models/`.
2. Load each General via Bevy's `AssetServer` + `SceneRoot`, toggling `Visibility` on `Rank1_Upgrade_<id>` and `Rank2_Upgrade_<id>` from `general_ranks`.
3. Project each General's diegetic aura ring onto `Aura_Anchor_<id>` matching the faction radius in `assets/data/units.ron`.
