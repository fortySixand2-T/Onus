//! Single-row 8-frame RGBA combat & environment FX sprite player (ART step 5).
//!
//! Client-only: spawns transient presentation sprites driven from
//! [`crate::battle_fx::CombatFxState::pending_sprites`] and living building
//! health (`fx_smoke` / `fx_fire`). Never touches `src/sim/` or `GatherTarget`,
//! so sim determinism, golden replays, and critic guards stay unaffected.

use std::collections::BTreeMap;
use std::path::Path;

use bevy::prelude::*;
use serde::Deserialize;

use crate::base_sprites::BaseArt;
use crate::battle_fx::{CombatFxState, FxEventKind};
use crate::client::BUILDING_SIZE;
use crate::ground::{FX_GROUND_Z, FX_Z};
use crate::sim::combat::Health;
use crate::sim::content::DATA_DIR;
use crate::sim::economy::Building;
use crate::sim::Position;

pub const FX_SPRITES_FILE: &str = "fx_sprites.ron";
pub const FX_FRAMES: usize = 8;
const MAX_ACTIVE_ONE_SHOTS: usize = 256;
const BEAM_SEGMENT_TARGET_LEN: f32 = 64.0;

// ---- kinds & data file -----------------------------------------------------

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub enum FxKind {
    Nemesis,
    Beam,
    Muzzle,
    Slash,
    Slam,
    Hit,
    Smoke,
    Fire,
    Explosion,
    Dust,
}

impl FxKind {
    pub const ALL: [FxKind; 10] = [
        FxKind::Nemesis,
        FxKind::Beam,
        FxKind::Muzzle,
        FxKind::Slash,
        FxKind::Slam,
        FxKind::Hit,
        FxKind::Smoke,
        FxKind::Fire,
        FxKind::Explosion,
        FxKind::Dust,
    ];

    pub fn id(self) -> &'static str {
        match self {
            FxKind::Nemesis => "fx_nemesis",
            FxKind::Beam => "fx_beam",
            FxKind::Muzzle => "fx_muzzle",
            FxKind::Slash => "fx_slash",
            FxKind::Slam => "fx_slam",
            FxKind::Hit => "fx_hit",
            FxKind::Smoke => "fx_smoke",
            FxKind::Fire => "fx_fire",
            FxKind::Explosion => "fx_explosion",
            FxKind::Dust => "fx_dust",
        }
    }

    pub fn from_id(s: &str) -> Option<Self> {
        Self::ALL.into_iter().find(|k| k.id() == s)
    }
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct FxDef {
    pub id: String,
    pub cell_px: u32,
    pub size: f32,
    pub fps: f32,
    pub loops: bool,
}

#[derive(Debug, Clone, Copy, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ShakeSpec {
    pub amplitude: f32,
    pub duration: f32,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct FxSpritesFile {
    pub effects: Vec<FxDef>,
    pub hit_flash_secs: f32,
    pub general_death_shake: ShakeSpec,
    pub hq_death_shake: ShakeSpec,
}

impl FxSpritesFile {
    pub fn load_from_dir(dir: &Path) -> Result<Self, String> {
        let path = dir.join(FX_SPRITES_FILE);
        let text = std::fs::read_to_string(&path)
            .map_err(|e| format!("fx sprites: read {}: {e}", path.display()))?;
        Self::from_ron(&text)
    }

    pub fn from_ron(text: &str) -> Result<Self, String> {
        let f: Self = ron::from_str(text).map_err(|e| format!("fx sprites: parse: {e}"))?;
        let positive = |v: f32| v.is_finite() && v > 0.0;
        let mut seen = std::collections::BTreeSet::new();
        for d in &f.effects {
            let Some(kind) = FxKind::from_id(&d.id) else {
                return Err(format!("fx sprites: unknown effect `{}`", d.id));
            };
            if !seen.insert(kind) {
                return Err(format!("fx sprites: effect `{}` is listed twice", d.id));
            }
            if d.cell_px == 0 || !positive(d.size) || !positive(d.fps) {
                return Err(format!("fx sprites: `{}` has an invalid size, cell_px, or fps", d.id));
            }
        }
        for k in FxKind::ALL {
            if !seen.contains(&k) {
                return Err(format!("fx sprites: missing effect `{}`", k.id()));
            }
        }
        if !positive(f.hit_flash_secs) {
            return Err("fx sprites: hit_flash_secs must be positive".to_string());
        }
        if !positive(f.general_death_shake.amplitude) || !positive(f.general_death_shake.duration) {
            return Err("fx sprites: general_death_shake must be positive".to_string());
        }
        if !positive(f.hq_death_shake.amplitude) || !positive(f.hq_death_shake.duration) {
            return Err("fx sprites: hq_death_shake must be positive".to_string());
        }
        Ok(f)
    }
}

