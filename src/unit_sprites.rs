//! Units drawn from baked sprite sheets: which clip, frame and direction each
//! one shows, and the wreck it leaves when it dies.
//!
//! Presentation. It reads the sim and changes none of it: a clip is chosen
//! from what a tick did to a unit (it moved, it struck, it is about to
//! strike), once per sim tick, and its frames then advance on the frame clock.
//! The sheets come from `assets/data/unit_sprites.ron`; a unit without any
//! keeps the coloured square of [`crate::ui::attach_visuals`].
//!
//! How it looks is the user's to judge on the Mac (F-100).

use std::collections::{BTreeMap, BTreeSet};
use std::path::Path;

use bevy::asset::RenderAssetUsages;
use bevy::prelude::*;
use bevy::render::render_resource::{Extent3d, TextureDimension, TextureFormat};
use bevy::sprite::Anchor;
use serde::Deserialize;

use crate::client::team_accent_color;
use crate::sim::battle::{AuraRank, BattleState};
use crate::sim::economy::{GatherPhase, UnitDefIdx};
use crate::sim::nation::NationRules;
use crate::sim::replay::SimId;
use crate::sim::{AttackCooldown, Content, Faction, GatherTarget, MatchState, Position, Target};

/// Frames in a clip, and directions in a sheet.
pub const FRAMES: usize = 8;
pub const DIRS: usize = 8;
/// The attack frame on which the blow lands, counted from 0.
pub const HIT_FRAME: usize = 3;
pub const SPRITES_FILE: &str = "unit_sprites.ron";

/// Movement in one tick below this (world units) is jostling, not travel.
const MOVE_EPSILON: f32 = 0.05;
/// Ticks without movement before a travelling unit is shown standing.
const STILL_TICKS: u32 = 6;
/// Seconds without a sim tick (a decided battle) before units stand idle.
const PAUSE_SECS: f32 = 0.2;
/// A unit keeps its direction until it is this far (degrees) past the edge of
/// it, so one aimed along an edge does not flicker between two.
const TURN_SLACK: f32 = 5.0;

