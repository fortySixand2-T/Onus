//! The headless match: one constructor for an AI-vs-AI game with no window.
//!
//! This is **driver-level, not sim** (it builds a Bevy `App` with
//! `MinimalPlugins` and installs the shipped sim chain), but it is render-free
//! and runs on a headless box. It lives here so the bench, B2's batch runner
//! and the tests share *one* definition of "the standard match": a fixture that
//! is hand-rolled in three places is three fixtures, and a balance number is
//! only comparable to another number produced by the same setup.
//!
//! The shape is M4c's AI-vs-AI fixture, lifted unchanged out of
//! `benches/replay_hash.rs`: two HQs 1500 apart, a deposit above each base,
//! three workers a side, the content's starting Alloy, one commander per side.
//!
//! It is parameterised by [`MatchSettings`] rather than by positional flags, so
//! the later B2 checkboxes (spawn orientation, tick cap) add a *field* and
//! every existing caller keeps compiling with the same behaviour.

use std::path::PathBuf;

use bevy::prelude::*;

use crate::sim::ai::UnknownStrategy;
use crate::sim::battle::{BattleSetup, BattleSetupError, SideEntities, SideGround};
use crate::sim::combat::{Casualties, Health};
use crate::sim::content::{Content, ContentError};
use crate::sim::economy::{Building, ProductionQueue, Stockpiles, UnitDefIdx};
use crate::sim::nation::{NationRules, UnknownNation};
use crate::sim::replay::SpawnSlot;
use crate::sim::spatial::Faction;
use crate::sim::three::{EconomyMode, EconomyRefused};
use crate::sim::{
    AiCommanders, CommandLog, CommandQueue, Position, RateReport, ResourceNode, StateHashLog,
};

/// The sides of a match, in faction-slot order — the order commanders act in,
/// and the order every per-side array here is indexed by. Never insertion
/// order, and never a map's.
pub const SIDES: [Faction; 2] = [Faction::A, Faction::B];

/// The sim's fixed rate, in ticks per second — the one number every duration
/// in this module and in [`crate::batch`] is expressed in. It is the rate the
/// shipped game runs at (`Time::<Fixed>::from_hz`), stated once so a "tick
/// budget" can be written as a *time* and read back as one.
pub const SIM_HZ: u32 = 60;

/// Which base each faction spawns at — the map's geography, and the *only*
/// thing this flips.
///
/// The batch already varies the **faction slot** by playing every ordered pair:
/// `(a, b)` and `(b, a)` exchange who thinks first and whose RNG stream is
/// whose. Spawn position is a separate axis. Keeping them separate is the whole
/// point (F-021): ordered pairs vary the slot, orientation varies the
/// geography, and only with both moving can a positional edge be told apart
/// from a turn-order one.
///
/// Two named variants rather than a bare `bool`, so a report can name the run
/// each row came from.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub enum Orientation {
    /// The shipped geometry: [`Faction::A`] at the left-hand base. The default,
    /// and the pre-B2 fixture.
    #[default]
    Normal,
    /// The map reflected: [`Faction::A`] at the right-hand base. Same slots,
    /// same seed, same strategies — only the ground moves.
    Swapped,
}

impl Orientation {
    /// Both orientations, in the order the batch plays them. A fixed array, so
    /// row order never depends on a map or on insertion order.
    pub const ALL: [Orientation; 2] = [Orientation::Normal, Orientation::Swapped];

    /// Index into per-orientation arrays, matching [`Orientation::ALL`].
    pub fn index(self) -> usize {
        match self {
            Orientation::Normal => 0,
            Orientation::Swapped => 1,
        }
    }

    /// Which faction holds the **left-hand** base in this orientation. The
    /// bridge between a faction slot (what a record names) and a spawn position
    /// (what a positional bias is about).
    pub fn left(self) -> Faction {
        match self {
            Orientation::Normal => Faction::A,
            Orientation::Swapped => Faction::B,
        }
    }

    /// Short, stable name for reports and logs.
    pub fn name(self) -> &'static str {
        match self {
            Orientation::Normal => "normal",
            Orientation::Swapped => "swapped",
        }
    }
}