// ---- loaded sheet handles --------------------------------------------------

type LoadSheet = Box<dyn FnMut(String) -> Handle<Image> + Send + Sync>;
type IsLoaded = Box<dyn Fn(&Handle<Image>) -> bool + Send + Sync>;

/// Lazy-loaded FX sheet handles and timing constants from `fx_sprites.ron`.
#[derive(Resource)]
pub struct FxArt {
    defs: BTreeMap<FxKind, FxDef>,
    sheets: BTreeMap<FxKind, Handle<Image>>,
    load: LoadSheet,
    is_loaded: IsLoaded,
    pub hit_flash_secs: f32,
    pub general_death_shake: ShakeSpec,
    pub hq_death_shake: ShakeSpec,
}

impl FxArt {
    pub fn new(
        file: FxSpritesFile,
        load: impl FnMut(String) -> Handle<Image> + Send + Sync + 'static,
        is_loaded: impl Fn(&Handle<Image>) -> bool + Send + Sync + 'static,
    ) -> Self {
        let defs = file
            .effects
            .into_iter()
            .map(|d| (FxKind::from_id(&d.id).expect("validated FxKind"), d))
            .collect();
        Self {
            defs,
            sheets: BTreeMap::new(),
            load: Box::new(load),
            is_loaded: Box::new(is_loaded),
            hit_flash_secs: file.hit_flash_secs,
            general_death_shake: file.general_death_shake,
            hq_death_shake: file.hq_death_shake,
        }
    }

    pub fn def(&self, kind: FxKind) -> &FxDef {
        &self.defs[&kind]
    }

    /// Lazy-request `sprites/fx/<id>.png`; returns `Some(handle)` once loaded.
    pub fn request(&mut self, kind: FxKind) -> Option<Handle<Image>> {
        let handle = self
            .sheets
            .entry(kind)
            .or_insert_with(|| (self.load)(format!("sprites/fx/{}.png", kind.id())))
            .clone();
        (self.is_loaded)(&handle).then_some(handle)
    }

    /// True once `kind`'s sheet has been requested and finished loading.
    pub fn is_ready(&self, kind: FxKind) -> bool {
        self.sheets.get(&kind).is_some_and(|h| (self.is_loaded)(h))
    }

    pub fn frame_rect(&self, kind: FxKind, frame: usize) -> Rect {
        let c = self.defs[&kind].cell_px as f32;
        let x = (frame % FX_FRAMES) as f32 * c;
        Rect::new(x, 0.0, x + c, c)
    }

    pub fn release_all(&mut self) {
        self.sheets.clear();
    }
}

// ---- components & resources ------------------------------------------------

#[derive(Component, Debug, Clone)]
pub struct FxSprite {
    pub kind: FxKind,
    pub age: f32,
    pub fps: f32,
    pub loops: bool,
    pub tint: Color,
    pub fade_tail: bool,
}

#[derive(Component, Debug, Clone, Copy)]
pub struct BuildingHazardFx {
    pub building: Entity,
    pub kind: FxKind,
}

#[derive(Resource, Default, Debug)]
struct BuildingHazards {
    map: BTreeMap<Entity, (Option<Entity>, Option<Entity>)>,
}

/// Remove all spawned FX sprites and building hazard markers.
pub fn clear(world: &mut World) {
    let gone: Vec<Entity> = world
        .query_filtered::<Entity, Or<(With<FxSprite>, With<BuildingHazardFx>)>>()
        .iter(world)
        .collect();
    for e in gone {
        world.despawn(e);
    }
    if let Some(mut hazards) = world.get_resource_mut::<BuildingHazards>() {
        hazards.map.clear();
    }
}

