//! The Alloy economy (M4a): per-faction stockpiles and the worker
//! gather/deposit loop. **Render-free** — ECS + math + `Content` only.
//!
//! Every number this module uses (load size, harvest duration, interaction
//! radii, costs) comes from `assets/data/*.ron` via [`Content`]; there are no
//! economy constants in Rust.
//!
//! ## Conservation
//! Alloy is only ever *moved*, never minted: a harvest subtracts exactly what it
//! adds to the worker's [`Carrying`], and a deposit moves exactly that into the
//! faction [`Stockpiles`]. So at every tick
//! `stockpile + carried + still-in-deposit` is invariant.
//!
//! The one exception is a three-resource match (C3) whose nation has an
//! `AlloyYield` trait ("richer mines"): its deposits bank a per-mille bonus on
//! top of the load, minted at the stockpile and accounted in
//! [`crate::sim::three::ThreeEconomy`]. Alloy-only matches never mint.
//!
//! ## Determinism
//! No wall-clock and no hash maps: stockpiles are a fixed-size array indexed by
//! faction, definitions are looked up by index into the stable RON order, and
//! wherever the outcome could depend on which worker acts first (two workers
//! draining the last of a deposit) the entities are processed in ascending
//! entity-index order rather than in query/archetype order.

use bevy::ecs::prelude::*;
use bevy::math::Vec2;
use std::collections::VecDeque;

use crate::sim::content::Content;
use crate::sim::nation::{Defs, NationRules};
use crate::sim::spatial::Faction;
use crate::sim::three::{Bank, ThreeEconomy};
use crate::sim::{GatherTarget, MoveTarget, Position, ResourceNode};

// ---- stockpiles ------------------------------------------------------------

fn faction_slot(f: Faction) -> usize {
    match f {
        Faction::A => 0,
        Faction::B => 1,
    }
}

/// Banked Alloy per faction. A fixed-size array (not a map) so iteration order
/// can never influence a sim outcome.
///
/// C3 adds a Biomass and an Aether bank per faction. They stay at 0 in an
/// Alloy-only match (nothing ever adds to them there), and they are hashed
/// only in a three-resource match ([`crate::sim::three`]).
#[derive(Resource, Debug, Default, Clone, Copy, PartialEq, Eq)]
pub struct Stockpiles {
    alloy: [u32; 2],
    biomass: [u32; 2],
    aether: [u32; 2],
}

impl Stockpiles {
    /// Start both factions at `amount` Alloy (match setup).
    pub fn starting(amount: u32) -> Self {
        Self {
            alloy: [amount, amount],
            ..Default::default()
        }
    }

    /// Start each faction at its own Alloy, indexed by faction slot (A, B):
    /// a campaign battle, where a nation's size sets its purse (C4).
    pub fn starting_each(amount: [u32; 2]) -> Self {
        Self {
            alloy: amount,
            ..Default::default()
        }
    }

    pub fn alloy(&self, f: Faction) -> u32 {
        self.alloy[faction_slot(f)]
    }

    /// Banked Biomass (C3; 0 in an Alloy-only match).
    pub fn biomass(&self, f: Faction) -> u32 {
        self.biomass[faction_slot(f)]
    }

    /// Banked Aether (C3; 0 in an Alloy-only match).
    pub fn aether(&self, f: Faction) -> u32 {
        self.aether[faction_slot(f)]
    }

    fn bank_mut(&mut self, f: Faction, bank: Bank) -> &mut u32 {
        let s = faction_slot(f);
        match bank {
            Bank::Alloy => &mut self.alloy[s],
            Bank::Biomass => &mut self.biomass[s],
            Bank::Aether => &mut self.aether[s],
        }
    }

    /// What `f` holds in `bank`.
    pub fn amount(&self, f: Faction, bank: Bank) -> u32 {
        match bank {
            Bank::Alloy => self.alloy(f),
            Bank::Biomass => self.biomass(f),
            Bank::Aether => self.aether(f),
        }
    }

    /// [`Stockpiles::add`] into any bank: returns the amount accepted.
    #[must_use]
    pub fn add_in(&mut self, f: Faction, bank: Bank, amount: u32) -> u32 {
        let slot = self.bank_mut(f, bank);
        let accepted = amount.min(u32::MAX - *slot);
        *slot += accepted;
        accepted
    }