/// The two bases, left first — stated once, in one place, so "the map" is a
/// single fact and an orientation is a choice of which faction gets which of
/// these.
const BASES: [Vec2; 2] = [Vec2::new(-750.0, 0.0), Vec2::new(750.0, 0.0)];

/// Where `faction` spawns under `orientation`.
///
/// Everything else in the fixture (the deposit, the starting workers) is placed
/// *relative* to the base, so swapping here reflects the whole map in x and
/// nothing else.
fn base_of(faction: Faction, orientation: Orientation) -> Vec2 {
    if faction == orientation.left() {
        BASES[0]
    } else {
        BASES[1]
    }
}

/// How deep each side's starting deposit is. Effectively unbounded for a match
/// of MVP length: the fixture measures strategy, not node exhaustion.
const NODE_AMOUNT: u32 = 100_000;
/// Workers each side opens with.
const STARTING_WORKERS: u32 = 3;

/// Everything that varies between headless matches. `Default` is the fixture
/// the M5 bench measured: seed 0, both sides on the content's default strategy,
/// no per-tick hashing.
///
/// Grown by adding fields, never by adding parameters to [`ai_vs_ai`].
#[derive(Clone, Debug)]
pub struct MatchSettings {
    /// The match seed: fixes both commanders' RNG streams and stamps the
    /// [`CommandLog`].
    pub seed: u64,
    /// The strategy each side plays, indexed by faction slot (A, B). `None`
    /// means "the content's default strategy" — the same commander M4c built.
    /// A name is resolved against the content at construction and **refused**
    /// if unknown (see [`ai_vs_ai`]).
    pub strategies: [Option<String>; 2],
    /// Record one `state_hash` per tick into a [`StateHashLog`]. Opt-in
    /// because it costs a tick's worth of work (F-013's measurement); it reads
    /// the world and never writes it, so it cannot change a match.
    pub hashing: bool,
    /// How many ticks a match may run before the runner gives up on it and
    /// records a [`crate::batch::MatchResult::Timeout`]. Harness
    /// configuration, not game content, so it lives here and not in RON — and
    /// it is nothing to do with the sim: [`ai_vs_ai`] never reads it. A cap is
    /// a statement about how long an observer is willing to watch, which is
    /// why a capped match is *undecided* rather than drawn.
    pub tick_cap: u32,
    /// Which side of the map each faction spawns on. `Normal` is the shipped
    /// geometry; the batch plays every matchup in both, so a left-hand edge
    /// cannot masquerade as strategy strength.
    pub orientation: Orientation,
    /// A campaign battle (C1): the campaign rules layered on this match.
    /// `None` — the default — is the skirmish, exactly as it always played.
    pub battle: Option<BattleSetup>,
    /// The nation each side plays (C2), indexed by faction slot (A, B).
    /// `None` — the default — is no nation: the side plays the content as
    /// written, exactly as before C2. A name is resolved against the content
    /// at construction and **refused** if unknown. Orthogonal to
    /// [`MatchSettings::strategies`]: a nation's traits change what a side's
    /// units cost and do, never which script it plays (a caller wanting the
    /// nation's own personality names `NationDef::strategy`).
    pub nations: [Option<String>; 2],
    /// The economy the match plays (C3). `Alloy` — the default — is the
    /// Alloy-only economy every milestone before C3 shipped, exactly as it
    /// played. `ThreeResource` adds grown Biomass and channelled Aether
    /// ([`crate::sim::three`]); refused at construction when the content has
    /// no `three_resource` block.
    pub economy: EconomyMode,
    /// Each side's starting Alloy, indexed by faction slot (A, B) — a
    /// campaign battle, where a nation's size sets its purse (C4). `None` —
    /// the default — is the content's `starting_alloy` for both, exactly as
    /// every match before C4 started.
    pub starting_alloy: Option<[u32; 2]>,
}