// ---- the data file ---------------------------------------------------------

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct SpriteDef {
    pub unit: String,
    pub ranks: usize,
    /// Whether this unit has a neutral-grey `_team` overlay sheet tinted by
    /// nation accent (`nations.ron`) or `SIDE_COLORS`.
    #[serde(default)]
    pub team: bool,
    pub cell_px: u32,
    pub size: f32,
    pub shadow: (f32, f32),
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Rates {
    pub idle: f32,
    pub travel: f32,
    pub attack: f32,
    pub death: f32,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct SpritesFile {
    pub units: Vec<SpriteDef>,
    pub rates: Rates,
    pub windup_ticks: u32,
    pub death_hold_secs: f32,
}

impl SpritesFile {
    pub fn load_from_dir(dir: &Path, content: &Content) -> Result<Self, String> {
        let path = dir.join(SPRITES_FILE);
        let text = std::fs::read_to_string(&path)
            .map_err(|e| format!("unit sprites: read {}: {e}", path.display()))?;
        Self::from_ron(&text, content)
    }

    /// Parse and validate: known units, each once, and usable numbers.
    pub fn from_ron(text: &str, content: &Content) -> Result<Self, String> {
        let f: Self = ron::from_str(text).map_err(|e| format!("unit sprites: parse: {e}"))?;
        let positive = |v: f32| v.is_finite() && v > 0.0;
        for (i, d) in f.units.iter().enumerate() {
            if unit_index(content, &d.unit).is_none() {
                return Err(format!("unit sprites: unknown unit `{}`", d.unit));
            }
            if f.units[..i].iter().any(|o| o.unit == d.unit) {
                return Err(format!("unit sprites: unit `{}` is listed twice", d.unit));
            }
            if d.cell_px == 0 || !positive(d.size) || !positive(d.shadow.0) || !positive(d.shadow.1) {
                return Err(format!("unit sprites: `{}` has a size that is not positive", d.unit));
            }
        }
        let r = &f.rates;
        if ![r.idle, r.travel, r.attack, r.death].into_iter().all(positive) {
            return Err("unit sprites: every rate must be positive".to_string());
        }
        if f.windup_ticks == 0 {
            return Err("unit sprites: windup_ticks must be at least 1".to_string());
        }
        if !f.death_hold_secs.is_finite() || f.death_hold_secs < 0.0 {
            return Err("unit sprites: death_hold_secs must be 0 or more".to_string());
        }
        Ok(f)
    }
}

/// The `UnitDefIdx` of a roster unit or a General.
fn unit_index(content: &Content, id: &str) -> Option<usize> {
    content.unit_index(id).or_else(|| content.general_index(id))
}

// ---- the loaded sheets -----------------------------------------------------

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Clip {
    Idle,
    Move,
    Attack,
    Death,
}

impl Clip {
    pub const ALL: [Clip; 4] = [Clip::Idle, Clip::Move, Clip::Attack, Clip::Death];

    fn name(self) -> &'static str {
        match self {
            Clip::Idle => "idle",
            Clip::Move => "move",
            Clip::Attack => "attack",
            Clip::Death => "death",
        }
    }

    fn rate(self, r: &Rates) -> f32 {
        match self {
            Clip::Idle => r.idle,
            Clip::Move => r.travel,
            Clip::Attack => r.attack,
            Clip::Death => r.death,
        }
    }

    fn loops(self) -> bool {
        matches!(self, Clip::Idle | Clip::Move)
    }
}

struct ArtSet {
    def: SpriteDef,
    /// `sheets[layer][clip]`: the figure, then one layer per rank. Only the
    /// layers asked for so far; none while the unit is not on the field.
    sheets: Vec<[Handle<Image>; 4]>,
    /// Optional neutral-grey `_team` overlay sheets (`def.team == true`),
    /// loaded lazily alongside `sheets` and released with them.
    team: Option<[Handle<Image>; 4]>,
}

impl ArtSet {
    fn release(&mut self) {
        self.sheets.clear();
        self.team = None;
    }
}

type LoadSheet = Box<dyn FnMut(String) -> Handle<Image> + Send + Sync>;
type IsLoaded = Box<dyn Fn(&Handle<Image>) -> bool + Send + Sync>;

/// The units that have sheets, by `UnitDefIdx`. A General's sheets are 36 MiB
/// each on the GPU, so they are loaded when a unit that shows them takes the
/// field and let go when none is left (F-100 S11).
#[derive(Resource)]
pub struct UnitArt {
    sets: BTreeMap<usize, ArtSet>,
    load: LoadSheet,
    is_loaded: IsLoaded,
    shadow: Handle<Image>,
    rates: Rates,
    windup_ticks: u32,
    death_hold_secs: f32,
}

impl UnitArt {
    /// `load` turns an asset path into its image, and `is_loaded` says whether
    /// that image can be drawn yet. Neither is called before a unit needs it.
    pub fn new(
        file: SpritesFile,
        content: &Content,
        shadow: Handle<Image>,
        load: impl FnMut(String) -> Handle<Image> + Send + Sync + 'static,
        is_loaded: impl Fn(&Handle<Image>) -> bool + Send + Sync + 'static,
    ) -> Self {
        let mut sets = BTreeMap::new();
        for def in file.units {
            let unit = unit_index(content, &def.unit).expect("SpritesFile admits only known units");
            sets.insert(unit, ArtSet { def, sheets: Vec::new(), team: None });
        }
        Self {
            sets,
            load: Box::new(load),
            is_loaded: Box::new(is_loaded),
            shadow,
            rates: file.rates,
            windup_ticks: file.windup_ticks,
            death_hold_secs: file.death_hold_secs,
        }
    }

    /// Ask for the sheets of a unit wearing `rank` layers. The layers it can be
    /// drawn with once they have all loaded; `None` until then, and for a unit
    /// without sheets. One that is missing leaves its unit a square (the asset
    /// server reports the file).
    fn request(&mut self, unit: usize, rank: usize) -> Option<usize> {
        let set = self.sets.get_mut(&unit)?;
        let rank = rank.min(set.def.ranks);
        let id = &set.def.unit;
        for layer in set.sheets.len()..=rank {
            let suffix = if layer == 0 { String::new() } else { format!("_r{layer}") };
            let clips = Clip::ALL.map(|clip| (self.load)(format!("sprites/{id}/{id}_{}{suffix}.png", clip.name())));
            set.sheets.push(clips);
        }
        if set.def.team && set.team.is_none() {
            let clips = Clip::ALL.map(|clip| (self.load)(format!("sprites/{id}/{id}_{}_team.png", clip.name())));
            set.team = Some(clips);
        }
        let base_ready = set.sheets[..=rank].iter().flatten().all(|h| (self.is_loaded)(h));
        let team_ready = set
            .team
            .as_ref()
            .is_none_or(|clips| clips.iter().all(|h| (self.is_loaded)(h)));
        (base_ready && team_ready).then_some(rank)
    }

    pub fn has_team(&self, unit: usize) -> bool {
        self.sets.get(&unit).is_some_and(|s| s.def.team)
    }

    pub fn sprite_size(&self, unit: usize) -> Option<f32> {
        self.sets.get(&unit).map(|s| s.def.size)
    }

    /// The image and the cell of it that `layer` shows.
    fn cell(&self, unit: usize, layer: usize, clip: Clip, frame: usize, facing: usize) -> (Handle<Image>, Rect) {
        let set = &self.sets[&unit];
        let c = set.def.cell_px as f32;
        let min = Vec2::new(frame as f32 * c, facing as f32 * c);
        (set.sheets[layer][clip as usize].clone(), Rect::from_corners(min, min + Vec2::splat(c)))
    }

    fn team_cell(&self, unit: usize, clip: Clip, frame: usize, facing: usize) -> Option<(Handle<Image>, Rect)> {
        let set = self.sets.get(&unit)?;
        let team = set.team.as_ref()?;
        let c = set.def.cell_px as f32;
        let min = Vec2::new(frame as f32 * c, facing as f32 * c);
        Some((team[clip as usize].clone(), Rect::from_corners(min, min + Vec2::splat(c))))
    }

    fn sprite(&self, unit: usize, layer: usize, clip: Clip, frame: usize, facing: usize) -> Sprite {
        let (image, rect) = self.cell(unit, layer, clip, frame, facing);
        Sprite {
            image,
            rect: Some(rect),
            custom_size: Some(Vec2::splat(self.sets[&unit].def.size)),
            ..default()
        }
    }

    fn team_sprite(&self, unit: usize, clip: Clip, frame: usize, facing: usize, color: Color) -> Option<Sprite> {
        let (image, rect) = self.team_cell(unit, clip, frame, facing)?;
        Some(Sprite {
            image,
            rect: Some(rect),
            custom_size: Some(Vec2::splat(self.sets[&unit].def.size)),
            color,
            ..default()
        })
    }
}

/// Read which units have sheets, when there is an asset server to load them. A bad file
/// costs the pictures, not the game: it is reported and the squares stay.
fn load_unit_art(
    server: Option<Res<AssetServer>>,
    images: Option<ResMut<Assets<Image>>>,
    content: Res<Content>,
    mut commands: Commands,
) {
    let (Some(server), Some(mut images)) = (server, images) else {
        return;
    };
    match SpritesFile::load_from_dir(Path::new(crate::sim::content::DATA_DIR), &content) {
        Ok(file) => {
            let shadow = images.add(shadow_image());
            let (load, loaded) = (server.clone(), server.clone());
            commands.insert_resource(UnitArt::new(
                file,
                &content,
                shadow,
                move |path| load.load(path),
                move |sheet| loaded.is_loaded_with_dependencies(sheet),
            ));
        }
        Err(e) => error!("{e} - units keep their coloured squares"),
    }
}

/// A soft dark disc, stretched to an oval under each figure.
pub(crate) fn shadow_image() -> Image {
    const N: usize = 64;
    let mut data = Vec::with_capacity(N * N * 4);
    for y in 0..N {
        for x in 0..N {
            let at = |v: usize| (v as f32 + 0.5) / (N as f32 / 2.0) - 1.0;
            let edge = (1.0 - at(x).hypot(at(y))).clamp(0.0, 1.0);
            let soft = edge * edge * (3.0 - 2.0 * edge);
            data.extend([0, 0, 0, (soft * 140.0) as u8]);
        }
    }
    let size = Extent3d {
        width: N as u32,
        height: N as u32,
        depth_or_array_layers: 1,
    };
    Image::new(size, TextureDimension::D2, data, TextureFormat::Rgba8UnormSrgb, RenderAssetUsages::RENDER_WORLD)
}

// ---- choosing a clip -------------------------------------------------------

/// The sheet row for a direction on the map: S, SE, E, NE, N, NW, W, SW.
/// `None` for no direction.
pub fn facing_of(dir: Vec2) -> Option<usize> {
    (dir.length_squared() > 0.0).then(|| (from_south(dir) / 45.0).round() as usize % DIRS)
}

/// Degrees from south, turning through east, in 0..360.
fn from_south(dir: Vec2) -> f32 {
    dir.x.atan2(-dir.y).to_degrees().rem_euclid(360.0)
}

/// `now`, turned towards `dir` if that is clearly another direction.
fn turn(now: usize, dir: Vec2) -> usize {
    let Some(want) = facing_of(dir) else { return now };
    let off = (from_south(dir) - now as f32 * 45.0 + 180.0).rem_euclid(360.0) - 180.0;
    if off.abs() <= 22.5 + TURN_SLACK { now } else { want }
}

/// What one tick left of a unit.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Sight {
    pub pos: Vec2,
    pub cooldown: u32,
    /// Where the enemy it is engaging (or deposit it is harvesting) stands.
    pub target: Option<Vec2>,
    /// True while a Worker is actively harvesting a resource node (client-only
    /// presentation read; loops `Clip::Attack` for the drilling animation).
    pub gathering: bool,
}

