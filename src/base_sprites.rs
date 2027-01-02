//! Buildings and resource nodes drawn from baked single-row sprite sheets.
//!
//! Presentation only: reads sim state (`Building`, `Health`, `ProductionQueue`,
//! `ResourceNode`, `LeyWell`) and never mutates it. Unlisted structures or
//! sheets still loading keep the coloured squares of [`crate::ui`].

use std::collections::{BTreeMap, BTreeSet};
use std::path::Path;

use bevy::prelude::*;
use bevy::sprite::Anchor;
use serde::Deserialize;

use crate::client::{team_accent_color, well_color, NationPick, PickPhase, PLAYER_FACTION, SIDE_COLORS};
use crate::ground::{depth, LYING_Z, STANDING_Z, WELL_Z};
use crate::sim::combat::Health;
use crate::sim::content::Content;
use crate::sim::economy::{Building, ProductionQueue};
use crate::sim::nation::NationRules;
use crate::sim::three::{LeyWell, WellState};
use crate::sim::{Faction, Position, ResourceNode};
use crate::unit_sprites::shadow_image;

pub const BASE_SPRITES_FILE: &str = "base_sprites.ron";

const GROUND: Anchor = Anchor(Vec2::new(0.0, 1.0 / 3.0 - 0.5));
const LAYER_STEP: f32 = 1e-5;