/// The budget for one match: **fifteen minutes of play** — an anti-stalemate
/// *backstop*, deliberately well above DESIGN_BRIEF's 5-8 minute target arc.
/// Written as a duration times the sim's own rate rather than as `54_000`, so
/// the number explains itself and follows [`SIM_HZ`] if the rate ever moves.
///
/// It was eight minutes until B3.5 (F-029, F-030), which is to say it was the
/// *top of the target band*, and that is exactly what made it useless as a
/// measurement: any distribution centred in the band has its upper tail sitting
/// on the cap, so ordinary long matches were recorded as non-results. The
/// tuned content read 10.8% timeouts at eight minutes and **zero** at twenty,
/// deciding every match by 10:45 — the cap was censoring, not catching. A cap
/// says "stop watching", never "this is how long a match should be"; the design
/// number is the share of decided matches *inside* the band, and the timeout
/// rate beside it is the stalemate signal.
pub const DEFAULT_MATCH_SECS: u32 = 15 * 60;
/// [`DEFAULT_MATCH_SECS`] in sim ticks.
pub const DEFAULT_TICK_CAP: u32 = DEFAULT_MATCH_SECS * SIM_HZ;

impl Default for MatchSettings {
    fn default() -> Self {
        Self {
            seed: 0,
            strategies: [None, None],
            hashing: false,
            tick_cap: DEFAULT_TICK_CAP,
            orientation: Orientation::Normal,
            battle: None,
            nations: [None, None],
            economy: EconomyMode::Alloy,
            starting_alloy: None,
        }
    }
}

impl MatchSettings {
    pub fn with_seed(mut self, seed: u64) -> Self {
        self.seed = seed;
        self
    }

    /// Name the strategy each side plays: `a` for [`Faction::A`], `b` for
    /// [`Faction::B`].
    pub fn with_strategies(mut self, a: &str, b: &str) -> Self {
        self.strategies = [Some(a.to_string()), Some(b.to_string())];
        self
    }

    pub fn with_hashing(mut self, hashing: bool) -> Self {
        self.hashing = hashing;
        self
    }

    pub fn with_tick_cap(mut self, tick_cap: u32) -> Self {
        self.tick_cap = tick_cap;
        self
    }

    pub fn with_orientation(mut self, orientation: Orientation) -> Self {
        self.orientation = orientation;
        self
    }

    /// Name the nation each side plays (C2): `a` for [`Faction::A`], `b` for
    /// [`Faction::B`]; `None` is no nation.
    pub fn with_nations(mut self, a: Option<&str>, b: Option<&str>) -> Self {
        self.nations = [a.map(str::to_string), b.map(str::to_string)];
        self
    }

    /// Play this match on `economy` (C3).
    pub fn with_economy(mut self, economy: EconomyMode) -> Self {
        self.economy = economy;
        self
    }

    /// Start side A with `a` Alloy and side B with `b` (C4).
    pub fn with_starting_alloy(mut self, a: u32, b: u32) -> Self {
        self.starting_alloy = Some([a, b]);
        self
    }

    /// Play this match as a campaign battle (C1).
    pub fn with_battle(mut self, battle: BattleSetup) -> Self {
        self.battle = Some(battle);
        self
    }
}

/// Load the shipped content from the crate's own `assets/data`, independent of
/// the working directory — a bench, a test binary and `src/bin/balance.rs` are
/// launched from wherever cargo feels like, and a balance run that silently
/// fails to find the roster is worse than one that does not start.
pub fn content() -> Result<Content, ContentError> {
    Content::load_from_dir(&PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("assets/data"))
}

/// Build a headless AI-vs-AI match on `content`, per `settings`.
///
/// Returns [`UnknownStrategy`] if either side names a strategy the content does
/// not have — **never** a silently defaulted match. Every figure B2 and B3
/// print is keyed by strategy name, so a typo has to stop the caller rather
/// than mislabel a row.
///
/// The app is built but not stepped: drive it with [`step`] / [`tick`].
///
/// A [`MatchSettings::battle`] the content cannot field (an unknown General,
/// content with no battle block) **panics** here with the reason: the error
/// type is the strategy refusal every caller already handles, and a battle
/// setup is checked ahead of time with [`BattleSetup::check`] (or built through
/// [`battle`], which returns either refusal).
pub fn ai_vs_ai(content: Content, settings: &MatchSettings) -> Result<App, UnknownStrategy> {
    match battle(content, settings) {
        Ok(app) => Ok(app),
        Err(MatchSetupError::Strategy(e)) => Err(e),
        Err(MatchSetupError::Battle(e)) => panic!("battle setup refused: {e}"),
        Err(MatchSetupError::Nation(e)) => panic!("nation refused: {e}"),
        Err(MatchSetupError::Economy(e)) => panic!("{e}"),
    }
}