/// What a unit is showing.
#[derive(Component, Debug, Clone, PartialEq)]
pub struct UnitAnim {
    pub unit: usize,
    /// Rank layers drawn over the figure.
    pub rank: usize,
    /// Optional team-accent tint for a `_team` overlay layer.
    pub team_color: Option<Color>,
    pub clip: Clip,
    /// Frames into the clip.
    pub at: f32,
    pub facing: usize,
    pos: Vec2,
    cooldown: u32,
    still: u32,
    gathering: bool,
}

impl UnitAnim {
    pub fn new(unit: usize, rank: usize, seen: Sight, facing: usize) -> Self {
        Self {
            unit,
            rank,
            team_color: None,
            clip: Clip::Idle,
            at: 0.0,
            facing,
            pos: seen.pos,
            cooldown: seen.cooldown,
            still: STILL_TICKS,
            gathering: false,
        }
    }

    pub fn frame(&self) -> usize {
        let f = self.at as usize;
        if self.clip.loops() || (self.clip == Clip::Attack && self.gathering) {
            f % FRAMES
        } else {
            f.min(FRAMES - 1)
        }
    }

    fn show(&mut self, clip: Clip) {
        if self.clip != clip {
            self.clip = clip;
            self.at = 0.0;
        }
    }

    /// Choose the clip and direction from what the last tick did.
    pub fn see(&mut self, now: Sight, windup_ticks: u32) {
        let step = now.pos - self.pos;
        let moved = step.length() > MOVE_EPSILON;
        self.still = if moved { 0 } else { self.still.saturating_add(1) };
        let travelling = self.still < STILL_TICKS;
        // The cooldown only ever runs down, so a rise is a blow just struck.
        let struck = now.cooldown > self.cooldown;
        // He looks where he goes, and at the enemy when he stands or strikes.
        match now.target {
            Some(at) if struck || !moved => self.facing = turn(self.facing, at - now.pos),
            _ if moved => self.facing = turn(self.facing, step),
            _ => {}
        }
        let recovering = self.clip == Clip::Attack && (HIT_FRAME as f32..FRAMES as f32).contains(&self.at);
        if struck {
            self.clip = Clip::Attack;
            self.at = HIT_FRAME as f32;
        } else if travelling {
            self.show(Clip::Move);
        } else if now.gathering {
            self.show(Clip::Attack);
            if self.at >= FRAMES as f32 {
                self.at %= FRAMES as f32;
            }
        } else if recovering {
            // Let the blow play out.
        } else if now.target.is_some() && (1..=windup_ticks).contains(&now.cooldown) {
            self.clip = Clip::Attack;
            self.at = HIT_FRAME as f32 * (windup_ticks - now.cooldown) as f32 / windup_ticks as f32;
        } else {
            self.show(Clip::Idle);
        }
        self.pos = now.pos;
        self.cooldown = now.cooldown;
        self.gathering = now.gathering;
    }

