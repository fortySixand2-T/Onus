//! The scripted AI commander (M4c). **Render-free** — ECS + math + [`Content`].
//!
//! ## It plays by the player's rules
//! The AI mutates no sim state. It reads the world and pushes [`Order`]s onto
//! the same [`CommandQueue`] the mouse writes to, signed with its own faction
//! ([`Order::issued_by`]), and `apply_commands` charges, refuses and applies
//! them exactly as it does the player's. So anything the AI can do, a player
//! could have done — there is no privileged path into the sim.
//!
//! ## It counts ticks, never seconds
//! Every timer here is a `FixedUpdate` tick counter carried in the commander's
//! own state. No `Time`, no wall-clock, no `Instant` — which is also why an AI
//! match replays identically at any frame rate.
//!
//! ## Determinism
//! - The script (build order, thresholds, timings) is data: a named strategy in
//!   `strategies.ron`. There are no AI constants in Rust.
//! - The only randomness is [`SplitMix64`], seeded per commander from the match
//!   seed and stepped **only here**, inside the sim.
//! - Every world scan is snapshotted into a `Vec` sorted by ascending
//!   `Entity::to_bits()` before a decision is taken, so no query/archetype order
//!   can reach an outcome. No `HashMap` is involved anywhere.
//! - Commanders act in a fixed order (faction slot), one decision per
//!   `think_interval_ticks`.
//!
//! Every order the AI issues is also appended to [`AiJournal`] — the AI's action
//! trace, which is what makes "same seed ⇒ same actions" a statement about the
//! *decisions* rather than about the state they happen to produce.

use bevy::ecs::prelude::*;
use bevy::math::Vec2;

use crate::sim::battle::{BattleState, General};
use crate::sim::content::{Content, GeneralAiDef, StrategyDef, WaveOrder};
use crate::sim::economy::{Building, ProductionQueue, Stockpiles, UnitDefIdx};
use crate::sim::nation::{Defs, NationRules};
use crate::sim::spatial::{Faction, SplitMix64};
use crate::sim::three::{Bank, EconomyMode, LeyWell, ThreeEconomy, ThreeResourceDef, WellState};
use crate::sim::{
    AttackMoveDest, CommandQueue, GatherTarget, MoveTarget, Order, Position, ResourceNode,
};

// ---- the action trace -------------------------------------------------------

/// One decision a commander took. Copy + comparable, so two runs' traces can be
/// compared directly (the AC1 determinism probe).
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum AiAction {
    /// Sent an idle gatherer to a deposit.
    Gather { unit: Entity, node: Entity },
    /// Queued a worker at its HQ.
    TrainWorker { at: Entity },
    /// Placed one of the barracks its strategy opens (index into
    /// [`Content::buildings`], so a multi-barracks strategy's trace says *which*).
    PlaceBarracks { building: usize, pos: Vec2 },
    /// Queued the next unit of the army build order (index into
    /// [`Content::units`]).
    TrainArmy { unit: usize },
    /// Sent `force` combat units at the enemy HQ (in a battle with no enemy
    /// HQ, at the enemy's first General).
    Attack { dest: Vec2, force: u32 },
    /// Three-resource only (C3): sent a keeper to stand on its home ley-well.
    Keep { unit: Entity, well: Entity },
    /// Three-resource only (C3): sent `force` of its guard detachment to a
    /// ley-well (the middle one, or home while an enemy is on it).
    Guard { well: Entity, force: u32 },
}

/// A decision only a campaign battle's commander takes (C1). Kept out of
/// [`AiAction`] so the skirmish action trace — and every match over it —
/// is exactly what it was.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum BattleAiAction {
    /// Pulled `force` combat units back onto its `general`, who had an enemy
    /// fighter within `guard_radius`.
    Guard { general: Entity, force: u32 },
    /// Ordered its side off the field, having lost `retreat_at_army_lost` of
    /// its army.
    Retreat,
}

/// Every battle decision every commander has taken, in order. Inserted only
/// by `battle::install`, so a skirmish has none.
#[derive(Resource, Debug, Default)]
pub struct BattleAiJournal(pub Vec<(u32, Faction, BattleAiAction)>);

impl BattleAiJournal {
    /// The battle decisions of one commander, tick-tagged.
    pub fn for_faction(&self, f: Faction) -> Vec<(u32, BattleAiAction)> {
        self.0
            .iter()
            .filter(|(_, who, _)| *who == f)
            .map(|(t, _, a)| (*t, *a))
            .collect()
    }
}

/// Every action every AI commander has taken, in order. Sim-owned state (so it
/// is deterministic and replayable), appended to only by [`ai_commanders`].
#[derive(Resource, Debug, Default)]
pub struct AiJournal(pub Vec<(u32, Faction, AiAction)>);

impl AiJournal {
    /// The actions of one commander, tick-tagged.
    pub fn for_faction(&self, f: Faction) -> Vec<(u32, AiAction)> {
        self.0
            .iter()
            .filter(|(_, who, _)| *who == f)
            .map(|(t, _, a)| (*t, *a))
            .collect()
    }
}

// ---- commander state --------------------------------------------------------

/// One scripted commander's private state. Nothing here is world state — the
/// world is read fresh every decision — only the timers and cursors the script
/// needs, plus its own RNG stream.
#[derive(Debug, Clone)]
pub struct AiCommander {
    pub faction: Faction,
    /// Which script it runs: an index into [`Content::strategies`] (the stable
    /// RON order), or `None` for "whatever the content's default is". An index,
    /// never a name — resolving a name happens once, at construction, so the
    /// decision path never compares strings.
    strategy: Option<usize>,
    rng: SplitMix64,
    /// Ticks this commander has been alive (its only clock).
    tick: u32,
    /// How far into the repeating army build order it is.
    army_cursor: u32,
    /// Earliest tick the next attack wave may go out.
    next_attack_tick: u32,
    /// Campaign battle (C1): the most combat units it has seen on the field
    /// at one decision — what its losses are measured against.
    peak_army: u32,
    /// Three-resource (C3): the gatherers it keeps on its home well, held
    /// until they fall (so a new worker never relieves a keeper already there).
    keepers: Vec<Entity>,
    /// Three-resource (C3): its well guard detachment, held likewise.
    guards: Vec<Entity>,
    /// Three-resource (C3, F-083): guards recruited since the last attack
    /// wave went out (or since the start). At most `ai.guards` per wave, so a
    /// fallen guard is replaced once per wave, never body by body out of the
    /// army the wave is waiting for.
    guard_recruits: u32,
}