/// Why a match could not be set up: a strategy or a battle setup the content
/// does not have.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum MatchSetupError {
    Strategy(UnknownStrategy),
    Battle(BattleSetupError),
    Nation(UnknownNation),
    Economy(EconomyRefused),
}

impl std::fmt::Display for MatchSetupError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            MatchSetupError::Strategy(e) => write!(f, "{e}"),
            MatchSetupError::Battle(e) => write!(f, "{e}"),
            MatchSetupError::Nation(e) => write!(f, "{e}"),
            MatchSetupError::Economy(e) => write!(f, "{e}"),
        }
    }
}

impl std::error::Error for MatchSetupError {}

/// [`ai_vs_ai`], refusing a bad battle setup with an error rather than a
/// panic. Every name is resolved before anything is spawned.
pub fn battle(content: Content, settings: &MatchSettings) -> Result<App, MatchSetupError> {
    // Refused here, before anything is spawned (installed further down).
    check(&content, settings)?;
    let commanders = commanders(&content, settings)?;
    let mut app = App::new();
    app.add_plugins(MinimalPlugins)
        .insert_resource(Time::<Fixed>::from_hz(SIM_HZ as f64))
        .insert_resource(content);
    // The *shipped* sim chain, in `Update` on a manually advanced fixed clock:
    // a headless app steps one tick per `app.update()` (see [`step`]).
    crate::add_sim_systems(&mut app, Update);
    populate(app.world_mut(), settings, commanders)?;
    Ok(app)
}

/// Refuse what `settings` asks of `content` that it does not have: the
/// nations, a battle roster (its HP against its side's traited pools), the
/// economy's block.
fn check(content: &Content, settings: &MatchSettings) -> Result<(), MatchSetupError> {
    let rules =
        NationRules::resolve_in(content, &settings.nations, settings.economy).map_err(MatchSetupError::Nation)?;
    if let Some(b) = &settings.battle {
        b.check_with(content, rules.as_ref())
            .map_err(MatchSetupError::Battle)?;
    }
    if !settings.economy.is_alloy() && content.three_resource.is_none() {
        return Err(MatchSetupError::Economy(EconomyRefused(
            "this content has no `three_resource` block".to_string(),
        )));
    }
    Ok(())
}

/// The scripted commanders `settings` names: one per side, on its strategy
/// (the content's default where it names none). Refused if a name is
/// unknown.
pub fn commanders(content: &Content, settings: &MatchSettings) -> Result<AiCommanders, MatchSetupError> {
    match &settings.strategies {
        [None, None] => Ok(AiCommanders::new(settings.seed, &SIDES)),
        [a, b] => {
            let default = content.default_strategy.clone();
            let named: Vec<(Faction, &str)> = SIDES
                .iter()
                .zip([a, b])
                .map(|(f, s)| (*f, s.as_deref().unwrap_or(default.as_str())))
                .collect();
            AiCommanders::matchup(content, settings.seed, &named).map_err(MatchSetupError::Strategy)
        }
    }
}