/// Drop all cached FX sheet handles (e.g. when a campaign battle ends).
pub fn release_all(world: &mut World) {
    if let Some(mut art) = world.get_resource_mut::<FxArt>() {
        art.release_all();
    }
}

/// System set for baked FX sprite spawning and animation.
#[derive(SystemSet, Debug, Clone, PartialEq, Eq, Hash)]
pub struct FxSprites;

/// Register the baked FX sprite player (**the one definition**, F-004).
pub fn add_fx_sprites(app: &mut App) {
    app.init_resource::<BuildingHazards>()
        .add_systems(Startup, load_fx_art)
        .add_systems(
            Update,
            (spawn_fx_sprites, animate_fx_sprites, sync_building_hazards)
                .chain()
                .in_set(FxSprites)
                .after(crate::battle_fx::BattleFx)
                .run_if(resource_exists::<FxArt>),
        );
}

fn load_fx_art(server: Option<Res<AssetServer>>, mut commands: Commands) {
    let Some(server) = server else { return };
    let file = match FxSpritesFile::load_from_dir(Path::new(DATA_DIR)) {
        Ok(f) => f,
        Err(e) => {
            warn!("{e}; FX remain on Gizmos stand-ins");
            return;
        }
    };
    let loader = server.clone();
    let checker = server.clone();
    commands.insert_resource(FxArt::new(
        file,
        move |path| loader.load(path),
        move |h| matches!(checker.load_state(h), bevy::asset::LoadState::Loaded),
    ));
}

// ---- spawning & animating FX sprites ---------------------------------------

#[allow(clippy::too_many_arguments)]
fn spawn_one_shot(
    commands: &mut Commands,
    art: &mut FxArt,
    kind: FxKind,
    pos: Vec3,
    size: Vec2,
    angle: f32,
    tint: Color,
    fade_tail: bool,
    active: &mut usize,
) {
    if *active >= MAX_ACTIVE_ONE_SHOTS {
        return;
    }
    let Some(image) = art.request(kind) else {
        return;
    };
    let def = art.def(kind);
    let rect = art.frame_rect(kind, 0);
    let (fps, loops) = (def.fps, def.loops);
    commands.spawn((
        FxSprite {
            kind,
            age: 0.0,
            fps,
            loops,
            tint,
            fade_tail,
        },
        Sprite {
            image,
            rect: Some(rect),
            custom_size: Some(size),
            color: tint,
            ..default()
        },
        Transform::from_translation(pos).with_rotation(Quat::from_rotation_z(angle)),
    ));
    *active += 1;
}