impl AiCommander {
    /// A commander for `faction`, with an RNG stream derived from the match
    /// `seed` and its faction slot — so one seed fixes both sides' behaviour,
    /// and the two sides do not share a stream.
    pub fn new(faction: Faction, seed: u64) -> Self {
        Self::with_index(faction, seed, None)
    }

    /// A commander for `faction` running the strategy named `id`, refused
    /// (never silently defaulted) if `content` has no such strategy: a typo in
    /// a matchup must not quietly play the default and report the result under
    /// a name nobody ran.
    ///
    /// The RNG stream is derived exactly as [`AiCommander::new`]'s is — from
    /// (`seed`, faction slot) **only**, never from the strategy — so one seed
    /// means one opening across every matchup, and a difference between two
    /// matchups is attributable to the scripts.
    pub fn with_strategy(
        content: &Content,
        faction: Faction,
        seed: u64,
        id: &str,
    ) -> Result<Self, UnknownStrategy> {
        match content.strategy_index(id) {
            Some(i) => Ok(Self::with_index(faction, seed, Some(i))),
            None => Err(UnknownStrategy {
                id: id.to_string(),
                faction: Some(faction),
            }),
        }
    }

    fn with_index(faction: Faction, seed: u64, strategy: Option<usize>) -> Self {
        let slot = faction_slot(faction) as u64;
        Self {
            faction,
            strategy,
            rng: SplitMix64::new(seed ^ slot.wrapping_mul(0x9E37_79B9_7F4A_7C15)),
            tick: 0,
            army_cursor: 0,
            next_attack_tick: 0,
            peak_army: 0,
            keepers: Vec::new(),
            guards: Vec::new(),
            guard_recruits: 0,
        }
    }

    /// The index of the strategy it was named with, or `None` if it runs the
    /// content's default.
    pub fn strategy_index(&self) -> Option<usize> {
        self.strategy
    }

    /// The script it actually runs, resolved against the content it plays on.
    /// Panics if the index is out of range, which can only mean the commander
    /// was built against *different* content than the match is running — a
    /// silent fallback there would report a match under the wrong strategy.
    pub fn strategy<'a>(&self, content: &'a Content) -> &'a StrategyDef {
        match self.strategy {
            None => &content.ai,
            Some(i) => content.strategies.get(i).unwrap_or_else(|| {
                panic!(
                    "commander's strategy index {i} is out of range for this content \
                     ({} strategies) — it was built against different content",
                    content.strategies.len()
                )
            }),
        }
    }

    pub fn tick(&self) -> u32 {
        self.tick
    }

    /// This commander's RNG state. The sim's only randomness lives here, and
    /// this is how a test checks that it moved only while the sim was running.
    pub fn rng_state(&self) -> u64 {
        self.rng.state()
    }
}

fn faction_slot(f: Faction) -> usize {
    match f {
        Faction::A => 0,
        Faction::B => 1,
    }
}

/// The scripted commanders on the field. Empty by default — a match with no AI
/// (every M1–M4b test) runs the same chain and simply has nobody to think.
#[derive(Resource, Debug, Default)]
pub struct AiCommanders(Vec<AiCommander>);

impl AiCommanders {
    /// Commanders for `factions`, all seeded from one match `seed`. Stored in
    /// faction-slot order, which is the order they act in: never insertion
    /// order, and never a map's.
    pub fn new(seed: u64, factions: &[Faction]) -> Self {
        let mut cs: Vec<AiCommander> = factions
            .iter()
            .map(|f| AiCommander::new(*f, seed))
            .collect();
        cs.sort_by_key(|c| faction_slot(c.faction));
        cs.dedup_by_key(|c| faction_slot(c.faction));
        Self(cs)
    }

    /// The commanders of one match: **one strategy per side**, named. Refused
    /// if either name is unknown to `content` (the error says which side and
    /// which id). Stored in faction-slot order, one commander per faction, and
    /// seeded exactly as [`AiCommanders::new`] seeds them — so the same seed
    /// means the same opening whatever the pairing.
    pub fn matchup(
        content: &Content,
        seed: u64,
        sides: &[(Faction, &str)],
    ) -> Result<Self, UnknownStrategy> {
        let mut cs: Vec<AiCommander> = sides
            .iter()
            .map(|(f, id)| AiCommander::with_strategy(content, *f, seed, id))
            .collect::<Result<_, _>>()?;
        cs.sort_by_key(|c| faction_slot(c.faction));
        cs.dedup_by_key(|c| faction_slot(c.faction));
        Ok(Self(cs))
    }

    pub fn commanders(&self) -> &[AiCommander] {
        &self.0
    }
}

/// A strategy was named that the loaded content does not have. Returned rather
/// than defaulted: every number B2/B3 print is keyed by strategy name, so a
/// typo must stop the caller, not mislabel a row.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct UnknownStrategy {
    /// The id that named nothing.
    pub id: String,
    /// The side that asked for it, when it was asked for on a side's behalf.
    pub faction: Option<Faction>,
}

impl std::fmt::Display for UnknownStrategy {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self.faction {
            Some(who) => write!(f, "no strategy `{}` (asked for by {:?})", self.id, who),
            None => write!(f, "no strategy `{}`", self.id),
        }
    }
}