    /// [`Stockpiles::try_spend`] from any bank: all or nothing.
    #[must_use]
    pub fn try_spend_in(&mut self, f: Faction, bank: Bank, amount: u32) -> bool {
        let slot = self.bank_mut(f, bank);
        if *slot >= amount {
            *slot -= amount;
            true
        } else {
            false
        }
    }

    /// Bank as much of `amount` as the counter can actually hold and return the
    /// amount **accepted**. Alloy is only ever moved: whatever a full stockpile
    /// cannot take stays where it was (in the worker's hands), rather than being
    /// silently annihilated by a saturating add.
    #[must_use]
    pub fn add(&mut self, f: Faction, amount: u32) -> u32 {
        let slot = &mut self.alloy[faction_slot(f)];
        let accepted = amount.min(u32::MAX - *slot);
        *slot += accepted;
        accepted
    }

    /// All-or-nothing spend. Returns `true` iff the faction could afford it and
    /// the Alloy was deducted — the single place a cost is ever charged, so a
    /// rejected order costs nothing and an accepted one is charged exactly once.
    #[must_use]
    pub fn try_spend(&mut self, f: Faction, amount: u32) -> bool {
        let slot = &mut self.alloy[faction_slot(f)];
        if *slot >= amount {
            *slot -= amount;
            true
        } else {
            false
        }
    }
}

// ---- components ------------------------------------------------------------

/// Which [`Content::units`] definition this entity is (index into the stable RON
/// order). The data-driven replacement for hardcoded per-unit stats.
#[derive(Component, Clone, Copy, Debug, PartialEq, Eq)]
pub struct UnitDefIdx(pub usize);

/// Alloy currently in a worker's hands (in flight — not yet banked).
#[derive(Component, Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Carrying(pub u32);

/// Where a gathering worker is in its loop.
///
/// The other half of the economy's claim on a unit (F-008): it is a **required
/// component** of [`GatherTarget`], so the claim can never be written without
/// it, and `Default` (= `ToNode`, the start of the loop) is what that
/// requirement inserts.
#[derive(Component, Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum GatherPhase {
    /// Heading to the assigned deposit.
    #[default]
    ToNode,
    /// Standing at the deposit, mining one load.
    Harvesting { ticks_left: u32 },
    /// Heading back to a drop-off building with a load.
    ToDropoff,
}

/// A constructed building; `def` indexes [`Content::buildings`].
#[derive(Component, Clone, Copy, Debug, PartialEq, Eq)]
pub struct Building {
    pub def: usize,
}

/// One unit being trained.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct QueuedUnit {
    /// Index into [`Content::units`].
    pub unit: usize,
    pub ticks_left: u32,
}

/// Units each side has **built**, per unit type — the sim's own count of what
/// production actually put on the map.
///
/// Modelled on [`crate::sim::combat::Casualties`]: a sim-owned resource,
/// incremented at the site of the event it counts, installed with the sim chain
/// (F-004). It holds counts and never an [`Entity`] — a count is comparable
/// across runs and configurations, where raw entity bits are not (F-011).
///
/// **Counted at the spawn, not at the order** (F-022). An order can be refused
/// for want of Alloy, and a queued item can be sitting in a queue when the
/// match ends; neither is a unit that ever existed. [`production`] increments
/// this on the tick it spawns the unit, so "produced" means exactly "was on the
/// map at some point". It is therefore independent of
/// [`crate::sim::combat::Casualties`]: a unit that is built and then killed
/// counts in both.
///
/// Indexed by **faction slot** then by index into [`Content::units`] — the RON
/// order, fixed-size arrays and a `Vec`, never a map, so no iteration order can
/// reach a number.
#[derive(Resource, Debug, Clone, Default, PartialEq, Eq)]
pub struct Produced {
    counts: [Vec<u32>; 2],
}

impl Produced {
    /// How many of unit definition `unit` `f` has built. An index the run never
    /// produced reads as 0 rather than panicking — a count nobody reached is 0.
    pub fn count(&self, f: Faction, unit: usize) -> u32 {
        self.counts[faction_slot(f)].get(unit).copied().unwrap_or(0)
    }

    /// `f`'s whole column, by unit index. Shorter than the roster (possibly
    /// empty) when the tail of the roster was never built — read it through
    /// [`Produced::count`] if you need a fixed width.
    pub fn counts(&self, f: Faction) -> &[u32] {
        &self.counts[faction_slot(f)]
    }