    /// Run the clip on by `secs`. A combat wind-up is led by the cooldown instead.
    fn advance(&mut self, secs: f32, rates: &Rates) {
        if self.clip == Clip::Attack && !self.gathering && self.at < HIT_FRAME as f32 {
            return;
        }
        self.at += secs * self.clip.rate(rates);
        if self.clip.loops() || (self.clip == Clip::Attack && self.gathering) {
            self.at %= FRAMES as f32;
        }
    }
}

// ---- on the field ----------------------------------------------------------

/// A sheet layer drawn over the figure it is a child of: its rank.
#[derive(Component, Debug, Clone, Copy, PartialEq, Eq)]
pub struct RankLayer(pub usize);

/// A neutral-grey `_team` overlay sheet tinted with the nation's accent colour.
#[derive(Component, Debug, Clone, Copy, PartialEq, Eq)]
pub struct TeamLayer;

/// What a dead unit leaves, playing its death and then lying where it fell.
/// It has no `Position`: it is not on the sim's field.
#[derive(Component)]
pub struct Wreck {
    pub anim: UnitAnim,
    /// Seconds until it no longer holds up the end of the battle.
    holds: f32,
}

/// The sprited units on the field as last seen, so one that is gone can be
/// told from one that is still there.
#[derive(Resource, Default)]
pub struct OnField {
    tick: Option<u32>,
    /// Seconds since the last sim tick.
    paused: f32,
    units: BTreeMap<Entity, (UnitAnim, Option<SimId>)>,
    /// Wrecks still falling, or only just down.
    falling: usize,
}