impl std::error::Error for UnknownStrategy {}

// ---- world snapshot ---------------------------------------------------------

struct UnitRow {
    entity: Entity,
    pos: Vec2,
    def: usize,
    faction: Faction,
    on_a_job: bool,
    general: bool,
    /// Where it is already ordered to: its attack-move's destination, else
    /// its move target.
    dest: Option<Vec2>,
}

/// One ley-well (C3), as the commander sees it.
struct WellRow {
    entity: Entity,
    order_key: crate::sim::replay::SimOrderKey,
    pos: Vec2,
    state: WellState,
}

/// The three-resource world a commander plans its wells over: the RON block
/// and every well, by entity.
type WellsView<'a> = Option<(&'a ThreeResourceDef, &'a [WellRow])>;

struct BuildingRow {
    entity: Entity,
    pos: Vec2,
    def: usize,
    faction: Faction,
    queued: usize,
}

/// Nearest of `candidates` to `from`, ties broken by `sim_order_key` so the
/// choice never depends on query order or client entity recycling (`F-100 S6`).
fn nearest(
    candidates: &[(Entity, crate::sim::replay::SimOrderKey, Vec2)],
    from: Vec2,
) -> Option<(Entity, Vec2)> {
    candidates
        .iter()
        .min_by(|a, b| {
            let (da, db) = (a.2.distance_squared(from), b.2.distance_squared(from));
            da.partial_cmp(&db)
                .unwrap_or(std::cmp::Ordering::Equal)
                .then(a.1.cmp(&b.1))
        })
        .map(|(e, _, p)| (*e, *p))
}

// ---- the system -------------------------------------------------------------

/// One tick of every scripted commander. Runs **first among the deciders**:
/// only `economy::repair_gather_claims` precedes it, so no commander can read a
/// split gather claim as a live job (F-008). The orders it issues are applied
/// by `apply_commands` on the same tick — exactly
/// like a click that lands before the tick boundary.
#[allow(clippy::too_many_arguments, clippy::type_complexity)]
pub fn ai_commanders(
    content: Res<Content>,
    stock: Res<Stockpiles>,
    mut ai: ResMut<AiCommanders>,
    mut journal: ResMut<AiJournal>,
    mut queue: ResMut<CommandQueue>,
    // A campaign battle's state (C1) — absent in a skirmish, where the
    // commander plays exactly the script it always played.
    battle: Option<Res<BattleState>>,
    mut battle_journal: Option<ResMut<BattleAiJournal>>,
    // The match's nations (C2): what the commander's own side pays.
    nations: Option<Res<NationRules>>,
    // The three-resource economy (C3), if this match plays it: what each unit
    // is paid in, and the ley-wells it details keepers and guards to.
    three: Option<Res<ThreeEconomy>>,
    units: Query<(
        Entity,
        Option<&crate::sim::replay::SimId>,
        Option<&crate::sim::replay::SimBatch>,
        &Position,
        &UnitDefIdx,
        &Faction,
        Option<&GatherTarget>,
        Has<General>,
        Option<&MoveTarget>,
        Option<&AttackMoveDest>,
    )>,
    buildings: Query<(
        Entity,
        Option<&crate::sim::replay::SimId>,
        Option<&crate::sim::replay::SimBatch>,
        &Position,
        &Building,
        &Faction,
        &ProductionQueue,
    )>,
    nodes: Query<
        (
            Entity,
            Option<&crate::sim::replay::SimId>,
            Option<&crate::sim::replay::SimBatch>,
            &Position,
        ),
        With<ResourceNode>,
    >,
    wells: Query<(
        Entity,
        Option<&crate::sim::replay::SimId>,
        Option<&crate::sim::replay::SimBatch>,
        &Position,
        &LeyWell,
    )>,
) {
    if ai.0.is_empty() {
        return;
    }

    // ---- snapshot, in a stable order (prefers (SimBatch, SimId), F-100 S6) -
    let mut unit_rows: Vec<(UnitRow, crate::sim::replay::SimOrderKey)> = units
        .iter()
        .map(|(entity, id, batch, pos, def, faction, job, general, to, attack_to)| {
            (
                UnitRow {
                    entity,
                    pos: pos.0,
                    def: def.0,
                    faction: *faction,
                    on_a_job: job.is_some(),
                    general,
                    dest: attack_to.map(|d| d.0).or(to.map(|t| t.0)),
                },
                crate::sim::replay::sim_order_key(id, batch, entity),
            )
        })
        .collect();
    unit_rows.sort_unstable_by_key(|(_, k)| *k);
    let unit_rows: Vec<UnitRow> = unit_rows.into_iter().map(|(r, _)| r).collect();

    let mut building_rows: Vec<(BuildingRow, crate::sim::replay::SimOrderKey)> = buildings
        .iter()
        .map(|(entity, id, batch, pos, b, faction, q)| {
            (
                BuildingRow {
                    entity,
                    pos: pos.0,
                    def: b.def,
                    faction: *faction,
                    queued: q.items.len(),
                },
                crate::sim::replay::sim_order_key(id, batch, entity),
            )
        })
        .collect();
    building_rows.sort_unstable_by_key(|(_, k)| *k);
    let building_rows: Vec<BuildingRow> = building_rows.into_iter().map(|(r, _)| r).collect();

    let mut node_rows: Vec<(Entity, crate::sim::replay::SimOrderKey, Vec2)> = nodes
        .iter()
        .map(|(e, id, batch, p)| (e, crate::sim::replay::sim_order_key(id, batch, e), p.0))
        .collect();
    node_rows.sort_unstable_by_key(|(_, k, _)| *k);

    // The three-resource economy (C3): only when the match plays it. An
    // Alloy-only commander sees no wells and prices everything in Alloy, so
    // it decides exactly as before C3.
    let economy = if three.is_some() {
        EconomyMode::ThreeResource
    } else {
        EconomyMode::Alloy
    };
    let mut well_rows: Vec<(WellRow, crate::sim::replay::SimOrderKey)> = wells
        .iter()
        .map(|(entity, id, batch, p, w)| {
            let key = crate::sim::replay::sim_order_key(id, batch, entity);
            (
                WellRow {
                    entity,
                    order_key: key,
                    pos: p.0,
                    state: w.state(),
                },
                key,
            )
        })
        .collect();
    well_rows.sort_unstable_by_key(|(_, k)| *k);
    let well_rows: Vec<WellRow> = well_rows.into_iter().map(|(r, _)| r).collect();
    let wells_view: WellsView = three
        .as_ref()
        .and(content.three_resource.as_ref())
        .map(|t| (t, well_rows.as_slice()));

    // The battle AI's numbers apply only in a battle (and only if the content
    // has them — `validate` insists on them wherever there are Generals).
    let battle = battle.as_deref().zip(content.general_ai.as_ref());
    for commander in ai.0.iter_mut() {
        let tick = commander.tick;
        commander.tick = commander.tick.saturating_add(1);
        // Its *own* cadence: two strategies with different APMs must not both
        // think on the default's beat.
        if tick % commander.strategy(&content).think_interval_ticks != 0 {
            continue;
        }
        think(
            commander,
            tick,
            &content,
            Defs::new(&content, nations.as_deref()).in_economy(economy),
            &stock,
            &unit_rows,
            &building_rows,
            &node_rows,
            wells_view,
            battle,
            battle_journal.as_deref_mut(),
            &mut queue,
            &mut journal,
        );
    }
}