    /// Every unit `f` built, of any type.
    pub fn total(&self, f: Faction) -> u32 {
        self.counts[faction_slot(f)].iter().sum()
    }

    /// Both sides, every type.
    pub fn grand_total(&self) -> u32 {
        self.total(Faction::A) + self.total(Faction::B)
    }

    /// Record one spawned unit. Private: only [`production`] may say a unit was
    /// produced.
    fn record(&mut self, f: Faction, unit: usize) {
        let column = &mut self.counts[faction_slot(f)];
        if column.len() <= unit {
            column.resize(unit + 1, 0);
        }
        column[unit] += 1;
    }
}

/// A building's production queue. Costs are charged when an item is *enqueued*,
/// never again when it completes.
#[derive(Component, Debug, Default)]
pub struct ProductionQueue {
    pub items: VecDeque<QueuedUnit>,
}

/// Query filter for a **half** claim: exactly one of the two components.
pub type SplitClaim = Or<(
    (With<GatherTarget>, Without<GatherPhase>),
    (With<GatherPhase>, Without<GatherTarget>),
)>;

/// Repair the invariant that the economy's claim is a **pair**: any entity
/// holding exactly one of `GatherTarget` / `GatherPhase` has its claim dropped
/// entirely, before anything reads it.
///
/// `#[require(GatherPhase)]` makes the claim a pair at *insertion*; it says
/// nothing about removal, so a bare `remove::<GatherPhase>()` leaves a lone
/// `GatherTarget` — and that is the F-008 shape exactly: [`gather`]'s query needs
/// both halves, so the economy can never see the unit again, while combat reads
/// the surviving target as "the economy owns this one" and refuses to let the
/// unit fight. Forever.
///
/// So the release side is structural too, in the only way that covers writers
/// the economy does not control: the owner **sweeps** for split claims each
/// tick. A claim the economy did not author is not a job; dropping it returns
/// the unit to its commander.
///
/// The guarantee is only as wide as this system's **position**, so state it
/// exactly: it runs first among the systems that play the match, and the readers of
/// `GatherTarget` it therefore protects are the three that exist —
/// [`crate::sim::ai::ai_commanders`], [`gather`] and [`crate::sim::combat::combat`].
/// It protects nothing ordered before it. Adding a fourth reader means ordering
/// it after this system (F-008); that constraint is the reason this sweep is not
/// simply folded into [`gather`].
pub fn repair_gather_claims(
    split: Query<
        (
            Entity,
            Option<&crate::sim::replay::SimId>,
            Option<&crate::sim::replay::SimBatch>,
        ),
        SplitClaim,
    >,
    mut commands: Commands,
) {
    // Stable order: prefers (SimBatch, SimId) over raw entity bits (F-100 S6).
    let mut broken: Vec<(Entity, crate::sim::replay::SimOrderKey)> = split
        .iter()
        .map(|(e, id, batch)| (e, crate::sim::replay::sim_order_key(id, batch, e)))
        .collect();
    broken.sort_unstable_by_key(|(_, k)| *k);
    for (e, _) in broken {
        release_gather_job(&mut commands.entity(e));
    }
}

/// Release the economy's claim on a unit — **the** implementation, so the pair
/// is always dropped together (F-008). A lone `GatherTarget` disarms a unit
/// forever (combat reads it as "the economy owns this one" and the economy's own
/// query needs both halves to ever release it), and a lone `GatherPhase` is a
/// phase for a job that no longer exists.
pub fn release_gather_job(ent: &mut EntityCommands) {
    ent.remove::<GatherTarget>().remove::<GatherPhase>();
}

// ---- the gather loop -------------------------------------------------------

/// Nearest drop-off building of `faction`, by squared distance with the sim
/// order key as the tie-break (so the choice never depends on query order or
/// entity recycling).
fn nearest_dropoff(
    content: &Content,
    faction: Faction,
    from: Vec2,
    dropoffs: &[(Entity, crate::sim::replay::SimOrderKey, Vec2, usize, Faction)],
) -> Option<Vec2> {
    dropoffs
        .iter()
        .filter(|(_, _, _, def, f)| {
            *f == faction && content.buildings.get(*def).is_some_and(|b| b.dropoff)
        })
        .min_by(|a, b| {
            let da = a.2.distance_squared(from);
            let db = b.2.distance_squared(from);
            da.partial_cmp(&db)
                .unwrap_or(std::cmp::Ordering::Equal)
                .then(a.1.cmp(&b.1))
        })
        .map(|(_, _, pos, _, _)| *pos)
}