/// Is every death over? A finished battle waits for it. Always so where units
/// have no sprites.
pub fn deaths_done(field: Option<Res<OnField>>) -> bool {
    field.is_none_or(|f| f.falling == 0)
}

/// Forget the field and take its wrecks away, when a battle is cleared: the
/// units that go with it did not die.
pub fn clear(world: &mut World) {
    let wrecks: Vec<Entity> = world.query_filtered::<Entity, With<Wreck>>().iter(world).collect();
    for e in wrecks {
        world.despawn(e);
    }
    if let Some(mut field) = world.get_resource_mut::<OnField>() {
        *field = OnField::default();
    }
}

/// Let go of every sheet, when a battle is cleared and its view stops running:
/// `release_unused` runs only with the view, so it never sees the empty field.
pub fn release_all(world: &mut World) {
    if let Some(mut art) = world.get_resource_mut::<UnitArt>() {
        art.sets.values_mut().for_each(ArtSet::release);
    }
}

/// The systems below, for a caller that must order or gate them.
#[derive(SystemSet, Debug, Clone, PartialEq, Eq, Hash)]
pub struct UnitSprites;

/// Register the sprite player on `app`. **The one definition**, shared by the
/// skirmish, the campaign, the showcase and the headless tests (F-004).
pub fn add_unit_sprites(app: &mut App) {
    app.init_resource::<OnField>()
        .add_systems(Startup, load_unit_art)
        .add_systems(
            Update,
            (dress_units, animate_units, leave_wrecks, animate_wrecks, release_unused)
                .chain()
                .in_set(UnitSprites)
                // The tick first, where the sim shares this schedule (tests).
                .after(crate::sim::replay::record_state_hash)
                .run_if(resource_exists::<UnitArt>),
        );
}

/// The cell's ground point: centred, a third of the way up.
const GROUND: Anchor = Anchor(Vec2::new(0.0, 1.0 / 3.0 - 0.5));

/// Lower on the screen is nearer, so it is drawn in front. Figures stand above
/// the flat squares, and wrecks lie between the two. Shared with [`crate::ground`].
use crate::ground::{depth, LYING_Z as LYING, STANDING_Z as STANDING};
const LAYER_STEP: f32 = 1e-5;

/// How many rank layers a General wears: one for the first step above plain,
/// two once his aura also works harder.
fn rank_layers(rank: Option<&AuraRank>) -> usize {
    match rank {
        Some(r) if r.extra_factor > 0 => 2,
        Some(r) if !r.is_plain() => 1,
        _ => 0,
    }
}