/// One decision by one commander. Split out so the whole script reads top to
/// bottom: mine, replace workers, open the barracks, build the army, attack.
#[allow(clippy::too_many_arguments)]
fn think(
    c: &mut AiCommander,
    tick: u32,
    content: &Content,
    defs: Defs,
    stock: &Stockpiles,
    units: &[UnitRow],
    buildings: &[BuildingRow],
    nodes: &[(Entity, crate::sim::replay::SimOrderKey, Vec2)],
    wells: WellsView,
    battle: Option<(&BattleState, &GeneralAiDef)>,
    mut battle_journal: Option<&mut BattleAiJournal>,
    queue: &mut CommandQueue,
    journal: &mut AiJournal,
) {
    let script = c.strategy(content);
    let me = c.faction;

    let order = |queue: &mut CommandQueue, journal: &mut AiJournal, o: Order, a: AiAction| {
        queue.0.push_back(o.issued_by(me));
        journal.0.push((tick, me, a));
    };
    let mut battle_order = |queue: &mut CommandQueue, o: Order, a: BattleAiAction| {
        queue.0.push_back(o.issued_by(me));
        if let Some(j) = battle_journal.as_deref_mut() {
            j.0.push((tick, me, a));
        }
    };

    // Its HQ: the victory building it owns (lowest entity index if it somehow
    // owns several). Without one it has no economy and no rally point.
    let hq = buildings
        .iter()
        .find(|b| b.faction == me && content.buildings.get(b.def).is_some_and(|def| def.victory))
        .map(|b| (b.entity, b.pos, b.queued));

    // Its well detachments (C3): none in an Alloy-only match.
    let posts = match (wells, hq) {
        (Some((t, w)), Some((_, hq_pos, _))) => {
            let enemy_hq = buildings
                .iter()
                .find(|b| {
                    b.faction != me
                        && content.buildings.get(b.def).is_some_and(|def| def.victory)
                })
                .map(|b| b.pos);
            Posts::assign(c, content, t, w, units, hq_pos, enemy_hq)
        }
        _ => Posts::default(),
    };

    // Its fighters: combat units of the roster (never a General, never a
    // gatherer) — the wave, the guard, and what a retreat is measured on.
    // A well guard (C3) is detailed to its well, not to the army.
    let force: Vec<Entity> = units
        .iter()
        .filter(|u| u.faction == me && content.units.get(u.def).is_some_and(|d| d.offense > 0))
        .map(|u| u.entity)
        .filter(|e| !posts.guards.contains(e))
        .collect();

    // ---- 0. campaign battle: retreat on the RON threshold (C1) -------------
    // Losses are measured against the most fighters it has seen at one
    // decision. Once it has lost `retreat_at_army_lost` of them it orders its
    // side off the field — once; from then on the withdrawal commands its
    // units and the commander has nothing left to decide.
    if let Some((b, ai)) = battle {
        if b.retreating(me) {
            return;
        }
        let now = force.len() as u32;
        c.peak_army = c.peak_army.max(now);
        let lost = c.peak_army - now;
        if c.peak_army > 0
            && u64::from(lost) * 1000 >= u64::from(c.peak_army) * u64::from(ai.retreat_milli())
        {
            battle_order(queue, Order::Retreat { faction: me }, BattleAiAction::Retreat);
            return;
        }
    }

    if let Some((hq_entity, hq_pos, hq_queued)) = hq {
        economy(
            c, tick, content, defs, stock, units, buildings, nodes, &posts.keepers, hq_entity,
            hq_pos, hq_queued, wells.is_some(), queue, journal,
        );
        posts.order(tick, me, units, queue, journal);
    } else if battle.is_none() {
        // A skirmish commander without an HQ has no economy and no rally
        // point. (A battle side may field an army with no city: it still
        // guards and attacks.)
        return;
    }

    // ---- 5a. campaign battle: guard the General (C1) -----------------------
    // An enemy fighter within `guard_radius` of one of its Generals (the
    // first so threatened, by entity) pulls the whole army onto him, in place
    // of this decision's wave.
    if let Some((_, ai)) = battle {
        let r2 = ai.guard_radius * ai.guard_radius;
        let threatened = units
            .iter()
            .filter(|g| g.faction == me && g.general)
            .find(|g| {
                units.iter().any(|e| {
                    e.faction != me
                        && content.unit_def(e.def).is_some_and(|d| d.offense > 0)
                        && e.pos.distance_squared(g.pos) <= r2
                })
            });
        if let Some(g) = threatened {
            if !force.is_empty() {
                let count = force.len() as u32;
                battle_order(
                    queue,
                    Order::AttackMove {
                        units: force,
                        dest: g.pos,
                    },
                    BattleAiAction::Guard {
                        general: g.entity,
                        force: count,
                    },
                );
            }
            return;
        }
    }

    // ---- 5. attack: send the wave at the enemy HQ --------------------------
    // In a battle, a side with no city cannot grow its army, so it attacks
    // once it has all it is going to get (its peak, if below the script's
    // wave size); and with no enemy HQ, the wave goes for the enemy General.
    let wave_size = match battle {
        Some(_) if hq.is_none() && c.peak_army > 0 => script.attack_at_army.min(c.peak_army),
        _ => script.attack_at_army,
    };
    if force.len() as u32 >= wave_size && tick >= c.next_attack_tick {
        let enemy_hq = buildings
            .iter()
            .find(|b| {
                b.faction != me && content.buildings.get(b.def).is_some_and(|def| def.victory)
            })
            .map(|b| b.pos);
        let enemy_general = || {
            battle.and_then(|_| {
                units
                    .iter()
                    .find(|u| u.faction != me && u.general)
                    .map(|u| u.pos)
            })
        };
        if let Some(target) = enemy_hq.or_else(enemy_general) {
            let spread = script.attack_spread;
            let dest = target
                + Vec2::new(
                    c.rng.range_f32(-spread, spread),
                    c.rng.range_f32(-spread, spread),
                );
            c.next_attack_tick = tick.saturating_add(script.attack_interval_ticks);
            c.guard_recruits = 0;
            let count = force.len() as u32;
            // The wave's order is content (`wave_order`, B4, F-048). The
            // journal entry is the same `Attack` either way: the order kind is
            // a function of the strategy, and the command log records it
            // exactly (`LoggedOrder::AttackMove`), so the action trace — and
            // every journal pin taken on it — means what it always meant.
            let wave = match script.wave_order {
                WaveOrder::Move => Order::MoveTo { units: force, dest },
                WaveOrder::AttackMove => Order::AttackMove { units: force, dest },
            };
            order(queue, journal, wave, AiAction::Attack { dest, force: count });
        }
    }
}