fn spawn_fx_sprites(
    mut commands: Commands,
    mut art: ResMut<FxArt>,
    mut fx: ResMut<CombatFxState>,
    existing: Query<(), (With<FxSprite>, Without<BuildingHazardFx>)>,
) {
    if fx.pending_sprites.is_empty() {
        return;
    }
    let pending = std::mem::take(&mut fx.pending_sprites);
    let mut active = existing.iter().count();
    for (idx, ev) in pending.into_iter().enumerate() {
        match ev.kind {
            FxEventKind::NemesisCrit { pos } => {
                let sz = art.def(FxKind::Nemesis).size;
                spawn_one_shot(
                    &mut commands,
                    &mut art,
                    FxKind::Nemesis,
                    (pos + Vec2::new(0.0, 8.0)).extend(FX_Z + 0.04),
                    Vec2::splat(sz),
                    0.0,
                    Color::WHITE,
                    false,
                    &mut active,
                );
            }
            FxEventKind::Beam { from, to, color } => {
                let diff = to - from;
                let len = diff.length().max(1.0);
                let angle = diff.to_angle();
                let count = (len / BEAM_SEGMENT_TARGET_LEN).ceil().clamp(1.0, 16.0) as usize;
                let seg_w = len / count as f32;
                let seg_h = art.def(FxKind::Beam).size;
                for s in 0..count {
                    let t = (s as f32 + 0.5) / count as f32;
                    let mid = from.lerp(to, t);
                    spawn_one_shot(
                        &mut commands,
                        &mut art,
                        FxKind::Beam,
                        mid.extend(FX_Z + 0.02),
                        Vec2::new(seg_w, seg_h),
                        angle,
                        color,
                        false,
                        &mut active,
                    );
                }
            }
            FxEventKind::Bolt { from, to, color } => {
                let dir = (to - from).normalize_or(Vec2::X);
                let sz = art.def(FxKind::Muzzle).size;
                spawn_one_shot(
                    &mut commands,
                    &mut art,
                    FxKind::Muzzle,
                    (from + dir * 10.0).extend(FX_Z + 0.02),
                    Vec2::splat(sz),
                    dir.to_angle(),
                    color,
                    false,
                    &mut active,
                );
            }
            FxEventKind::Slash { center, dir, color } => {
                let sz = art.def(FxKind::Slash).size;
                spawn_one_shot(
                    &mut commands,
                    &mut art,
                    FxKind::Slash,
                    center.extend(FX_Z + 0.02),
                    Vec2::splat(sz),
                    dir.normalize_or(Vec2::X).to_angle(),
                    color,
                    false,
                    &mut active,
                );
            }
            FxEventKind::Slam { center, color } => {
                let sz = art.def(FxKind::Slam).size;
                spawn_one_shot(
                    &mut commands,
                    &mut art,
                    FxKind::Slam,
                    center.extend(FX_GROUND_Z),
                    Vec2::splat(sz),
                    0.0,
                    color,
                    false,
                    &mut active,
                );
            }
            FxEventKind::HitSpark { pos } => {
                let sz = art.def(FxKind::Hit).size;
                spawn_one_shot(
                    &mut commands,
                    &mut art,
                    FxKind::Hit,
                    pos.extend(FX_Z + 0.03),
                    Vec2::splat(sz),
                    idx as f32 * 1.13,
                    Color::srgb(1.0, 0.96, 0.86),
                    false,
                    &mut active,
                );
            }
            FxEventKind::BuildingExplosion { pos } => {
                let sz = art.def(FxKind::Explosion).size;
                spawn_one_shot(
                    &mut commands,
                    &mut art,
                    FxKind::Explosion,
                    (pos + Vec2::new(0.0, 16.0)).extend(FX_Z + 0.05),
                    Vec2::splat(sz),
                    0.0,
                    Color::WHITE,
                    false,
                    &mut active,
                );
            }
            FxEventKind::DeathBurst { pos, color } => {
                let hit_sz = art.def(FxKind::Hit).size * 1.5;
                spawn_one_shot(
                    &mut commands,
                    &mut art,
                    FxKind::Hit,
                    (pos + Vec2::new(0.0, 8.0)).extend(FX_Z + 0.01),
                    Vec2::splat(hit_sz),
                    idx as f32 * 0.77,
                    color,
                    true,
                    &mut active,
                );
                let dust_sz = art.def(FxKind::Dust).size;
                spawn_one_shot(
                    &mut commands,
                    &mut art,
                    FxKind::Dust,
                    pos.extend(FX_GROUND_Z),
                    Vec2::splat(dust_sz),
                    0.0,
                    Color::WHITE,
                    false,
                    &mut active,
                );
            }
            FxEventKind::Dust { pos, scale } => {
                let sz = art.def(FxKind::Dust).size * scale;
                spawn_one_shot(
                    &mut commands,
                    &mut art,
                    FxKind::Dust,
                    pos.extend(FX_GROUND_Z),
                    Vec2::splat(sz),
                    0.0,
                    Color::WHITE,
                    false,
                    &mut active,
                );
            }
        }
    }
}

fn animate_fx_sprites(
    time: Res<Time>,
    art: Res<FxArt>,
    mut commands: Commands,
    mut sprites: Query<(Entity, &mut FxSprite, &mut Sprite)>,
) {
    let dt = time.delta_secs();
    for (e, mut fx, mut sprite) in &mut sprites {
        fx.age += dt;
        let raw_frame = (fx.age * fx.fps) as usize;
        if !fx.loops && raw_frame >= FX_FRAMES {
            commands.entity(e).despawn();
            continue;
        }
        let frame = raw_frame % FX_FRAMES;
        sprite.rect = Some(art.frame_rect(fx.kind, frame));
        if fx.fade_tail && !fx.loops && frame >= FX_FRAMES - 2 {
            let total = FX_FRAMES as f32 / fx.fps.max(1e-3);
            let frac = ((total - fx.age) / (2.0 / fx.fps.max(1e-3))).clamp(0.0, 1.0);
            sprite.color = fx.tint.with_alpha(fx.tint.alpha() * frac);
        } else {
            sprite.color = fx.tint;
        }
    }
}