// ---- the data file ---------------------------------------------------------

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct BuildingSpriteDef {
    pub building: String,
    pub asset: String,
    pub cell_px: u32,
    pub size: f32,
    pub shadow: (f32, f32),
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct AlloySpriteDef {
    pub asset: String,
    pub cell_px: u32,
    pub size: f32,
    pub shadow: (f32, f32),
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct WellSpriteDef {
    pub asset: String,
    pub cell_px: u32,
    pub size: f32,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct BaseRates {
    pub idle: f32,
    pub work: f32,
    pub damaged: f32,
    pub critical: f32,
    pub well_idle: f32,
    pub well_held: f32,
    pub well_contested: f32,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct BaseSpritesFile {
    pub buildings: Vec<BuildingSpriteDef>,
    pub alloy: AlloySpriteDef,
    pub ley_well: WellSpriteDef,
    pub rates: BaseRates,
}

impl BaseSpritesFile {
    pub fn load_from_dir(dir: &Path, content: &Content) -> Result<Self, String> {
        let path = dir.join(BASE_SPRITES_FILE);
        let text = std::fs::read_to_string(&path)
            .map_err(|e| format!("base sprites: read {}: {e}", path.display()))?;
        Self::from_ron(&text, content)
    }

    pub fn from_ron(text: &str, content: &Content) -> Result<Self, String> {
        let f: Self = ron::from_str(text).map_err(|e| format!("base sprites: parse: {e}"))?;
        let positive = |v: f32| v.is_finite() && v > 0.0;
        for (i, d) in f.buildings.iter().enumerate() {
            if content.building_index(&d.building).is_none() {
                return Err(format!("base sprites: unknown building `{}`", d.building));
            }
            if f.buildings[..i].iter().any(|o| o.building == d.building) {
                return Err(format!("base sprites: building `{}` is listed twice", d.building));
            }
            if d.asset.is_empty() || d.cell_px == 0 || !positive(d.size) || !positive(d.shadow.0) || !positive(d.shadow.1) {
                return Err(format!("base sprites: `{}` has an invalid size or asset name", d.building));
            }
        }
        if f.alloy.asset.is_empty() || f.alloy.cell_px == 0 || !positive(f.alloy.size) || !positive(f.alloy.shadow.0) || !positive(f.alloy.shadow.1) {
            return Err("base sprites: alloy has an invalid size or asset name".to_string());
        }
        if f.ley_well.asset.is_empty() || f.ley_well.cell_px == 0 || !positive(f.ley_well.size) {
            return Err("base sprites: ley_well has an invalid size or asset name".to_string());
        }
        let r = &f.rates;
        if ![r.idle, r.work, r.damaged, r.critical, r.well_idle, r.well_held, r.well_contested]
            .into_iter()
            .all(positive)
        {
            return Err("base sprites: every rate must be positive".to_string());
        }
        Ok(f)
    }
}

// ---- clips -----------------------------------------------------------------

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BuildingClip {
    Idle,
    Work,
    Damaged,
    Critical,
    Ruin,
}

impl BuildingClip {
    pub const ALL: [BuildingClip; 5] = [
        BuildingClip::Idle,
        BuildingClip::Work,
        BuildingClip::Damaged,
        BuildingClip::Critical,
        BuildingClip::Ruin,
    ];

    pub fn name(self) -> &'static str {
        match self {
            BuildingClip::Idle => "idle",
            BuildingClip::Work => "work",
            BuildingClip::Damaged => "damaged",
            BuildingClip::Critical => "critical",
            BuildingClip::Ruin => "ruin",
        }
    }

    pub fn frames(self) -> usize {
        match self {
            BuildingClip::Ruin => 1,
            _ => 8,
        }
    }

    fn rate(self, r: &BaseRates) -> f32 {
        match self {
            BuildingClip::Idle => r.idle,
            BuildingClip::Work => r.work,
            BuildingClip::Damaged => r.damaged,
            BuildingClip::Critical => r.critical,
            BuildingClip::Ruin => 1.0,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum AlloyState {
    Full,
    Half,
    Low,
    Empty,
}

impl AlloyState {
    pub const ALL: [AlloyState; 4] = [
        AlloyState::Full,
        AlloyState::Half,
        AlloyState::Low,
        AlloyState::Empty,
    ];

    pub fn name(self) -> &'static str {
        match self {
            AlloyState::Full => "full",
            AlloyState::Half => "half",
            AlloyState::Low => "low",
            AlloyState::Empty => "empty",
        }
    }

    pub fn of(current: u32, initial: u32) -> Self {
        if current == 0 || initial == 0 {
            AlloyState::Empty
        } else {
            let pct = (current as u64 * 100) / initial as u64;
            if pct > 66 {
                AlloyState::Full
            } else if pct > 33 {
                AlloyState::Half
            } else {
                AlloyState::Low
            }
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum WellClip {
    Idle,
    Held,
    Contested,
}

impl WellClip {
    pub const ALL: [WellClip; 3] = [WellClip::Idle, WellClip::Held, WellClip::Contested];

    pub fn name(self) -> &'static str {
        match self {
            WellClip::Idle => "idle",
            WellClip::Held => "held",
            WellClip::Contested => "contested",
        }
    }

    pub fn of(state: WellState) -> Self {
        match state {
            WellState::Empty => WellClip::Idle,
            WellState::Held(_) => WellClip::Held,
            WellState::Contested => WellClip::Contested,
        }
    }

    fn rate(self, r: &BaseRates) -> f32 {
        match self {
            WellClip::Idle => r.well_idle,
            WellClip::Held => r.well_held,
            WellClip::Contested => r.well_contested,
        }
    }
}

// ---- loaded art sets -------------------------------------------------------

struct BuildingArtSet {
    def: BuildingSpriteDef,
    base: Option<[Handle<Image>; 5]>,
    team: Option<[Handle<Image>; 5]>,
}

impl BuildingArtSet {
    fn release(&mut self) {
        self.base = None;
        self.team = None;
    }
}

struct AlloyArtSet {
    def: AlloySpriteDef,
    states: Option<[Handle<Image>; 4]>,
}

struct WellArtSet {
    def: WellSpriteDef,
    base: Option<[Handle<Image>; 3]>,
    team: Option<[Handle<Image>; 3]>,
}

impl WellArtSet {
    fn release(&mut self) {
        self.base = None;
        self.team = None;
    }
}

type LoadSheet = Box<dyn FnMut(String) -> Handle<Image> + Send + Sync>;
type IsLoaded = Box<dyn Fn(&Handle<Image>) -> bool + Send + Sync>;

/// Lazy on-demand sprite atlas for buildings, Alloy deposits, and ley-wells.
#[derive(Resource)]
pub struct BaseArt {
    buildings: BTreeMap<usize, BuildingArtSet>,
    alloy: AlloyArtSet,
    ley_well: WellArtSet,
    load: LoadSheet,
    is_loaded: IsLoaded,
    shadow: Handle<Image>,
    rates: BaseRates,
}

impl BaseArt {
    pub fn new(
        file: BaseSpritesFile,
        content: &Content,
        shadow: Handle<Image>,
        load: impl FnMut(String) -> Handle<Image> + Send + Sync + 'static,
        is_loaded: impl Fn(&Handle<Image>) -> bool + Send + Sync + 'static,
    ) -> Self {
        let mut buildings = BTreeMap::new();
        for def in file.buildings {
            let idx = content.building_index(&def.building).expect("BaseSpritesFile validated building id");
            buildings.insert(idx, BuildingArtSet { def, base: None, team: None });
        }
        Self {
            buildings,
            alloy: AlloyArtSet { def: file.alloy, states: None },
            ley_well: WellArtSet { def: file.ley_well, base: None, team: None },
            load: Box::new(load),
            is_loaded: Box::new(is_loaded),
            shadow,
            rates: file.rates,
        }
    }

    pub fn building_size(&self, def: usize) -> Option<f32> {
        self.buildings.get(&def).map(|s| s.def.size)
    }

    fn request_building(&mut self, def: usize) -> bool {
        let Some(set) = self.buildings.get_mut(&def) else { return false };
        let id = &set.def.asset;
        if set.base.is_none() {
            set.base = Some(BuildingClip::ALL.map(|c| (self.load)(format!("sprites/{id}/{id}_{}.png", c.name()))));
        }
        if set.team.is_none() {
            set.team = Some(BuildingClip::ALL.map(|c| (self.load)(format!("sprites/{id}/{id}_{}_team.png", c.name()))));
        }
        let base_ok = set.base.as_ref().is_some_and(|a| a.iter().all(|h| (self.is_loaded)(h)));
        let team_ok = set.team.as_ref().is_some_and(|a| a.iter().all(|h| (self.is_loaded)(h)));
        base_ok && team_ok
    }

    fn request_alloy(&mut self) -> bool {
        let id = &self.alloy.def.asset;
        if self.alloy.states.is_none() {
            self.alloy.states = Some(AlloyState::ALL.map(|s| (self.load)(format!("sprites/{id}/{id}_{}.png", s.name()))));
        }
        self.alloy.states.as_ref().is_some_and(|a| a.iter().all(|h| (self.is_loaded)(h)))
    }

    fn request_well(&mut self) -> bool {
        let id = &self.ley_well.def.asset;
        if self.ley_well.base.is_none() {
            self.ley_well.base = Some(WellClip::ALL.map(|c| (self.load)(format!("sprites/{id}/{id}_{}.png", c.name()))));
        }
        if self.ley_well.team.is_none() {
            self.ley_well.team = Some(WellClip::ALL.map(|c| (self.load)(format!("sprites/{id}/{id}_{}_team.png", c.name()))));
        }
        let base_ok = self.ley_well.base.as_ref().is_some_and(|a| a.iter().all(|h| (self.is_loaded)(h)));
        let team_ok = self.ley_well.team.as_ref().is_some_and(|a| a.iter().all(|h| (self.is_loaded)(h)));
        base_ok && team_ok
    }

    fn building_cell(&self, def: usize, clip: BuildingClip, frame: usize) -> Option<(Handle<Image>, Rect)> {
        let set = self.buildings.get(&def)?;
        let c = set.def.cell_px as f32;
        let f = (frame % clip.frames()) as f32;
        Some((set.base.as_ref()?[clip as usize].clone(), Rect::from_corners(Vec2::new(f * c, 0.0), Vec2::new((f + 1.0) * c, c))))
    }

    fn building_team_cell(&self, def: usize, clip: BuildingClip, frame: usize) -> Option<(Handle<Image>, Rect)> {
        let set = self.buildings.get(&def)?;
        let c = set.def.cell_px as f32;
        let f = (frame % clip.frames()) as f32;
        Some((set.team.as_ref()?[clip as usize].clone(), Rect::from_corners(Vec2::new(f * c, 0.0), Vec2::new((f + 1.0) * c, c))))
    }

    fn well_cell(&self, clip: WellClip, frame: usize) -> Option<(Handle<Image>, Rect)> {
        let c = self.ley_well.def.cell_px as f32;
        let f = (frame % 8) as f32;
        Some((self.ley_well.base.as_ref()?[clip as usize].clone(), Rect::from_corners(Vec2::new(f * c, 0.0), Vec2::new((f + 1.0) * c, c))))
    }

    fn well_team_cell(&self, clip: WellClip, frame: usize) -> Option<(Handle<Image>, Rect)> {
        let c = self.ley_well.def.cell_px as f32;
        let f = (frame % 8) as f32;
        Some((self.ley_well.team.as_ref()?[clip as usize].clone(), Rect::from_corners(Vec2::new(f * c, 0.0), Vec2::new((f + 1.0) * c, c))))
    }
}

fn load_base_art(
    server: Option<Res<AssetServer>>,
    images: Option<ResMut<Assets<Image>>>,
    content: Res<Content>,
    mut commands: Commands,
) {
    let (Some(server), Some(mut images)) = (server, images) else { return };
    match BaseSpritesFile::load_from_dir(Path::new(crate::sim::content::DATA_DIR), &content) {
        Ok(file) => {
            let shadow = images.add(shadow_image());
            let (load, loaded) = (server.clone(), server.clone());
            commands.insert_resource(BaseArt::new(
                file,
                &content,
                shadow,
                move |path| load.load(path),
                move |h| loaded.is_loaded_with_dependencies(h),
            ));
        }
        Err(e) => error!("{e} - buildings and nodes keep their coloured squares"),
    }
}

// ---- components & state tracking -------------------------------------------

#[derive(Component, Debug, Clone)]
pub struct BuildingAnim {
    pub def: usize,
    pub faction: Faction,
    pub clip: BuildingClip,
    pub at: f32,
    pub pos: Vec2,
    pub team_color: Color,
}

impl BuildingAnim {
    pub fn frame(&self) -> usize {
        (self.at as usize) % self.clip.frames()
    }
}

#[derive(Component)]
pub struct BuildingRuin(pub usize);

#[derive(Component, Debug, Clone, Copy)]
pub struct AlloyNodeAnim {
    pub initial_amount: u32,
    pub state: AlloyState,
}

#[derive(Component, Debug, Clone)]
pub struct LeyWellAnim {
    pub clip: WellClip,
    pub at: f32,
    pub team_color: Color,
}

impl LeyWellAnim {
    pub fn frame(&self) -> usize {
        (self.at as usize) % 8
    }
}

#[derive(Component, Debug, Clone, Copy, PartialEq, Eq)]
pub struct BaseTeamLayer;

#[derive(Resource, Default)]
pub struct OnFieldBuildings {
    seen: BTreeMap<Entity, BuildingAnim>,
}

/// Remove ruins and forget tracked buildings when a battle is cleared or restarted.
pub fn clear(world: &mut World) {
    let ruins: Vec<Entity> = world.query_filtered::<Entity, With<BuildingRuin>>().iter(world).collect();
    for e in ruins {
        world.despawn(e);
    }
    if let Some(mut seen) = world.get_resource_mut::<OnFieldBuildings>() {
        seen.seen.clear();
    }
}

/// Release all loaded building/resource sheets when a campaign battle ends.
pub fn release_all(world: &mut World) {
    if let Some(mut art) = world.get_resource_mut::<BaseArt>() {
        art.buildings.values_mut().for_each(BuildingArtSet::release);
        art.alloy.states = None;
        art.ley_well.release();
    }
}

#[derive(SystemSet, Debug, Clone, PartialEq, Eq, Hash)]
pub struct BaseSprites;

/// Register the building/resource sprite player (**the one definition**, F-004).
pub fn add_base_sprites(app: &mut App) {
    app.init_resource::<OnFieldBuildings>()
        .add_systems(Startup, load_base_art)
        .add_systems(
            Update,
            (
                dress_buildings,
                animate_buildings,
                leave_ruins,
                dress_alloy_nodes,
                update_alloy_nodes,
                dress_wells,
                animate_wells,
                release_unused,
            )
                .chain()
                .in_set(BaseSprites)
                .after(crate::sim::replay::record_state_hash)
                .run_if(resource_exists::<BaseArt>),
        );
}

fn building_team_color(
    content: &Content,
    pick: Option<&NationPick>,
    rules: Option<&NationRules>,
    faction: Faction,
) -> Color {
    if let Some(p) = pick {
        if p.phase != PickPhase::Playing {
            let n = if faction == PLAYER_FACTION { p.player } else { p.opponent };
            return n
                .and_then(|k| content.nations.get(k))
                .map_or_else(
                    || SIDE_COLORS[if faction == Faction::A { 0 } else { 1 }],
                    |nat| Color::linear_rgb(nat.accent.0, nat.accent.1, nat.accent.2),
                );
        }
    }
    team_accent_color(content, rules, faction)
}

#[allow(clippy::type_complexity)]
fn dress_buildings(
    mut art: ResMut<BaseArt>,
    content: Res<Content>,
    pick: Option<Res<NationPick>>,
    rules: Option<Res<NationRules>>,
    new: Query<(Entity, &Building, &Faction, &Position), (With<Sprite>, Without<BuildingAnim>)>,
    mut commands: Commands,
) {
    for (e, b, faction, pos) in &new {
        if !art.request_building(b.def) {
            continue;
        }
        let color = building_team_color(&content, pick.as_deref(), rules.as_deref(), *faction);
        let Some((base_img, base_rect)) = art.building_cell(b.def, BuildingClip::Idle, 0) else { continue };
        let Some((team_img, team_rect)) = art.building_team_cell(b.def, BuildingClip::Idle, 0) else { continue };
        let sz = art.buildings[&b.def].def.size;
        let (sw, sh) = art.buildings[&b.def].def.shadow;
        commands
            .entity(e)
            .insert((
                Sprite {
                    image: base_img,
                    rect: Some(base_rect),
                    custom_size: Some(Vec2::splat(sz)),
                    color: Color::WHITE,
                    ..default()
                },
                GROUND,
                BuildingAnim {
                    def: b.def,
                    faction: *faction,
                    clip: BuildingClip::Idle,
                    at: 0.0,
                    pos: pos.0,
                    team_color: color,
                },
            ))
            .with_children(|c| {
                c.spawn((
                    Sprite {
                        image: art.shadow.clone(),
                        custom_size: Some(Vec2::new(sw, sh)),
                        ..default()
                    },
                    Transform::from_xyz(0.0, 0.0, -LAYER_STEP),
                ));
                c.spawn((
                    Sprite {
                        image: team_img,
                        rect: Some(team_rect),
                        custom_size: Some(Vec2::splat(sz)),
                        color,
                        ..default()
                    },
                    GROUND,
                    Transform::from_xyz(0.0, 0.0, 0.5 * LAYER_STEP),
                    BaseTeamLayer,
                ));
            });
    }
}

fn choose_building_clip(health: Option<&Health>, queue: Option<&ProductionQueue>) -> BuildingClip {
    if let Some(hp) = health {
        if hp.max > 0 {
            let ratio = hp.current as u64 * 3;
            if ratio < hp.max as u64 {
                return BuildingClip::Critical;
            }
            if ratio < hp.max as u64 * 2 {
                return BuildingClip::Damaged;
            }
        }
    }
    if queue.is_some_and(|q| !q.items.is_empty()) {
        BuildingClip::Work
    } else {
        BuildingClip::Idle
    }
}

#[allow(clippy::type_complexity, clippy::too_many_arguments)]
fn animate_buildings(
    time: Res<Time>,
    art: Res<BaseArt>,
    content: Res<Content>,
    pick: Option<Res<NationPick>>,
    rules: Option<Res<NationRules>>,
    mut buildings: Query<
        (
            &mut BuildingAnim,
            &Position,
            Option<&Health>,
            Option<&ProductionQueue>,
            &mut Sprite,
            &mut Transform,
            Option<&Children>,
        ),
        Without<BaseTeamLayer>,
    >,
    mut team_layers: Query<&mut Sprite, (With<BaseTeamLayer>, Without<BuildingAnim>)>,
) {
    let dt = time.delta_secs();
    for (mut anim, pos, hp, queue, mut sprite, mut tf, children) in &mut buildings {
        let want = choose_building_clip(hp, queue);
        if anim.clip != want {
            anim.clip = want;
            anim.at = 0.0;
        } else {
            anim.at = (anim.at + dt * anim.clip.rate(&art.rates)) % anim.clip.frames() as f32;
        }
        anim.pos = pos.0;
        anim.team_color = building_team_color(&content, pick.as_deref(), rules.as_deref(), anim.faction);
        let f = anim.frame();
        if let Some((img, rect)) = art.building_cell(anim.def, anim.clip, f) {
            sprite.image = img;
            sprite.rect = Some(rect);
            sprite.color = Color::WHITE;
        }
        tf.translation.z = depth(pos.0.y, STANDING_Z);
        for child in children.into_iter().flatten() {
            if let Ok(mut ts) = team_layers.get_mut(*child) {
                if let Some((img, rect)) = art.building_team_cell(anim.def, anim.clip, f) {
                    ts.image = img;
                    ts.rect = Some(rect);
                }
                ts.color = anim.team_color;
            }
        }
    }
}

fn leave_ruins(
    art: Res<BaseArt>,
    mut seen: ResMut<OnFieldBuildings>,
    buildings: Query<(Entity, &BuildingAnim)>,
    mut commands: Commands,
) {
    let now: BTreeMap<Entity, BuildingAnim> = buildings.iter().map(|(e, a)| (e, a.clone())).collect();
    let before = std::mem::replace(&mut seen.seen, now);
    for (e, anim) in before {
        if seen.seen.contains_key(&e) {
            continue;
        }
        let Some((base_img, base_rect)) = art.building_cell(anim.def, BuildingClip::Ruin, 0) else { continue };
        let sz = art.buildings[&anim.def].def.size;
        let ruin = commands
            .spawn((
                BuildingRuin(anim.def),
                Sprite {
                    image: base_img,
                    rect: Some(base_rect),
                    custom_size: Some(Vec2::splat(sz)),
                    ..default()
                },
                GROUND,
                Transform::from_translation(anim.pos.extend(depth(anim.pos.y, LYING_Z))),
            ))
            .id();
        if let Some((team_img, team_rect)) = art.building_team_cell(anim.def, BuildingClip::Ruin, 0) {
            commands.entity(ruin).with_children(|c| {
                c.spawn((
                    Sprite {
                        image: team_img,
                        rect: Some(team_rect),
                        custom_size: Some(Vec2::splat(sz)),
                        color: anim.team_color,
                        ..default()
                    },
                    GROUND,
                    Transform::from_xyz(0.0, 0.0, 0.5 * LAYER_STEP),
                ));
            });
        }
    }
}

#[allow(clippy::type_complexity)]
fn dress_alloy_nodes(
    mut art: ResMut<BaseArt>,
    new: Query<(Entity, &ResourceNode), (With<Sprite>, Without<AlloyNodeAnim>)>,
    mut commands: Commands,
) {
    for (e, node) in &new {
        if !art.request_alloy() {
            continue;
        }
        let state = AlloyState::of(node.amount, node.amount.max(1));
        let img = art.alloy.states.as_ref().unwrap()[state as usize].clone();
        let sz = art.alloy.def.size;
        let (sw, sh) = art.alloy.def.shadow;
        let c = art.alloy.def.cell_px as f32;
        commands
            .entity(e)
            .insert((
                Sprite {
                    image: img,
                    rect: Some(Rect::from_corners(Vec2::ZERO, Vec2::splat(c))),
                    custom_size: Some(Vec2::splat(sz)),
                    color: Color::WHITE,
                    ..default()
                },
                GROUND,
                AlloyNodeAnim {
                    initial_amount: node.amount.max(1),
                    state,
                },
            ))
            .with_children(|child| {
                child.spawn((
                    Sprite {
                        image: art.shadow.clone(),
                        custom_size: Some(Vec2::new(sw, sh)),
                        ..default()
                    },
                    Transform::from_xyz(0.0, 0.0, -LAYER_STEP),
                ));
            });
    }
}

fn update_alloy_nodes(
    art: Res<BaseArt>,
    mut nodes: Query<(&ResourceNode, &mut AlloyNodeAnim, &mut Sprite)>,
) {
    let Some(states) = art.alloy.states.as_ref() else { return };
    for (node, mut anim, mut sprite) in &mut nodes {
        let want = AlloyState::of(node.amount, anim.initial_amount);
        if want != anim.state {
            anim.state = want;
            sprite.image = states[want as usize].clone();
        }
    }
}

#[allow(clippy::type_complexity)]
fn dress_wells(
    mut art: ResMut<BaseArt>,
    content: Res<Content>,
    rules: Option<Res<NationRules>>,
    new: Query<(Entity, &Position, &LeyWell), (With<Sprite>, Without<LeyWellAnim>)>,
    mut commands: Commands,
) {
    for (e, pos, well) in &new {
        if !art.request_well() {
            continue;
        }
        let clip = WellClip::of(well.state());
        let color = well_color(&content, rules.as_deref(), well.state());
        let Some((base_img, base_rect)) = art.well_cell(clip, 0) else { continue };
        let Some((team_img, team_rect)) = art.well_team_cell(clip, 0) else { continue };
        let sz = art.ley_well.def.size;
        commands
            .entity(e)
            .insert((
                Sprite {
                    image: base_img,
                    rect: Some(base_rect),
                    custom_size: Some(Vec2::splat(sz)),
                    color: Color::WHITE,
                    ..default()
                },
                GROUND,
                Transform::from_translation(pos.0.extend(WELL_Z)),
                LeyWellAnim {
                    clip,
                    at: 0.0,
                    team_color: color,
                },
            ))
            .with_children(|c| {
                c.spawn((
                    Sprite {
                        image: team_img,
                        rect: Some(team_rect),
                        custom_size: Some(Vec2::splat(sz)),
                        color,
                        ..default()
                    },
                    GROUND,
                    Transform::from_xyz(0.0, 0.0, 0.5 * LAYER_STEP),
                    BaseTeamLayer,
                ));
            });
    }
}

#[allow(clippy::type_complexity)]
fn animate_wells(
    time: Res<Time>,
    art: Res<BaseArt>,
    content: Res<Content>,
    rules: Option<Res<NationRules>>,
    mut wells: Query<(&LeyWell, &mut LeyWellAnim, &mut Sprite, Option<&Children>), Without<BaseTeamLayer>>,
    mut team_layers: Query<&mut Sprite, (With<BaseTeamLayer>, Without<LeyWellAnim>)>,
) {
    let dt = time.delta_secs();
    for (well, mut anim, mut sprite, children) in &mut wells {
        let want = WellClip::of(well.state());
        if anim.clip != want {
            anim.clip = want;
            anim.at = 0.0;
        } else {
            anim.at = (anim.at + dt * anim.clip.rate(&art.rates)) % 8.0;
        }
        anim.team_color = well_color(&content, rules.as_deref(), well.state());
        let f = anim.frame();
        if let Some((img, rect)) = art.well_cell(anim.clip, f) {
            sprite.image = img;
            sprite.rect = Some(rect);
            sprite.color = Color::WHITE;
        }
        for child in children.into_iter().flatten() {
            if let Ok(mut ts) = team_layers.get_mut(*child) {
                if let Some((img, rect)) = art.well_team_cell(anim.clip, f) {
                    ts.image = img;
                    ts.rect = Some(rect);
                }
                ts.color = anim.team_color;
            }
        }
    }
}

fn release_unused(
    mut art: ResMut<BaseArt>,
    buildings: Query<&Building>,
    ruins: Query<&BuildingRuin>,
    alloy: Query<(), With<ResourceNode>>,
    wells: Query<(), With<LeyWell>>,
) {
    let shown: BTreeSet<usize> = buildings
        .iter()
        .map(|b| b.def)
        .chain(ruins.iter().map(|r| r.0))
        .collect();
    for (def, set) in &mut art.buildings {
        if !shown.contains(def) {
            set.release();
        }
    }
    if alloy.is_empty() {
        art.alloy.states = None;
    }
    if wells.is_empty() {
        art.ley_well.release();
    }
}

#[cfg(test)]
#[path = "base_sprites_tests.rs"]
mod tests;