/// Steps 1–4 of a decision: mine, replace workers, open the barracks, build
/// the army. Needs the commander's HQ.
#[allow(clippy::too_many_arguments)]
fn economy(
    c: &mut AiCommander,
    tick: u32,
    content: &Content,
    defs: Defs,
    stock: &Stockpiles,
    units: &[UnitRow],
    buildings: &[BuildingRow],
    nodes: &[(Entity, crate::sim::replay::SimOrderKey, Vec2)],
    keepers: &[Entity],
    hq_entity: Entity,
    hq_pos: Vec2,
    hq_queued: usize,
    three: bool,
    queue: &mut CommandQueue,
    journal: &mut AiJournal,
) {
    let script = c.strategy(content);
    let me = c.faction;
    let order = |queue: &mut CommandQueue, journal: &mut AiJournal, o: Order, a: AiAction| {
        queue.0.push_back(o.issued_by(me));
        journal.0.push((tick, me, a));
    };

    // What it can still spend this decision, per bank. Orders are
    // all-or-nothing and charged by the sim, but the commander tracks its own
    // budget so one decision never commits the same resource twice. A unit is
    // paid from the bank of its price (`Defs::unit_price`): Alloy for every
    // unit in an Alloy-only match, its own resource in a three-resource one
    // (C3). Buildings are Alloy in both.
    let mut budget = Budget::of(stock, me);

    // ---- 1. mine: every idle gatherer gets a deposit -----------------------
    // (A keeper, C3, stands on its well instead.)
    if !nodes.is_empty() {
        for u in units
            .iter()
            .filter(|u| u.faction == me && !u.on_a_job && !keepers.contains(&u.entity))
        {
            if !content.units.get(u.def).is_some_and(|d| d.gathers) {
                continue;
            }
            let Some((node, node_pos)) = nearest(nodes, u.pos) else {
                break;
            };
            order(
                queue,
                journal,
                Order::Gather {
                    units: vec![u.entity],
                    node,
                    node_pos,
                },
                AiAction::Gather {
                    unit: u.entity,
                    node,
                },
            );
        }
    }

    // ---- 2. workers: keep `worker_target` on the field ---------------------
    // (A keeper is not mining, so it does not count.)
    let workers_now = units
        .iter()
        .filter(|u| u.faction == me && content.units.get(u.def).is_some_and(|d| d.gathers))
        .filter(|u| !keepers.contains(&u.entity))
        .count() as u32;
    if let Some(worker) = hq_worker(content, hq_entity, buildings) {
        let (bank, cost) = defs.unit_price(me, worker).unwrap_or((Bank::Alloy, u32::MAX));
        let pending = hq_queued as u32;
        if workers_now.saturating_add(pending) < script.worker_target_in(three)
            && hq_queued == 0
            && budget.get(bank) >= cost
        {
            budget.take(bank, cost);
            order(
                queue,
                journal,
                Order::Train {
                    building: hq_entity,
                    unit: worker,
                },
                AiAction::TrainWorker { at: hq_entity },
            );
        }
    }

    // ---- 3. tech: every barracks the script opens, in RON order ------------
    // Each opening goes up once, on the first decision at or after its own tick
    // that the commander can pay for — and a strategy may open several, which
    // is how its army spans domains.
    //
    // The list is **counted, not searched** (B3.5 AC0b): a building named N
    // times is N placements, so the k-th opening of a building is satisfied
    // only once the commander owns more than k of it (including any placed
    // earlier in *this* decision, which the world does not show yet). With one
    // opening per building this is exactly "do I have one?", so the shipped
    // data behaves as it did in M4c, RNG included: one draw, taken only when
    // the placement actually happens — a placement it cannot afford consumes
    // no randomness.
    //
    // Per opened def: (def, how many the commander has, how many openings of it
    // this loop has already walked). A `Vec` keyed by def, never a map.
    //
    // **Opening reservation (B4, F-041).** An opening is *due* once `tick >=
    // at_tick` and it is not standing (counted as above, so a barracks that was
    // lost is due again). The first due opening this walk cannot pay for, in
    // RON order, has its Alloy **reserved**, held back from the army step
    // below: **while an opening is due, the army waits**, and the stockpile
    // climbs to the opening's price instead of being spent on cheaper bodies
    // (F-035). The tech walk itself is unchanged — a later, cheaper opening
    // that is due and affordable still goes up past an unaffordable one, and
    // still takes the only RNG draw, as before (B3.5 AC0b). The worker step
    // (above) is not held: workers are the income that pays for the opening.
    // An opening whose `at_tick` is still ahead reserves nothing, so a
    // one-opening script, and any script once all its openings stand, plays
    // exactly as it did before B4.
    //
    // The proof switch: built with `--features no-opening-reservation`
    // nothing is ever reserved, which is the pre-B4 commander exactly. It
    // exists so "the reservation is the only behavioural change" can be re-run,
    // not taken on trust (F-041); no shipped build turns it on.
    const RESERVING: bool = !cfg!(feature = "no-opening-reservation");
    let mut reserve: Option<u32> = None;
    let mut tech: Vec<(usize, usize, usize)> = Vec::new();
    for opening in script.barracks_in(three) {
        let Some(def) = content.building_index(&opening.building) else {
            continue;
        };
        let slot = match tech.iter().position(|(d, _, _)| *d == def) {
            Some(i) => i,
            None => {
                let have = buildings
                    .iter()
                    .filter(|b| b.faction == me && b.def == def)
                    .count();
                tech.push((def, have, 0));
                tech.len() - 1
            }
        };
        let (_, have, walked) = tech[slot];
        tech[slot].2 = walked + 1;
        if have > walked {
            continue; // this opening is already standing
        }
        let cost = defs.building(me, def).map_or(u32::MAX, |b| b.alloy_cost);
        if tick >= opening.at_tick && budget.get(Bank::Alloy) >= cost {
            // It is standing as far as the *next* openings are concerned, even
            // though `apply_commands` has not spawned it yet.
            tech[slot].1 = have + 1;
            budget.take(Bank::Alloy, cost);
            // The only thing chance decides: which way the barracks goes.
            let angle = c.rng.range_f32(0.0, std::f32::consts::TAU);
            let pos = hq_pos + Vec2::new(angle.cos(), angle.sin()) * opening.offset;
            order(
                queue,
                journal,
                Order::Place {
                    faction: me,
                    building: def,
                    pos,
                },
                AiAction::PlaceBarracks {
                    building: def,
                    pos,
                },
            );
        } else if RESERVING && tick >= opening.at_tick && reserve.is_none() {
            reserve = Some(cost);
        }
    }
    let reserve = reserve.unwrap_or(0);

    // ---- 4. army: the repeating build order --------------------------------
    // The next unit of the cursor is trained at one of *its own* barracks that
    // produces it (the loader has already refused a strategy asking for a unit
    // none of them can make). If no such barracks is up yet, or they are all
    // full, the cursor waits rather than skipping ahead — the build order is an
    // order.
    //
    // **Which** one (B3.5 AC0b): every barracks the commander owns whose def is
    // one its script opens and which can produce the unit is a candidate, and
    // it picks the one with the **shallowest queue, ties broken by ascending
    // `Entity::to_bits()`** — so several barracks fill evenly and no query or
    // archetype order can reach the choice (`buildings` is already sorted by
    // entity bits, so `min_by_key` on the queue length alone is that rule).
    //
    // "Full" is `script.queue_depth`, read off *this commander's own* strategy
    // (B3.5): the cap on units-in-production **at one barracks** is content, not
    // a Rust constant, and two sides in one match may run different depths.
    // Still **one order per decision** — one line is topped up by one, so the
    // per-decision `budget` commits at most one unit's Alloy.
    //
    // It pays only out of what the tech step's `reserve` leaves (B4): the
    // Alloy of a due, unplaced opening is not the army's to spend. Units
    // already queued keep building; the hold only stops new orders, whatever
    // `queue_depth` allows.
    if let Some(unit) = script
        .army_at(c.army_cursor)
        .and_then(|id| content.unit_index(id))
    {
        let target = buildings
            .iter()
            .filter(|b| {
                b.faction == me
                    && tech.iter().any(|(def, _, _)| *def == b.def)
                    && content.produces(b.def, unit)
            })
            .min_by_key(|b| b.queued);
        if let Some(b) = target {
            if (b.queued as u32) < script.queue_depth {
                let (bank, cost) = defs.unit_price(me, unit).unwrap_or((Bank::Alloy, u32::MAX));
                // The reserve is Alloy held for an opening: it holds back
                // only a unit paid in Alloy (every unit, in Alloy-only).
                let held = if bank == Bank::Alloy { reserve } else { 0 };
                if budget.get(bank) >= cost.saturating_add(held) {
                    budget.take(bank, cost);
                    c.army_cursor = c.army_cursor.wrapping_add(1);
                    order(
                        queue,
                        journal,
                        Order::Train {
                            building: b.entity,
                            unit,
                        },
                        AiAction::TrainArmy { unit },
                    );
                }
            }
        }
    }
    // `budget` has done its job (one decision never commits the same Alloy
    // twice); the attack spends nothing.
    let _ = budget;
}