/// The unit's picture on `entity`: the figure itself, and its shadow and rank
/// layers as children.
fn dress(commands: &mut Commands, entity: Entity, art: &UnitArt, a: &UnitAnim, shadow: bool) {
    let (f, d) = (a.frame(), a.facing);
    commands
        .entity(entity)
        .insert((art.sprite(a.unit, 0, a.clip, f, d), GROUND))
        .with_children(|c| {
            if shadow {
                let (w, h) = art.sets[&a.unit].def.shadow;
                c.spawn((
                    Sprite {
                        image: art.shadow.clone(),
                        custom_size: Some(Vec2::new(w, h)),
                        ..default()
                    },
                    Transform::from_xyz(0.0, 0.0, -LAYER_STEP),
                ));
            }
            if let Some(color) = a.team_color {
                if let Some(sprite) = art.team_sprite(a.unit, a.clip, f, d, color) {
                    c.spawn((
                        sprite,
                        GROUND,
                        Transform::from_xyz(0.0, 0.0, 0.5 * LAYER_STEP),
                        TeamLayer,
                    ));
                }
            }
            for layer in 1..=a.rank {
                c.spawn((
                    art.sprite(a.unit, layer, a.clip, f, d),
                    GROUND,
                    Transform::from_xyz(0.0, 0.0, layer as f32 * LAYER_STEP),
                    RankLayer(layer),
                ));
            }
        });
}

/// Ask for a new unit's sheets, and swap its square for its figure once the
/// square is there and they are loaded.
#[allow(clippy::type_complexity)] // a Bevy query filter reads worse as a type alias
fn dress_units(
    mut art: ResMut<UnitArt>,
    content: Res<Content>,
    rules: Option<Res<NationRules>>,
    new: Query<
        (Entity, &UnitDefIdx, &Position, Option<&Faction>, Option<&AuraRank>, Option<&AttackCooldown>),
        (With<Sprite>, Without<UnitAnim>),
    >,
    mut commands: Commands,
) {
    for (e, unit, pos, faction, rank, cooldown) in &new {
        let Some(layers) = art.request(unit.0, rank_layers(rank)) else {
            continue;
        };
        let seen = Sight {
            pos: pos.0,
            cooldown: cooldown.map_or(0, |c| c.0),
            target: None,
            gathering: false,
        };
        // The sides start left and right of the middle, facing it.
        let facing = facing_of(Vec2::new(-pos.0.x, 0.0)).unwrap_or(0);
        let mut anim = UnitAnim::new(unit.0, layers, seen, facing);
        if art.has_team(unit.0) {
            let f = faction.copied().unwrap_or(Faction::A);
            anim.team_color = Some(team_accent_color(&content, rules.as_deref(), f));
        }
        dress(&mut commands, e, &art, &anim, true);
        commands.entity(e).insert(anim);
    }
}

type Layers<'w, 's> =
    Query<'w, 's, (&'static mut Sprite, &'static RankLayer), (Without<UnitAnim>, Without<TeamLayer>)>;
type TeamLayers<'w, 's> =
    Query<'w, 's, &'static mut Sprite, (With<TeamLayer>, Without<UnitAnim>, Without<RankLayer>)>;

/// Put `a`'s current frame on its figure, team layer, and rank layers.
fn draw(
    art: &UnitArt,
    a: &UnitAnim,
    sprite: &mut Sprite,
    children: Option<&Children>,
    layers: &mut Layers,
    team_layers: &mut TeamLayers,
) {
    let (f, d) = (a.frame(), a.facing);
    let set = |s: &mut Sprite, layer: usize| {
        let (image, rect) = art.cell(a.unit, layer, a.clip, f, d);
        s.image = image;
        s.rect = Some(rect);
        s.color = Color::WHITE;
    };
    set(sprite, 0);
    for child in children.into_iter().flatten() {
        if let Ok((mut s, layer)) = layers.get_mut(*child) {
            set(&mut s, layer.0);
        } else if let Ok(mut s) = team_layers.get_mut(*child) {
            if let Some((image, rect)) = art.team_cell(a.unit, a.clip, f, d) {
                s.image = image;
                s.rect = Some(rect);
            }
            if let Some(color) = a.team_color {
                s.color = color;
            }
        }
    }
}