/// Drive every gathering worker one tick through walk → harvest → return →
/// deposit. Runs in `FixedUpdate` before [`crate::sim::movement`] so the
/// `MoveTarget` it sets is followed on the same tick.
#[allow(clippy::type_complexity, clippy::too_many_arguments)]
pub fn gather(
    content: Res<Content>,
    // The match's nations (C2): each side's carry and harvest time.
    nations: Option<Res<NationRules>>,
    mut stock: ResMut<Stockpiles>,
    // The three-resource economy (C3), if this match plays it: the yield bonus.
    mut three: Option<ResMut<ThreeEconomy>>,
    mut nodes: Query<(&Position, &mut ResourceNode)>,
    buildings: Query<(
        Entity,
        Option<&crate::sim::replay::SimId>,
        Option<&crate::sim::replay::SimBatch>,
        &Position,
        &Building,
        &Faction,
    )>,
    // `Carrying` is optional here on purpose: the query must *see* every entity
    // that carries a gather marker, including one that has no business holding
    // it, so the economy can take the marker back (below).
    mut workers: Query<(
        Entity,
        Option<&crate::sim::replay::SimId>,
        Option<&crate::sim::replay::SimBatch>,
        &Position,
        &UnitDefIdx,
        &Faction,
        &GatherTarget,
        Option<&mut Carrying>,
        &mut GatherPhase,
    )>,
    mut commands: Commands,
) {
    let defs = Defs::new(&content, nations.as_deref());
    let gather_range = content.economy.gather_range;
    let deposit_range = content.economy.deposit_range;

    let dropoffs: Vec<(Entity, crate::sim::replay::SimOrderKey, Vec2, usize, Faction)> = buildings
        .iter()
        .map(|(e, id, batch, p, b, f)| {
            (e, crate::sim::replay::sim_order_key(id, batch, e), p.0, b.def, *f)
        })
        .collect();

    // Stable processing order: prefers (SimBatch, SimId), falling back to
    // entity bits for isolated tests without `identify` (F-100 S6).
    let mut acting: Vec<(Entity, crate::sim::replay::SimOrderKey)> = workers
        .iter()
        .map(|(e, id, batch, ..)| (e, crate::sim::replay::sim_order_key(id, batch, e)))
        .collect();
    acting.sort_unstable_by_key(|(_, k)| *k);

    for (entity, _) in acting {
        let Ok((_, _, _, pos, def_idx, faction, target, carrying, mut phase)) =
            workers.get_mut(entity)
        else {
            continue;
        };
        // A job the economy will not service is a job the economy must **clear**.
        // `GatherTarget`/`GatherPhase` assert "the economy owns this unit", and
        // other systems act on that claim — combat refuses to auto-engage a unit
        // that carries them — so they are maintained by the economy alone and
        // never left stale. An entity that cannot gather (no definition, or one
        // with `gathers: false`) is released here rather than skipped past;
        // skipping is what let a soldier keep a marker it could never act on.
        let Some(def) = defs.roster_unit(*faction, def_idx.0).filter(|d| d.gathers) else {
            release_gather_job(&mut commands.entity(entity));
            continue;
        };
        // A real gatherer that somehow lacks its hands gets them from the
        // economy, not from whoever handed out the job.
        let Some(mut carrying) = carrying else {
            commands.entity(entity).insert(Carrying(0));
            continue;
        };
        let (pos, faction, node_entity) = (pos.0, *faction, target.0);

        // The assigned deposit may have been consumed/despawned: drop the job.
        let node_pos = match nodes.get(node_entity) {
            Ok((p, _)) => Some(p.0),
            Err(_) => None,
        };

        match *phase {
            GatherPhase::ToNode => {
                let Some(node_pos) = node_pos else {
                    release_gather_job(&mut commands.entity(entity));
                    continue;
                };
                if pos.distance(node_pos) <= gather_range {
                    *phase = GatherPhase::Harvesting {
                        ticks_left: def.mvp_gather_ticks,
                    };
                    commands.entity(entity).remove::<MoveTarget>();
                } else {
                    commands.entity(entity).insert(MoveTarget(node_pos));
                }
            }

            GatherPhase::Harvesting { ticks_left } => {
                // Harvest lands on the `mvp_gather_ticks`-th tick of mining, so
                // the RON number is exactly how long a load takes.
                if ticks_left > 1 {
                    *phase = GatherPhase::Harvesting {
                        ticks_left: ticks_left - 1,
                    };
                    continue;
                }
                // Move Alloy out of the deposit into the worker's hands — the
                // same number leaves the node as enters `Carrying`.
                let room = def.mvp_carry_capacity.saturating_sub(carrying.0);
                let taken = match nodes.get_mut(node_entity) {
                    Ok((_, mut node)) => {
                        let taken = room.min(node.amount);
                        node.amount -= taken;
                        taken
                    }
                    Err(_) => 0,
                };
                carrying.0 += taken;

                if carrying.0 > 0 {
                    *phase = GatherPhase::ToDropoff;
                } else {
                    // Nothing left here and nothing in hand: the job is over.
                    release_gather_job(&mut commands.entity(entity));
                }
            }

            GatherPhase::ToDropoff => {
                let Some(drop_pos) = nearest_dropoff(&content, faction, pos, &dropoffs) else {
                    continue; // No drop-off yet — hold the load (still conserved).
                };
                if pos.distance(drop_pos) <= deposit_range {
                    // Only what the stockpile accepts leaves the worker's hands.
                    let accepted = stock.add(faction, carrying.0);
                    carrying.0 -= accepted;
                    if let Some(three) = three.as_deref_mut() {
                        let milli = defs.yield_milli(faction, def_idx.0);
                        let bonus = three.yield_bonus(faction, accepted, milli);
                        // A full stockpile simply refuses the bonus.
                        let _ = stock.add(faction, bonus);
                    }
                    if carrying.0 > 0 {
                        // A full stockpile took only part of the load; the rest
                        // stays in hand and the worker waits here with it.
                        commands.entity(entity).remove::<MoveTarget>();
                        continue;
                    }
                    match node_pos {
                        Some(_) => *phase = GatherPhase::ToNode,
                        None => {
                            release_gather_job(&mut commands.entity(entity));
                        }
                    }
                    commands.entity(entity).remove::<MoveTarget>();
                } else {
                    commands.entity(entity).insert(MoveTarget(drop_pos));
                }
            }
        }
    }
}