/// What a commander can still spend this decision, per bank.
struct Budget([u32; 3]);

impl Budget {
    fn of(stock: &Stockpiles, me: Faction) -> Self {
        Budget([stock.alloy(me), stock.biomass(me), stock.aether(me)])
    }

    fn slot(bank: Bank) -> usize {
        match bank {
            Bank::Alloy => 0,
            Bank::Biomass => 1,
            Bank::Aether => 2,
        }
    }

    fn get(&self, bank: Bank) -> u32 {
        self.0[Self::slot(bank)]
    }

    fn take(&mut self, bank: Bank, n: u32) {
        let v = &mut self.0[Self::slot(bank)];
        *v = v.saturating_sub(n);
    }
}

// ---- the ley-wells (C3) -------------------------------------------------------

/// A commander's well detachments for one decision. Empty in an Alloy-only
/// match (and with no HQ to call a well home), so nothing below acts there.
#[derive(Default)]
struct Posts {
    /// Its home well: the well nearest its HQ (ties by entity).
    home: Option<(Entity, Vec2)>,
    /// Where its guards go: the home well while an enemy is on it, else the
    /// nearest well that is neither its home nor the enemy's (the middle).
    guard_well: Option<(Entity, Vec2)>,
    /// Within this of a well a unit is on it and is left alone.
    near: f32,
    /// Its keepers: `ai.keepers` gatherers ([`detail`]).
    keepers: Vec<Entity>,
    /// Its guards: `ai.guards` fighters, never a General ([`detail`]).
    guards: Vec<Entity>,
}