/// Choose each unit's clip when the sim has ticked, and run it on.
#[allow(clippy::type_complexity, clippy::too_many_arguments)]
fn animate_units(
    time: Res<Time>,
    sim: Res<MatchState>,
    art: Res<UnitArt>,
    content: Res<Content>,
    rules: Option<Res<NationRules>>,
    mut field: ResMut<OnField>,
    mut units: Query<
        (
            &mut UnitAnim,
            &Position,
            Option<&Faction>,
            Option<&AttackCooldown>,
            Option<&Target>,
            Option<&GatherPhase>,
            Option<&GatherTarget>,
            &mut Sprite,
            &mut Transform,
            Option<&Children>,
        ),
        (Without<RankLayer>, Without<TeamLayer>),
    >,
    places: Query<&Position>,
    mut layers: Layers,
    mut team_layers: TeamLayers,
) {
    let secs = time.delta_secs();
    let ticked = field.tick != Some(sim.tick());
    field.tick = Some(sim.tick());
    field.paused = if ticked { 0.0 } else { field.paused + secs };
    let paused = field.paused > PAUSE_SECS;
    for (
        mut a,
        pos,
        faction,
        cooldown,
        target,
        gather_phase,
        gather_target,
        mut sprite,
        mut transform,
        children,
    ) in &mut units
    {
        a.advance(secs, &art.rates);
        if ticked {
            let gathering = matches!(gather_phase, Some(GatherPhase::Harvesting { .. }));
            let look_at = target
                .and_then(|t| places.get(t.0).ok())
                .or_else(|| {
                    if gathering {
                        gather_target.and_then(|g| places.get(g.0).ok())
                    } else {
                        None
                    }
                })
                .map(|p| p.0);
            let seen = Sight {
                pos: pos.0,
                cooldown: cooldown.map_or(0, |c| c.0),
                target: look_at,
                gathering,
            };
            a.see(seen, art.windup_ticks);
        } else if paused && (a.clip != Clip::Attack || a.gathering || a.at >= FRAMES as f32) {
            a.show(Clip::Idle);
        }
        if a.team_color.is_some() {
            let f = faction.copied().unwrap_or(Faction::A);
            a.team_color = Some(team_accent_color(&content, rules.as_deref(), f));
        }
        transform.translation.z = depth(pos.0.y, STANDING);
        draw(&art, &a, &mut sprite, children, &mut layers, &mut team_layers);
    }
}

/// A sprited unit that is gone from the field died there, unless it escaped it.
fn leave_wrecks(
    art: Res<UnitArt>,
    battle: Option<Res<BattleState>>,
    mut field: ResMut<OnField>,
    units: Query<(Entity, &UnitAnim, Option<&SimId>)>,
    mut commands: Commands,
) {
    let now: BTreeMap<_, _> = units.iter().map(|(e, a, id)| (e, (a.clone(), id.copied()))).collect();
    let before = std::mem::replace(&mut field.units, now);
    for (e, (mut anim, id)) in before {
        if field.units.contains_key(&e) {
            continue;
        }
        let escaped = battle
            .as_ref()
            .is_some_and(|b| b.escaped().iter().any(|x| Some(x.sim_id) == id));
        if escaped {
            continue;
        }
        anim.show(Clip::Death);
        let at = anim.pos.extend(depth(anim.pos.y, LYING));
        let wreck = commands.spawn(Transform::from_translation(at)).id();
        dress(&mut commands, wreck, &art, &anim, false);
        let holds = FRAMES as f32 / art.rates.death + art.death_hold_secs;
        commands.entity(wreck).insert(Wreck { anim, holds });
        field.falling += 1;
    }
}

#[allow(clippy::type_complexity)]
fn animate_wrecks(
    time: Res<Time>,
    art: Res<UnitArt>,
    mut field: ResMut<OnField>,
    mut wrecks: Query<(&mut Wreck, &mut Sprite, Option<&Children>), (Without<RankLayer>, Without<TeamLayer>)>,
    mut layers: Layers,
    mut team_layers: TeamLayers,
) {
    let secs = time.delta_secs();
    field.falling = 0;
    for (mut w, mut sprite, children) in &mut wrecks {
        if w.holds <= 0.0 {
            continue;
        }
        w.holds -= secs;
        w.anim.advance(secs, &art.rates);
        field.falling += usize::from(w.holds > 0.0);
        draw(&art, &w.anim, &mut sprite, children, &mut layers, &mut team_layers);
    }
}

/// Let go of the sheets that no unit or wreck on the field shows. The images go
/// with the last sprite that holds them.
fn release_unused(mut art: ResMut<UnitArt>, units: Query<&UnitDefIdx>, wrecks: Query<&Wreck>) {
    let shown: BTreeSet<usize> = units.iter().map(|u| u.0).chain(wrecks.iter().map(|w| w.anim.unit)).collect();
    for (unit, set) in &mut art.sets {
        if !shown.contains(unit) {
            set.release();
        }
    }
}

#[cfg(test)]
#[path = "unit_sprites_tests.rs"]
mod tests;