// ---- spending: placement and production ------------------------------------

/// Apply a "place this building" order. The Alloy is charged in exactly one
/// place ([`Stockpiles::try_spend`], all-or-nothing) and only then is the
/// building spawned, so a rejected order costs nothing and an accepted one is
/// never charged twice.
pub fn place_building(
    content: &Content,
    stock: &mut Stockpiles,
    commands: &mut Commands,
    faction: Faction,
    building: usize,
    pos: Vec2,
) -> bool {
    place_building_with(Defs::plain(content), stock, commands, faction, building, pos)
}

/// [`place_building`] at the price and HP pool of `faction`'s own
/// definitions (C2: its nation's traits, when it has one).
pub fn place_building_with(
    defs: Defs,
    stock: &mut Stockpiles,
    commands: &mut Commands,
    faction: Faction,
    building: usize,
    pos: Vec2,
) -> bool {
    place_building_slotted(defs, stock, commands, faction, building, pos, None)
}

/// Internal variant that attaches a deterministic [`SpawnSlot`](crate::sim::replay::SpawnSlot)
/// so `identify` ignores ECS entity-slot recycling (`F-100 S6`).
pub(crate) fn place_building_slotted(
    defs: Defs,
    stock: &mut Stockpiles,
    commands: &mut Commands,
    faction: Faction,
    building: usize,
    pos: Vec2,
    slot: Option<crate::sim::replay::SpawnSlot>,
) -> bool {
    let Some(def) = defs.building(faction, building) else {
        return false;
    };
    if !stock.try_spend(faction, def.alloy_cost) {
        return false;
    }
    let mut spawned = commands.spawn((
        Position(pos),
        Building { def: building },
        faction,
        ProductionQueue::default(),
        // Buildings are killable (M4c): a building enters the world with the HP
        // pool its `mvp_defense` buys, exactly as a unit does.
        defs.building_health(faction, building),
    ));
    if let Some(slot) = slot {
        spawned.insert(slot);
    }
    true
}

/// Apply a "train this unit here" order: charge once, then enqueue. Rejected
/// (unknown ids, a building that doesn't produce the unit, or not enough Alloy)
/// ⇒ nothing spent and nothing queued.
pub fn enqueue_unit(
    content: &Content,
    stock: &mut Stockpiles,
    building_def: usize,
    faction: Faction,
    queue: &mut ProductionQueue,
    unit: usize,
) -> bool {
    enqueue_unit_with(Defs::plain(content), stock, building_def, faction, queue, unit)
}