impl Posts {
    fn assign(
        c: &mut AiCommander,
        content: &Content,
        t: &ThreeResourceDef,
        wells: &[WellRow],
        units: &[UnitRow],
        hq_pos: Vec2,
        enemy_hq: Option<Vec2>,
    ) -> Self {
        let me = c.faction;
        let all: Vec<(Entity, crate::sim::replay::SimOrderKey, Vec2)> =
            wells.iter().map(|w| (w.entity, w.order_key, w.pos)).collect();
        let Some(home) = nearest(&all, hq_pos) else {
            return Posts::default();
        };
        let enemy_home = enemy_hq.and_then(|p| nearest(&all, p)).map(|(e, _)| e);
        let others: Vec<(Entity, crate::sim::replay::SimOrderKey, Vec2)> = all
            .iter()
            .copied()
            .filter(|(e, _, _)| *e != home.0 && Some(*e) != enemy_home)
            .collect();
        // "An enemy is on it": the enemy holds it or contests it (a keeper
        // standing there turns an enemy's take into a contest).
        let enemy_at_home = wells.iter().any(|w| {
            w.entity == home.0
                && match w.state {
                    WellState::Contested => true,
                    WellState::Held(f) => f != me,
                    WellState::Empty => false,
                }
        });
        let guard_well = if enemy_at_home {
            Some(home)
        } else {
            nearest(&others, hq_pos).or(Some(home))
        };
        let keepers = detail(&mut c.keepers, t.ai.keepers, units, |u| {
            u.faction == me && content.units.get(u.def).is_some_and(|d| d.gathers)
        });
        // A fallen guard is replaced only after the next wave goes out (F-083).
        // Refilling at once starved the wave in a mirror: every new body walked
        // alone to the middle well and traded 1-for-1 with the enemy's
        // replacement, so neither army reached `attack_at_army` and the match
        // ran to the cap.
        let fighter = |u: &UnitRow| {
            u.faction == me && !u.general && content.units.get(u.def).is_some_and(|d| d.offense > 0)
        };
        c.guards.retain(|e| units.iter().any(|u| u.entity == *e && fighter(u)));
        let standing = c.guards.len() as u32;
        let room = t.ai.guards.saturating_sub(c.guard_recruits);
        let guards = detail(&mut c.guards, t.ai.guards.min(standing + room), units, fighter);
        c.guard_recruits += guards.len() as u32 - standing;
        Posts {
            home: Some(home),
            guard_well,
            near: t.wells.hold_radius * t.ai.on_well_fraction,
            keepers,
            guards,
        }
    }

    /// Whether `u` needs an order to `to`: not already on it, nor on its way.
    fn needs(&self, u: &UnitRow, to: Vec2) -> bool {
        u.pos.distance(to) > self.near && u.dest != Some(to)
    }

    /// Send every keeper home and the guards to their well, sparing any
    /// already there or on the way.
    fn order(
        &self,
        tick: u32,
        me: Faction,
        units: &[UnitRow],
        queue: &mut CommandQueue,
        journal: &mut AiJournal,
    ) {
        let row = |e: Entity| units.iter().find(|u| u.entity == e);
        if let Some((well, pos)) = self.home {
            for &k in &self.keepers {
                if row(k).is_some_and(|u| self.needs(u, pos)) {
                    queue.0.push_back(Order::MoveTo { units: vec![k], dest: pos }.issued_by(me));
                    journal.0.push((tick, me, AiAction::Keep { unit: k, well }));
                }
            }
        }
        if let Some((well, pos)) = self.guard_well {
            let going: Vec<Entity> = self
                .guards
                .iter()
                .copied()
                .filter(|&g| row(g).is_some_and(|u| self.needs(u, pos)))
                .collect();
            if !going.is_empty() {
                let force = going.len() as u32;
                queue.0.push_back(
                    Order::AttackMove {
                        units: going,
                        dest: pos,
                    }
                    .issued_by(me),
                );
                journal.0.push((tick, me, AiAction::Guard { well, force }));
            }
        }
    }
}

/// Keep a detachment of `n`: the members still standing (and still fit) stay,
/// and vacancies are filled from `units` in their stable (entity) order.
fn detail(
    held: &mut Vec<Entity>,
    n: u32,
    units: &[UnitRow],
    fits: impl Fn(&UnitRow) -> bool,
) -> Vec<Entity> {
    held.retain(|e| units.iter().any(|u| u.entity == *e && fits(u)));
    held.truncate(n as usize);
    for u in units.iter().filter(|u| fits(u)) {
        if held.len() >= n as usize {
            break;
        }
        if !held.contains(&u.entity) {
            held.push(u.entity);
        }
    }
    held.clone()
}