fn spawn_hazard(
    commands: &mut Commands,
    art: &mut FxArt,
    building: Entity,
    kind: FxKind,
    pos: Vec3,
) -> Option<Entity> {
    let image = art.request(kind)?;
    let def = art.def(kind);
    let rect = art.frame_rect(kind, 0);
    let (sz, fps, loops) = (def.size, def.fps, def.loops);
    Some(
        commands
            .spawn((
                BuildingHazardFx { building, kind },
                FxSprite {
                    kind,
                    age: 0.0,
                    fps,
                    loops,
                    tint: Color::WHITE,
                    fade_tail: false,
                },
                Sprite {
                    image,
                    rect: Some(rect),
                    custom_size: Some(Vec2::splat(sz)),
                    color: Color::WHITE,
                    ..default()
                },
                Transform::from_translation(pos),
            ))
            .id(),
    )
}

fn sync_building_hazards(
    mut commands: Commands,
    mut art: ResMut<FxArt>,
    base_art: Option<Res<BaseArt>>,
    mut hazards: ResMut<BuildingHazards>,
    buildings: Query<(Entity, &Building, &Position, Option<&Health>)>,
) {
    let mut alive = BTreeMap::new();
    for (e, b, pos, hp) in &buildings {
        let (want_smoke, want_fire) = match hp {
            Some(h) if h.max > 0 => {
                let r = h.current as u64 * 3;
                (r < h.max as u64 * 2, r < h.max as u64)
            }
            _ => (false, false),
        };
        let bldg_sz = base_art
            .as_deref()
            .and_then(|ba| ba.building_size(b.def))
            .unwrap_or(BUILDING_SIZE);
        alive.insert(e, (pos.0, bldg_sz, want_smoke, want_fire));
    }

    // Remove hazards for destroyed or repaired buildings.
    let mut next_map = BTreeMap::new();
    for (b, (mut smoke, mut fire)) in std::mem::take(&mut hazards.map) {
        let Some(&(pos, sz, want_smoke, want_fire)) = alive.get(&b) else {
            if let Some(s) = smoke {
                commands.entity(s).despawn();
            }
            if let Some(f) = fire {
                commands.entity(f).despawn();
            }
            continue;
        };
        if !want_smoke {
            if let Some(s) = smoke.take() {
                commands.entity(s).despawn();
            }
        } else if let Some(s) = smoke {
            commands
                .entity(s)
                .insert(Transform::from_translation((pos + Vec2::new(0.0, sz * 0.28)).extend(FX_Z + 0.01)));
        }
        if !want_fire {
            if let Some(f) = fire.take() {
                commands.entity(f).despawn();
            }
        } else if let Some(f) = fire {
            commands
                .entity(f)
                .insert(Transform::from_translation((pos + Vec2::new(8.0, sz * 0.14)).extend(FX_Z + 0.02)));
        }
        next_map.insert(b, (smoke, fire));
    }

    // Spawn missing hazards for newly damaged/critical buildings.
    for (b, (pos, sz, want_smoke, want_fire)) in alive {
        if !want_smoke && !want_fire {
            continue;
        }
        let entry = next_map.entry(b).or_insert((None, None));
        if want_smoke && entry.0.is_none() {
            entry.0 = spawn_hazard(
                &mut commands,
                &mut art,
                b,
                FxKind::Smoke,
                (pos + Vec2::new(0.0, sz * 0.28)).extend(FX_Z + 0.01),
            );
        }
        if want_fire && entry.1.is_none() {
            entry.1 = spawn_hazard(
                &mut commands,
                &mut art,
                b,
                FxKind::Fire,
                (pos + Vec2::new(8.0, sz * 0.14)).extend(FX_Z + 0.02),
            );
        }
    }
    hazards.map = next_map;
}

#[cfg(test)]
#[path = "fx_sprites_tests.rs"]
mod tests;