/// Put the match `settings` describes into `world`, which holds the
/// `Content` and the sim chain's resources ([`crate::add_sim_systems`]),
/// with `commanders` playing it. **The one definition of a match's start**,
/// shared by [`battle`] and the campaign client's live battles (C6), which
/// field a battle in the app it renders and gives only the opponent an AI.
/// The match's own resources are inserted fresh (the queue, the purses, the
/// casualty and production counts, the outcome, the ids, the log), so a
/// world that held a match before starts this one as a new app would; the
/// caller clears the old match's entities first. Refused, before anything is
/// spawned, as [`battle`] refuses. Returns what a battle setup put on the
/// field, per faction slot.
pub fn populate(
    world: &mut World,
    settings: &MatchSettings,
    commanders: AiCommanders,
) -> Result<Option<[SideEntities; 2]>, MatchSetupError> {
    let content = world.resource::<Content>().clone();
    check(&content, settings)?;
    let alloy = settings
        .starting_alloy
        .unwrap_or([content.economy.starting_alloy; 2]);
    world.insert_resource(CommandQueue::default());
    world.insert_resource(RateReport::default());
    world.insert_resource(Casualties::default());
    world.insert_resource(Stockpiles::starting_each(alloy));
    world.insert_resource(crate::sim::economy::Produced::default());
    world.insert_resource(crate::sim::AiJournal::default());
    world.insert_resource(crate::sim::MatchState::default());
    world.insert_resource(crate::sim::replay::SimIds::default());

    let worker = content.unit_index("worker").expect("content has a `worker` unit");
    let hq = content.building_index("hq").expect("content has an `hq` building");
    // Numbered by setup order, not by entity slot: a campaign's next battle and
    // a restarted one are fielded in a world whose slots were used before
    // (F-105). Everything `populate` spawns needs a slot, or it sorts last.
    let mut spawned = 0;
    let mut slot = || {
        spawned += 1;
        SpawnSlot { stage: 0, seq: spawned }
    };
    for faction in SIDES {
        let base = base_of(faction, settings.orientation);
        // A campaign battle side with a roster brings its own army and
        // buildings instead (C1); the map's deposit is still there.
        let roster = settings
            .battle
            .as_ref()
            .is_some_and(|b| b.side(faction).roster.is_some());
        if roster {
            world.spawn((
                slot(),
                Position(base + Vec2::new(0.0, 250.0)),
                ResourceNode {
                    amount: NODE_AMOUNT,
                },
            ));
            continue;
        }
        world.spawn((
            slot(),
            Position(base),
            Building { def: hq },
            faction,
            ProductionQueue::default(),
        ));
        world.spawn((
            slot(),
            Position(base + Vec2::new(0.0, 250.0)),
            ResourceNode {
                amount: NODE_AMOUNT,
            },
        ));
        for i in 0..STARTING_WORKERS {
            world.spawn((
                slot(),
                Position(base + Vec2::new(0.0, 20.0 * i as f32)),
                UnitDefIdx(worker),
                content.units[worker].mvp_kind,
                faction,
                Health::from_def(&content, worker),
            ));
        }
    }

    // The economy (C3), on the start and before the nations (a nation's
    // traits depend on it): nothing is inserted for Alloy-only.
    crate::sim::three::install(world, settings.economy).map_err(MatchSetupError::Economy)?;

    // The nations (C2), on the start and before a battle's layer: nothing is
    // inserted when neither side has one.
    crate::sim::nation::install(world, &settings.nations)
        .expect("resolved above, before anything was spawned");

    // A campaign battle's layer goes on top of the skirmish start (C1).
    let fielded = settings.battle.as_ref().map(|b| {
        let ground = SIDES.map(|f| {
            let base = base_of(f, settings.orientation);
            SideGround {
                base,
                front: Vec2::new(-base.x.signum(), 0.0),
            }
        });
        crate::sim::battle::install(world, b, ground)
    });

    // The ley-wells (C3), **last**: they are new entities, and spawning them
    // anywhere earlier would move every entity after them (F-011). Nothing in
    // an Alloy-only match. Laid out between the two HQs, as a replay lays
    // them out (`replay::apply_log_economy`); a side with no HQ (a battle
    // roster) falls back to its base.
    let (a, b) = crate::sim::three::hq_frame(world).unwrap_or((
        base_of(Faction::A, settings.orientation),
        base_of(Faction::B, settings.orientation),
    ));
    crate::sim::three::spawn_wells(world, a, b);

    world.insert_resource(commanders);
    world.insert_resource(CommandLog::new(settings.seed));
    if settings.hashing {
        world.insert_resource(StateHashLog::default());
    }
    Ok(fielded)
}

/// Advance the match by exactly one sim tick.
///
/// Headless apps have no winit loop to drive the fixed clock, so the tick is
/// advanced by hand and then the app updated once. This lives beside the
/// constructor so no caller can drift on what "one tick" means.
pub fn step(app: &mut App) {
    let dt = app.world().resource::<Time<Fixed>>().timestep();
    app.world_mut().resource_mut::<Time<Fixed>>().advance_by(dt);
    app.update();
}

/// Advance the match by `n` sim ticks.
pub fn tick(app: &mut App, n: u32) {
    for _ in 0..n {
        step(app);
    }
}