/// The gatherer this HQ can train: the first unit in its RON `produces` list
/// whose definition gathers. Data, so "the HQ makes workers" is not a fact
/// spelled out in Rust.
fn hq_worker(content: &Content, hq: Entity, buildings: &[BuildingRow]) -> Option<usize> {
    let def = buildings.iter().find(|b| b.entity == hq)?.def;
    content
        .buildings
        .get(def)?
        .produces
        .iter()
        .filter_map(|id| content.unit_index(id))
        .find(|&u| content.units[u].gathers)
}

// L1 unit tests: the script's pure parts (cursor walk, seeding).
#[cfg(test)]
mod tests {
    use super::*;
    use std::path::PathBuf;

    fn content() -> Content {
        Content::load_from_dir(&PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("assets/data"))
            .expect("content loads")
    }

    #[test]
    fn the_army_build_order_repeats_in_ron_order() {
        let c = content();
        let cycle = c.ai.cycle_len().expect("cycle fits u32");
        assert!(cycle > 0);
        // The walk is a pure function of the cursor: cursor n and n + cycle name
        // the same unit, for every n.
        for n in 0..(cycle * 3) {
            assert_eq!(c.ai.army_at(n), c.ai.army_at(n + cycle), "cursor {n}");
        }
        // And it visits every entry of the build order.
        for item in &c.ai.army {
            assert!(
                (0..cycle).any(|n| c.ai.army_at(n) == Some(item.unit.as_str())),
                "`{}` never comes up",
                item.unit
            );
        }
    }

    /// B3.5: the production cap the army step obeys comes off *the commander's
    /// own* strategy, never the content's default. With a set where one entry
    /// is deeper than the default, a commander named onto it must report that
    /// depth — which is what makes two sides at different depths possible.
    #[test]
    fn a_commander_reads_the_queue_depth_of_its_own_strategy() {
        let mut c = content();
        let deep = c.strategies.len() - 1;
        let id = c.strategies[deep].id.clone();
        c.strategies[deep].queue_depth = 4;
        let cmd = AiCommander::with_strategy(&c, Faction::A, 1, &id).expect("a named strategy");
        assert_eq!(cmd.strategy(&c).queue_depth, 4);
        // ...while the default is untouched at the shipped depth.
        assert_eq!(c.ai.queue_depth, 1);
        assert_eq!(
            AiCommander::new(Faction::B, 1).strategy(&c).queue_depth,
            1,
            "an unnamed commander did not fall back to the default's depth"
        );
    }

    #[test]
    fn commanders_are_seeded_per_faction_and_ordered_by_slot() {
        let cs = AiCommanders::new(7, &[Faction::B, Faction::A]);
        assert_eq!(
            cs.commanders()
                .iter()
                .map(|c| c.faction)
                .collect::<Vec<_>>(),
            vec![Faction::A, Faction::B],
            "commanders act in faction-slot order, not insertion order"
        );
        // One seed, two independent streams; the same seed, the same stream.
        let draw = |f, seed| AiCommander::new(f, seed).rng.next_u64();
        assert_ne!(draw(Faction::A, 7), draw(Faction::B, 7));
        assert_eq!(draw(Faction::A, 7), draw(Faction::A, 7));
        assert_ne!(draw(Faction::A, 7), draw(Faction::A, 8));
    }

    #[test]
    fn a_named_strategy_resolves_to_an_index_and_an_unknown_one_is_refused() {
        let c = content();
        let cmd = AiCommander::with_strategy(&c, Faction::A, 3, &c.default_strategy)
            .expect("the default is a named strategy");
        assert_eq!(cmd.strategy_index(), c.strategy_index(&c.default_strategy));
        assert_eq!(cmd.strategy(&c).id, c.default_strategy);
        // `new` carries no index and resolves to the content's default.
        let plain = AiCommander::new(Faction::A, 3);
        assert_eq!(plain.strategy_index(), None);
        assert_eq!(plain.strategy(&c).id, c.default_strategy);
        // A name nobody has is an error, not a quiet default.
        let err = AiCommander::with_strategy(&c, Faction::B, 3, "no_such_plan").unwrap_err();
        assert_eq!(err.id, "no_such_plan");
        assert_eq!(err.faction, Some(Faction::B));
    }

    #[test]
    fn a_matchup_seeds_exactly_as_the_default_constructor_does() {
        let c = content();
        let pair = AiCommanders::matchup(
            &c,
            7,
            &[
                (Faction::B, c.default_strategy.as_str()),
                (Faction::A, c.default_strategy.as_str()),
            ],
        )
        .expect("both sides name the default");
        let plain = AiCommanders::new(7, &[Faction::A, Faction::B]);
        assert_eq!(
            pair.commanders()
                .iter()
                .map(|k| (k.faction, k.rng_state()))
                .collect::<Vec<_>>(),
            plain
                .commanders()
                .iter()
                .map(|k| (k.faction, k.rng_state()))
                .collect::<Vec<_>>(),
            "naming the default changed the seed derivation"
        );
    }

    #[test]
    fn a_faction_gets_exactly_one_commander() {
        let cs = AiCommanders::new(1, &[Faction::A, Faction::A, Faction::B]);
        assert_eq!(cs.commanders().len(), 2, "a faction was given two brains");
        // ...and so does a matchup, however it was spelled.
        let c = content();
        let d = c.default_strategy.as_str();
        let cs = AiCommanders::matchup(
            &c,
            1,
            &[(Faction::A, d), (Faction::A, d), (Faction::B, d)],
        )
        .unwrap();
        assert_eq!(cs.commanders().len(), 2, "a faction was given two brains");
    }
}