/// [`enqueue_unit`] at the price and training time of `faction`'s own
/// definitions (C2), in the bank the match's economy prices it in (C3). What
/// a building can train is the content's, never a trait's.
pub fn enqueue_unit_with(
    defs: Defs,
    stock: &mut Stockpiles,
    building_def: usize,
    faction: Faction,
    queue: &mut ProductionQueue,
    unit: usize,
) -> bool {
    let (Some(def), Some((bank, price))) =
        (defs.roster_unit(faction, unit), defs.unit_price(faction, unit))
    else {
        return false;
    };
    if !defs.content.produces(building_def, unit) {
        return false;
    }
    // Alloy-only: `mvp_alloy_cost` in Alloy. Three-resource (C3): the brief
    // `cost`, in its own resource's bank. Either way, all or nothing.
    if !stock.try_spend_in(faction, bank, price) {
        return false;
    }
    queue.items.push_back(QueuedUnit {
        unit,
        ticks_left: def.mvp_train_ticks,
    });
    true
}

/// Advance each building's production queue by one tick and spawn the head item
/// when its timer runs out. **Never charges Alloy** — the cost was taken when
/// the item was enqueued, so a unit is paid for exactly once.
#[allow(clippy::type_complexity)]
pub fn production(
    content: Res<Content>,
    // The match's nations (C2): a unit enters with its side's HP pool.
    nations: Option<Res<NationRules>>,
    mut produced: ResMut<Produced>,
    mut buildings: Query<(
        Entity,
        Option<&crate::sim::replay::SimId>,
        Option<&crate::sim::replay::SimBatch>,
        &Position,
        &Faction,
        &mut ProductionQueue,
    )>,
    mut commands: Commands,
) {
    // Stable order (prefers (SimBatch, SimId) over raw entity bits, F-100 S6)
    // so spawn order never depends on archetype layout or client entity recycling.
    let mut ordered: Vec<(Entity, crate::sim::replay::SimOrderKey)> = buildings
        .iter()
        .map(|(e, id, batch, ..)| (e, crate::sim::replay::sim_order_key(id, batch, e)))
        .collect();
    ordered.sort_unstable_by_key(|(_, k)| *k);

    let mut spawn_seq: u64 = 0;
    for (entity, _) in ordered {
        let Ok((_, _, _, pos, faction, mut queue)) = buildings.get_mut(entity) else {
            continue;
        };
        let (pos, faction) = (pos.0, *faction);
        let Some(head) = queue.items.front_mut() else {
            continue;
        };
        if head.ticks_left > 0 {
            head.ticks_left -= 1;
            continue;
        }
        let done = queue.items.pop_front().expect("head exists");
        let Some(def) = content.units.get(done.unit) else {
            continue;
        };
        let spawn_pos = pos + rally_offset(&content, done.unit);
        // The sim writes the whole unit — including its `UnitKind`, which comes
        // from `units.ron`. The render layer only attaches a sprite to it.
        let mut spawned = commands.spawn((
            Position(spawn_pos),
            UnitDefIdx(done.unit),
            def.mvp_kind,
            faction,
            // Every unit enters the world killable, with the HP pool its
            // `defense` stat buys (M4b).
            Defs::new(&content, nations.as_deref()).unit_health(faction, done.unit),
            crate::sim::replay::SpawnSlot {
                stage: 1,
                seq: spawn_seq,
            },
        ));
        spawn_seq += 1;
        if def.gathers {
            spawned.insert(Carrying(0));
        }
        // Counted here and nowhere else: the unit exists as of this tick
        // (F-022). Inside the same stable, entity-ordered loop that spawns it,
        // so the count is as deterministic as the spawn.
        produced.record(faction, done.unit);
    }
}

/// Where a finished unit appears relative to its producer: just outside the
/// drop-off radius, on a fixed spoke chosen from the unit's definition index —
/// deterministic, with no RNG and no clock.
fn rally_offset(content: &Content, unit: usize) -> Vec2 {
    let spokes = content.units.len().max(1);
    let angle = std::f32::consts::TAU * (unit % spokes) as f32 / spokes as f32;
    Vec2::new(angle.cos(), angle.sin()) * (content.economy.deposit_range + 1.0)
}
