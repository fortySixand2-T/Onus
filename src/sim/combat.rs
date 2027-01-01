//! Combat (M4b): health, attacks, engagement and death. **Render-free** — ECS +
//! math + [`Content`] only.
//!
//! ## The 4-stat model (all four are RON data, none are Rust constants)
//! - **Offense** → damage per hit (`offense * combat.damage_per_offense`)
//! - **Armor** → *flat* mitigation per hit (`armor * combat.mitigation_per_armor`)
//! - **Defense** → the HP pool (`defense * combat.hp_per_defense`)
//! - **Speed** → movement (`speed * combat.speed_per_point`, used by
//!   [`crate::sim::movement`])
//!
//! plus the per-unit engagement numbers `mvp_attack_range` (reach) and
//! `mvp_attack_ticks` (cadence — **ticks**, never seconds).
//!
//! ## Nemesis
//! If `attacker.nemesis == defender.id`, damage is multiplied by
//! `nemesis_bonus.damage_mult` and armor is skipped. The multiplier is applied
//! as an **integer per-mille** (`floor(base * 1300 / 1000)`): the float from the
//! RON is converted once at [`NemesisBonus::mult_milli`], so no float ever
//! enters per-hit damage and the number is identical on every machine.
//!
//! ## Determinism and order-independence
//! One tick of combat is computed from a **snapshot taken at the start of the
//! tick**: who is alive, where they stand, and how much HP they have. Every
//! attacker resolves against that snapshot, damage accumulates into a local
//! ledger, and only then is HP written back and the dead despawned. So:
//! - the order attackers are processed in cannot change the outcome (they are
//!   still processed in ascending `Entity::to_bits()` for stable *commands*);
//! - two units that kill each other on one tick both die — a unit that was
//!   alive at the start of the tick always gets its blow in;
//! - each death is applied exactly once, in a single pass over unique entities,
//!   so there is no double-despawn and no double kill credit.
//!
//! HP uses `saturating_sub`. Unlike the M4a stockpile (F-005), HP is **not** a
//! conserved resource being moved from one ledger to another — it is a pool with
//! a floor at zero, and "overkill" damage has nowhere to go by design. Clamping
//! is the semantics, not a dropped quantity.

use bevy::ecs::prelude::*;
use bevy::math::Vec2;

use crate::sim::content::{Content, NemesisBonus};
use crate::sim::economy::{Building, UnitDefIdx};
use crate::sim::pathfind::{astar, TileGrid};
use crate::sim::spatial::{Faction, SpatialGrid, Unit};
use crate::sim::{AttackMoveDest, GatherTarget, MoveTarget, Position, STOP_EPS};

// ---- components ------------------------------------------------------------

/// A unit's HP pool. `max` comes from `defense * combat.hp_per_defense`.
#[derive(Component, Clone, Copy, Debug, PartialEq, Eq)]
pub struct Health {
    pub current: u32,
    pub max: u32,
}

impl Health {
    /// A full pool for the unit definition at `unit` (index into
    /// [`Content::units`]). Defense is the HP pool — the mapping lives in the
    /// RON's `mvp_combat.hp_per_defense`.
    pub fn from_def(content: &Content, unit: usize) -> Self {
        let max = content
            .unit_def(unit)
            // Saturating like every other derived stat: `Content::validate`
            // proves this product fits u32 for *loaded* content, so the clamp
            // only ever bites on a `Content` assembled in memory.
            .map(|u| u.defense.saturating_mul(content.combat.hp_per_defense))
            .unwrap_or(0);
        Self { current: max, max }
    }
}

impl Health {
    /// A full pool for the *building* definition at `def` (index into
    /// [`Content::buildings`]). Same rule as units — Defense is the pool — with
    /// the buildings' own scale factor from the RON.
    pub fn from_building_def(content: &Content, def: usize) -> Self {
        let max = content
            .buildings
            .get(def)
            // Saturating for the same reason as the unit pool: `validate` proves
            // the product fits u32 for loaded content, so this only bites on a
            // `Content` assembled in memory.
            .map(|b| b.mvp_defense.saturating_mul(content.combat.building_hp_per_defense))
            .unwrap_or(0);
        Self { current: max, max }
    }
}

/// Ticks remaining before this unit may hit again. Counted down one per sim
/// tick — a cadence in ticks, never a wall-clock timer. A unit without the
/// component is ready to fire.
#[derive(Component, Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct AttackCooldown(pub u32);

/// The enemy this unit is currently engaging (sim state, so the engagement is
/// inspectable and replayable rather than recomputed by the renderer).
#[derive(Component, Clone, Copy, Debug, PartialEq, Eq)]
pub struct Target(pub Entity);

/// Marks a [`MoveTarget`] that *combat* set while chasing.
///
/// The marker is what keeps auto-engagement from overriding the commander:
/// combat only ever re-aims or cancels a move that carries `Engaging`, and
/// [`crate::sim::apply_commands`] **removes** `Engaging` when an explicit
/// `MoveTo`/`Gather` order arrives. So an order always wins — including on the
/// tick it is issued, since orders are applied before the combat pass — and a
/// unit is auto-chased only while it has no orders of its own.
///
/// **The one exception is an attack-move** ([`crate::sim::Order::AttackMove`],
/// B4, F-048), which is the commander *asking* for the chase: a unit carrying
/// [`AttackMoveDest`] engages on the way like an idle unit, and when the
/// fight ends combat sends it back on its march to that same destination.
#[derive(Component, Clone, Copy, Debug, PartialEq, Eq)]
pub struct Engaging;

// ---- kill ledger -----------------------------------------------------------

/// Units lost per faction. A fixed-size array (not a map) so iteration order can
/// never influence a sim outcome. Incremented in exactly one place — the single
/// death pass of [`combat`] — which is what makes "despawns exactly once" and
/// "no double kill credit" the same statement.
#[derive(Resource, Debug, Default, Clone, Copy, PartialEq, Eq)]
pub struct Casualties {
    lost: [u32; 2],
}

fn faction_slot(f: Faction) -> usize {
    match f {
        Faction::A => 0,
        Faction::B => 1,
    }
}

impl Casualties {
    pub fn lost(&self, f: Faction) -> u32 {
        self.lost[faction_slot(f)]
    }

    pub fn total(&self) -> u32 {
        self.lost[0] + self.lost[1]
    }

    fn record(&mut self, f: Faction) {
        self.lost[faction_slot(f)] += 1;
    }
}

// ---- the damage formula ----------------------------------------------------

/// Damage one hit from unit definition `attacker` deals to unit definition
/// `defender` — the whole 4-stat + nemesis rule, in integer arithmetic:
///
/// - base = `offense * damage_per_offense`
/// - nemesis (`attacker.nemesis == defender.id`): `base * mult_milli / 1000`,
///   truncated (both operands are non-negative, so truncation is a floor), and
///   armor is skipped when `nemesis_bonus.ignore_armor`;
/// - otherwise: `base - defender.armor * mitigation_per_armor`, floored at 0
///   (armor can fully absorb a hit; it can never heal).
///
/// Pure and total — no clock, no RNG, no allocation. The sim and the tests read
/// the same function, and it is the only place damage is decided.
pub fn damage_per_hit(content: &Content, attacker: usize, defender: usize) -> u32 {
    damage_per_hit_with(content, attacker, defender, StatBonus::NONE, StatBonus::NONE)
}

/// Stat bonuses a unit carries on this tick — a campaign battle's auras (C1,
/// [`crate::sim::battle::AuraField`]). In design points (offense, defense,
/// armor, speed), HP per heal (`regen`) and a per-mille attack-interval
/// factor. [`StatBonus::NONE`] changes nothing, and every `_with` function
/// below given it is **exactly** its plain counterpart.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct StatBonus {
    pub offense: u32,
    pub defense: u32,
    pub armor: u32,
    pub speed: u32,
    pub regen: u32,
    /// Attack interval × `attack_milli / 1000` (1000: unchanged).
    pub attack_milli: u32,
}

impl StatBonus {
    pub const NONE: StatBonus = StatBonus {
        offense: 0,
        defense: 0,
        armor: 0,
        speed: 0,
        regen: 0,
        attack_milli: 1000,
    };
}

impl Default for StatBonus {
    fn default() -> Self {
        Self::NONE
    }
}

/// [`damage_per_hit`] with the attacker's and defender's [`StatBonus`]es:
/// the attacker hits with `offense + bonus`, the defender mitigates with
/// `armor + bonus`, and a Defense bonus then scales what gets through by
/// `defense / (defense + bonus)` (floored; the HP pool never changes). The
/// nemesis multiplier and its armor rule are applied exactly as without
/// bonuses — an aura never touches the hard counters.
pub fn damage_per_hit_with(
    content: &Content,
    attacker: usize,
    defender: usize,
    atk: StatBonus,
    dfn: StatBonus,
) -> u32 {
    let (Some(a), Some(d)) = (content.unit_def(attacker), content.unit_def(defender)) else {
        return 0;
    };
    damage_between(content, a, d, atk, dfn)
}

/// [`damage_per_hit_with`] on the definitions themselves — what a match with
/// nations (C2) calls, with each side's traited definition. Given the
/// content's own definitions it **is** `damage_per_hit_with`.
pub fn damage_between(
    content: &Content,
    a: &crate::sim::content::UnitDef,
    d: &crate::sim::content::UnitDef,
    atk: StatBonus,
    dfn: StatBonus,
) -> u32 {
    let base = a
        .offense
        .saturating_add(atk.offense)
        .saturating_mul(content.combat.damage_per_offense);
    let mitigation = d
        .armor
        .saturating_add(dfn.armor)
        .saturating_mul(content.combat.mitigation_per_armor);
    let dealt = unbuffed_rule(content, a, d, base, mitigation);
    if dfn.defense == 0 {
        return dealt;
    }
    // u64 so the product cannot wrap; `d.defense >= 1` is a load invariant.
    let num = d.defense as u64;
    let den = num + dfn.defense as u64;
    (dealt as u64 * num / den) as u32
}

/// The 4-stat + nemesis rule on an already-computed `base` and `mitigation`.
fn unbuffed_rule(
    content: &Content,
    a: &crate::sim::content::UnitDef,
    d: &crate::sim::content::UnitDef,
    base: u32,
    mitigation: u32,
) -> u32 {
    let is_nemesis = a.nemesis.as_deref() == Some(d.id.as_str());
    if is_nemesis {
        let bonus = content.nemesis_bonus;
        // Integer per-mille: widened to u64 so the multiply cannot wrap, then
        // divided back down. No float touches this arithmetic. The narrowing
        // back to u32 **saturates** — a truncating `as u32` would turn a bonus
        // into a penalty at large offense, which is the F-005 mistake (silent
        // arithmetic mangling a quantity) in a new place. `Content::validate`
        // also bounds the stats so shipped data can never reach the ceiling;
        // the saturation is the backstop for anything built in memory.
        let boosted = (base as u64 * bonus.mult_milli() as u64 / NemesisBonus::MULT_SCALE as u64)
            .min(u32::MAX as u64) as u32;
        if bonus.ignore_armor {
            boosted
        } else {
            boosted.saturating_sub(mitigation)
        }
    } else {
        base.saturating_sub(mitigation)
    }
}

/// Damage one hit from unit definition `attacker` deals to the *building*
/// definition `defender`: the same integer rule as unit-vs-unit, minus the
/// nemesis clause (a nemesis names a unit id, and a building is not a unit).
pub fn damage_per_hit_to_building(content: &Content, attacker: usize, defender: usize) -> u32 {
    damage_per_hit_to_building_with(content, attacker, defender, StatBonus::NONE)
}

/// [`damage_per_hit_to_building`] with the attacker's [`StatBonus`] (offense).
pub fn damage_per_hit_to_building_with(
    content: &Content,
    attacker: usize,
    defender: usize,
    atk: StatBonus,
) -> u32 {
    let (Some(a), Some(d)) = (content.unit_def(attacker), content.buildings.get(defender)) else {
        return 0;
    };
    damage_to_building_between(content, a, d, atk)
}

/// [`damage_per_hit_to_building_with`] on the definitions themselves (C2).
pub fn damage_to_building_between(
    content: &Content,
    a: &crate::sim::content::UnitDef,
    d: &crate::sim::content::BuildingDef,
    atk: StatBonus,
) -> u32 {
    let base = a
        .offense
        .saturating_add(atk.offense)
        .saturating_mul(content.combat.damage_per_offense);
    let mitigation = d.mvp_armor.saturating_mul(content.combat.mitigation_per_armor);
    base.saturating_sub(mitigation)
}

/// Movement speed of a unit definition in world units per second — Speed is
/// per-unit RON data (`speed * combat.speed_per_point`), which is what retires
/// the old global `sim::SPEED` constant.
pub fn move_speed(content: &Content, unit: usize) -> f32 {
    move_speed_with(content, unit, StatBonus::NONE)
}

/// [`move_speed`] with a [`StatBonus`] (`speed` design points).
pub fn move_speed_with(content: &Content, unit: usize, bonus: StatBonus) -> f32 {
    content
        .unit_def(unit)
        .map(|u| speed_of(content, u, bonus))
        .unwrap_or(0.0)
}

/// [`move_speed_with`] on the definition itself (C2).
pub fn speed_of(content: &Content, u: &crate::sim::content::UnitDef, bonus: StatBonus) -> f32 {
    u.speed.saturating_add(bonus.speed) as f32 * content.combat.speed_per_point
}

/// A unit's attack interval in ticks under a [`StatBonus`]: `ticks ×
/// attack_milli / 1000`, floored, never below 1. Unchanged at 1000.
pub fn attack_ticks_with(ticks: u32, bonus: StatBonus) -> u32 {
    if bonus.attack_milli == StatBonus::NONE.attack_milli {
        return ticks;
    }
    ((ticks as u64 * bonus.attack_milli as u64 / 1000) as u32).max(1)
}

// ---- M3 pathing for the approach -------------------------------------------

/// Whether the straight line `from → to` stays on walkable cells. Sampled at
/// half-cell steps, so no blocked cell on the segment can be skipped over.
fn segment_is_clear(grid: &TileGrid, from: Vec2, to: Vec2) -> bool {
    let d = to - from;
    let len = d.length();
    if len <= f32::EPSILON {
        return grid.is_walkable(grid.cell_at(from));
    }
    let steps = (len / (grid.cell_size * 0.5)).ceil() as u32;
    for s in 0..=steps {
        let p = from + d * (s as f32 / steps as f32);
        if !grid.is_walkable(grid.cell_at(p)) {
            return false;
        }
    }
    true
}

/// Where an attacker should head next to reach `to`. With no tile grid (or a
/// clear line of travel) that is simply `to`; otherwise it is the next waypoint
/// of the M3 A* path — so a unit walks *around* obstacles instead of through
/// them, recomputed each tick because the target moves.
pub fn approach_waypoint(grid: Option<&TileGrid>, from: Vec2, to: Vec2) -> Vec2 {
    let Some(grid) = grid else {
        return to;
    };
    if segment_is_clear(grid, from, to) {
        return to;
    }
    let (start, goal) = (grid.cell_at(from), grid.cell_at(to));
    match astar(grid, start, goal) {
        // path[0] is the cell we stand in; steer to the centre of the next one.
        Some(path) if path.len() >= 2 => grid.cell_center(path[1]),
        _ => to,
    }
}

// ---- the combat system -----------------------------------------------------

/// What a snapshot row *is*: a unit of the roster, or a building. Buildings
/// take part in combat as **targets only** — they are killable (M4c's win
/// condition is a dead HQ) but they never attack, and they are never on a
/// gather job.
#[derive(Clone, Copy, PartialEq, Eq)]
enum RowKind {
    /// Index into [`Content::units`].
    Unit(usize),
    /// Index into [`Content::buildings`].
    Building(usize),
}

/// One unit as this tick's snapshot sees it.
struct Row {
    entity: Entity,
    order_key: crate::sim::replay::SimOrderKey,
    pos: Vec2,
    kind: RowKind,
    faction: Faction,
    hp: u32,
    max_hp: u32,
    has_health: bool,
    cooldown: u32,
    engaging: bool,
    has_move_target: bool,
    /// Under an attack-move: the destination it marches back to (B4, F-048).
    attack_move: Option<Vec2>,
    /// Explicit focus-fire target commanded by `Order::AttackTarget` (G1).
    focus_target: Option<Entity>,
    /// An **armed** unit, as attack-move's target priority reads it: a unit
    /// whose definition has `offense > 0`. Buildings and workers are not.
    armed_target: bool,
    /// On a gather job: the economy owns this unit's movement until the
    /// commander says otherwise.
    gathering: bool,
}

/// Resolve one tick of combat: pick targets with the M2 spatial index, close
/// with M3 pathing, hit whatever is in reach, then apply damage and deaths.
///
/// See the module docs for why this is snapshot-based (order-independence,
/// mutual kills, exactly-once death).
#[allow(clippy::type_complexity)]
pub fn combat(
    content: Res<Content>,
    tiles: Option<Res<TileGrid>>,
    mut casualties: ResMut<Casualties>,
    // A campaign battle's auras (C1) — absent in a skirmish, where every
    // lookup below is `StatBonus::NONE` and the arithmetic is the plain rule.
    auras: Option<Res<crate::sim::battle::AuraField>>,
    // The match's nations (C2) — absent with none, where every lookup through
    // `defs` is the plain content lookup.
    nations: Option<Res<crate::sim::nation::NationRules>>,
    mut units: Query<(
        Entity,
        Option<&crate::sim::replay::SimId>,
        Option<&crate::sim::replay::SimBatch>,
        &Position,
        Option<&UnitDefIdx>,
        Option<&Building>,
        &Faction,
        Option<&mut Health>,
        Option<&AttackCooldown>,
        Option<&Engaging>,
        Option<&MoveTarget>,
        Option<&GatherTarget>,
        Option<&AttackMoveDest>,
        Option<&crate::sim::FocusTarget>,
    )>,
    mut commands: Commands,
) {
    let defs = crate::sim::nation::Defs::new(&content, nations.as_deref());
    // ---- snapshot (stable order: prefers (SimBatch, SimId), F-100 S6) -------
    // `iter()` on a mutable query yields read-only items — the snapshot is taken
    // before anything is written, which is the whole point (see module docs).
    let mut rows: Vec<Row> = units
        .iter()
        .filter_map(
            |(entity, id, batch, pos, def, building, faction, health, cd, engaging, mt, gather, am, ft)| {
                // A unit if it has a definition, else a building if it is one;
                // anything that is neither takes no part in combat at all.
                let (kind, full) = match (def, building) {
                    (Some(d), _) => (RowKind::Unit(d.0), defs.unit_health(*faction, d.0)),
                    (None, Some(b)) => (
                        RowKind::Building(b.def),
                        defs.building_health(*faction, b.def),
                    ),
                    (None, None) => return None,
                };
                Some(Row {
                    entity,
                    order_key: crate::sim::replay::sim_order_key(id, batch, entity),
                    pos: pos.0,
                    kind,
                    faction: *faction,
                    // A unit that somehow reached the field without an HP pool is
                    // given its full one from the RON rather than being invulnerable.
                    hp: health.map(|h| h.current).unwrap_or(full.max),
                    max_hp: health.map(|h| h.max).unwrap_or(full.max),
                    has_health: health.is_some(),
                    cooldown: cd.map(|c| c.0).unwrap_or(0),
                    engaging: engaging.is_some(),
                    has_move_target: mt.is_some(),
                    attack_move: am.map(|d| d.0),
                    focus_target: ft.map(|t| t.0),
                    armed_target: match kind {
                        RowKind::Unit(u) => defs.unit(*faction, u).is_some_and(|d| d.offense > 0),
                        RowKind::Building(_) => false,
                    },
                    gathering: gather.is_some(),
                })
            },
        )
        .collect();
    rows.sort_unstable_by_key(|r| r.order_key);
    if rows.is_empty() {
        return;
    }
    let index_by_entity: std::collections::BTreeMap<Entity, usize> = rows
        .iter()
        .enumerate()
        .map(|(i, r)| (r.entity, i))
        .collect();

    // ---- M2: nearest enemy, from the same snapshot --------------------------
    let layout: Vec<Unit> = rows
        .iter()
        .map(|r| Unit {
            pos: r.pos,
            faction: r.faction,
        })
        .collect();
    let engage_range = content.combat.engage_range;
    let pursue_range = content.combat.pursue_range;
    let attack_move_range = content.combat.attack_move_range;
    let grid = SpatialGrid::build(&layout, engage_range.max(1.0));

    // ---- resolve every attacker against the snapshot ------------------------
    let mut damage: Vec<u32> = vec![0; rows.len()];
    // Who each unit engaged, as a snapshot row index. The `Target` component is
    // written only after the death pass, so it can never end a tick pointing at
    // an entity that died on that tick.
    let mut chosen: Vec<Option<usize>> = vec![None; rows.len()];
    for i in 0..rows.len() {
        let row = &rows[i];
        // Buildings are targets, never attackers: they have no offense, no
        // cadence and no reach, so the whole attacker branch simply skips them.
        let RowKind::Unit(unit_def) = row.kind else {
            continue;
        };
        let Some(def) = defs.unit(row.faction, unit_def) else {
            continue;
        };
        let next_cd = row.cooldown.saturating_sub(1);
        // A unit on a gather job never auto-engages. Today's Worker is also
        // unarmed (`offense: 0`), but that is a roster value, not a rule: a
        // mid-harvest gatherer stands still, so without this it would look
        // "idle" (no `MoveTarget`) and the chase branch below would hijack the
        // economy's job the moment any gatherer were given offense. The rule is
        // the guard; the stat is a coincidence.
        let armed = def.offense > 0 && def.mvp_attack_range > 0.0 && !row.gathering;

        // Acquire inside `engage_range` (an attack-mover: inside its own
        // `attack_move_range`, B4 F-048); once chasing, hold on out to the
        // `pursue_range` leash so a detour around a wall does not drop the
        // target (which would leave the unit oscillating at the obstacle).
        let reach = if row.engaging {
            pursue_range
        } else if row.attack_move.is_some() {
            attack_move_range
        } else {
            engage_range
        };
        // Non-combatants (the Worker) never engage: no target, no chase.
        //
        // Everyone else takes the nearest enemy in reach — except an
        // attack-mover (B4, F-048), which takes the nearest **armed** enemy in
        // reach first and falls back to the nearest of anything (a worker, a
        // building) only when no armed unit is in reach. Both answers come from
        // the same snapshot grid with the same tie-break (smallest row index,
        // i.e. ascending entity bits), so no new order enters the outcome.
        let focused = if armed {
            row.focus_target.and_then(|ft| {
                let hit = index_by_entity
                    .get(&ft)
                    .copied()
                    .filter(|&j| rows[j].faction != row.faction);
                if hit.is_none() {
                    commands.entity(row.entity).remove::<crate::sim::FocusTarget>();
                }
                hit
            })
        } else {
            if row.focus_target.is_some() {
                commands.entity(row.entity).remove::<crate::sim::FocusTarget>();
            }
            None
        };
        let engaged = if !armed {
            None
        } else if focused.is_some() {
            focused
        } else if row.attack_move.is_some() {
            grid.nearest_enemy_within(&layout, i, reach, |j| rows[j].armed_target)
                .or_else(|| {
                    grid.nearest_enemy(&layout, i)
                        .filter(|&j| row.pos.distance(rows[j].pos) <= reach)
                })
        } else {
            grid.nearest_enemy(&layout, i)
                .filter(|&j| row.pos.distance(rows[j].pos) <= reach)
        };
        let Some(j) = engaged else {
            if row.cooldown != next_cd {
                commands.entity(row.entity).insert(AttackCooldown(next_cd));
            }
            let mut e = commands.entity(row.entity);
            match row.attack_move {
                // Nothing left to chase: drop the order combat itself issued.
                None => {
                    if row.engaging {
                        e.remove::<MoveTarget>().remove::<Engaging>();
                    }
                }
                // An attack-mover with nothing to fight resumes its march to
                // the same destination — after a chase, or after standing to
                // fight — and its order is complete once it stands there.
                Some(dest) => {
                    if row.engaging {
                        e.insert(MoveTarget(dest)).remove::<Engaging>();
                    } else if !row.has_move_target {
                        if row.pos.distance(dest) <= STOP_EPS {
                            e.remove::<AttackMoveDest>();
                        } else {
                            e.insert(MoveTarget(dest));
                        }
                    }
                }
            }
            continue;
        };

        chosen[i] = Some(j);
        let mut e = commands.entity(row.entity);

        let mut cooldown = next_cd;
        if row.pos.distance(rows[j].pos) <= def.mvp_attack_range {
            if row.engaging || (row.attack_move.is_some() && row.has_move_target) {
                // In reach: stand and fight. This cancels only combat's own
                // order, or an attack-mover's march (whose destination is kept
                // in `AttackMoveDest`, to resume when the fight is over).
                e.remove::<MoveTarget>().remove::<Engaging>();
            }
            if cooldown == 0 {
                let bonus = |e: Entity| auras.as_ref().map_or(StatBonus::NONE, |a| a.get(e));
                let atk = bonus(row.entity);
                // Each side's own definitions (C2): the attacker's traited
                // offense, the defender's traited armor and defense.
                let prey_side = rows[j].faction;
                damage[j] += match rows[j].kind {
                    RowKind::Unit(prey) => defs.unit(prey_side, prey).map_or(0, |d| {
                        damage_between(&content, def, d, atk, bonus(rows[j].entity))
                    }),
                    RowKind::Building(b) => defs
                        .building(prey_side, b)
                        .map_or(0, |d| damage_to_building_between(&content, def, d, atk)),
                };
                cooldown = attack_ticks_with(def.mvp_attack_ticks, atk);
            }
        } else if row.engaging
            || !row.has_move_target
            || row.attack_move.is_some()
            || row.focus_target.is_some()
        {
            // Out of reach but worth chasing — and the commander has not said
            // otherwise. M3 picks the step so walls are walked around.
            let waypoint = approach_waypoint(tiles.as_deref(), row.pos, rows[j].pos);
            e.insert((MoveTarget(waypoint), Engaging));
        }
        e.insert(AttackCooldown(cooldown));
    }

    // ---- apply damage, then deaths: one pass, each entity exactly once ------
    let mut died: Vec<bool> = vec![false; rows.len()];
    for (i, row) in rows.iter().enumerate() {
        if damage[i] == 0 && row.has_health {
            continue;
        }
        // Saturating: HP is a pool with a floor at zero, not a moved quantity.
        let current = row.hp.saturating_sub(damage[i]);
        if current == 0 {
            commands.entity(row.entity).despawn();
            // `Casualties` counts *units* lost, which is what it has always
            // meant; a razed building is not a casualty, it is a lost position
            // (and the win condition reads the buildings themselves).
            if matches!(row.kind, RowKind::Unit(_)) {
                casualties.record(row.faction);
            }
            died[i] = true;
            continue;
        }
        if row.has_health {
            if let Ok((.., Some(mut h), _, _, _, _, _, _)) = units.get_mut(row.entity) {
                h.current = current;
            }
        } else {
            commands.entity(row.entity).insert(Health {
                current,
                max: row.max_hp,
            });
        }
    }

    // ---- publish the engagement, now that the dead are known ---------------
    // `Target` is sim state others read (M4c's AI, M5's state hash), so it must
    // be valid at the tick boundary: a unit that died this tick is not a target,
    // and a unit that died this tick holds no target.
    for (i, row) in rows.iter().enumerate() {
        if died[i] {
            continue;
        }
        match chosen[i] {
            Some(j) if !died[j] => {
                commands.entity(row.entity).insert(Target(rows[j].entity));
            }
            _ => {
                commands.entity(row.entity).remove::<Target>();
            }
        }
        if row
            .focus_target
            .and_then(|ft| index_by_entity.get(&ft).copied())
            .is_some_and(|j| died[j])
        {
            commands.entity(row.entity).remove::<crate::sim::FocusTarget>();
        }
    }
}

// L1 unit tests: the damage formula in isolation (the sim reads the same fn).
#[cfg(test)]
mod tests {
    use super::*;
    use std::path::PathBuf;

    fn content() -> Content {
        Content::load_from_dir(&PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("assets/data"))
            .expect("content loads")
    }

    /// The defending unit's armor, in damage points, written out from the
    /// content — the test side of the formula, kept apart from the fn under test.
    fn mitigation(c: &Content, d: usize) -> u32 {
        c.units[d].armor * c.combat.mitigation_per_armor
    }

    /// One hit's base damage before armor or nemesis, from the content.
    fn base(c: &Content, a: usize) -> u32 {
        c.units[a].offense * c.combat.damage_per_offense
    }

    fn is_nemesis(c: &Content, a: usize, d: usize) -> bool {
        c.units[a].nemesis.as_deref() == Some(c.units[d].id.as_str())
    }

    // F-044: every expectation below is the documented formula evaluated on the
    // *loaded* RON, so a balance change moves the expected number with it while
    // a change to the arithmetic (drop mitigation, misapply the nemesis, round
    // the multiplier differently) still fails here.

    #[test]
    fn damage_is_offense_minus_flat_armor() {
        let c = content();
        let (arclight, ravager) = (
            c.unit_index("arclight").unwrap(),
            c.unit_index("ravager").unwrap(),
        );
        assert!(!is_nemesis(&c, arclight, ravager), "a plain (non-nemesis) pair");
        // offense * damage_per_offense, minus armor * mitigation_per_armor.
        let expect = base(&c, arclight).saturating_sub(mitigation(&c, ravager));
        assert!(
            mitigation(&c, ravager) > 0 && expect > 0,
            "the case must exercise a partial mitigation"
        );
        assert_eq!(damage_per_hit(&c, arclight, ravager), expect);
    }

    #[test]
    fn armor_can_absorb_a_hit_but_never_heals() {
        let shipped = content();
        let (worker, bulwark) = (
            shipped.unit_index("worker").unwrap(),
            shipped.unit_index("bulwark").unwrap(),
        );
        // An armed Worker (the shipped one has offense 0, which would make the
        // floor vacuous) against a Bulwark whose armor out-mitigates the hit by
        // a clear margin, whatever the shipped stats are: the claim is the
        // floor at 0, not today's numbers.
        let mut c = shipped.clone();
        c.units[worker].offense = c.units[worker].offense.max(1);
        let per = c.combat.mitigation_per_armor.max(1);
        c.combat.mitigation_per_armor = per;
        c.units[bulwark].armor = base(&c, worker) / per + 2;
        assert!(!is_nemesis(&c, worker, bulwark));
        assert!(base(&c, worker) > 0, "the hit must be real for the floor to bite");
        assert!(mitigation(&c, bulwark) > base(&c, worker));
        assert_eq!(damage_per_hit(&c, worker, bulwark), 0);
        assert_eq!(damage_per_hit(&c, 999, bulwark), 0, "unknown ids are inert");
        assert_eq!(damage_per_hit(&shipped, 999, bulwark), 0);
    }

    #[test]
    fn nemesis_boosts_by_30_percent_and_skips_armor() {
        let c = content();
        let (bulwark, ravager, sentinel) = (
            c.unit_index("bulwark").unwrap(),
            c.unit_index("ravager").unwrap(),
            c.unit_index("sentinel").unwrap(),
        );
        // The pentagon (structure, not balance): Bulwark preys on the Ravager,
        // the Ravager preys on the Sentinel — not back on the Bulwark.
        assert!(is_nemesis(&c, bulwark, ravager));
        assert!(!is_nemesis(&c, bulwark, sentinel));
        assert!(!is_nemesis(&c, ravager, bulwark));
        let bonus = c.nemesis_bonus;
        assert!(bonus.ignore_armor, "the shipped rule skips armor");
        assert!(
            mitigation(&c, ravager) > 0,
            "the prey must have armor for skipping it to be observable"
        );
        // Nemesis: floor(base * mult_milli / 1000), the prey's armor ignored.
        let boosted = base(&c, bulwark) * bonus.mult_milli() / NemesisBonus::MULT_SCALE;
        assert_eq!(damage_per_hit(&c, bulwark, ravager), boosted);
        // Against anything else the plain armor math applies.
        assert_eq!(
            damage_per_hit(&c, bulwark, sentinel),
            base(&c, bulwark).saturating_sub(mitigation(&c, sentinel))
        );
        // The bonus is not symmetric: the prey gets nothing back.
        assert_eq!(
            damage_per_hit(&c, ravager, bulwark),
            base(&c, ravager).saturating_sub(mitigation(&c, bulwark)),
            "Ravager preys on the Sentinel, not the Bulwark"
        );
    }

    #[test]
    fn the_nemesis_multiplier_is_integer_per_mille() {
        let c = content();
        let m = c.nemesis_bonus.mult_milli();
        // round(damage_mult * 1000), computed in f64.
        assert_eq!(m, (c.nemesis_bonus.damage_mult as f64 * 1_000.0).round() as u32);
        // floor(base * mult / 1000) — stated here so a rounding change is a
        // test failure, not a silent balance shift. Driven through the real
        // fn on an in-memory copy whose Bulwark offense sets `base`.
        let (bulwark, ravager) = (
            c.unit_index("bulwark").unwrap(),
            c.unit_index("ravager").unwrap(),
        );
        let mut probe = c.clone();
        probe.combat.damage_per_offense = 1;
        probe.nemesis_bonus.ignore_armor = true;
        for b in [0u32, 1, 3, 7, 20, 45, 1_000] {
            probe.units[bulwark].offense = b;
            let expect = (b as u64 * m as u64 / 1_000) as u32;
            assert_eq!(damage_per_hit(&probe, bulwark, ravager), expect, "base {b}");
        }
    }

    #[test]
    fn health_pool_comes_from_defense() {
        let c = content();
        let bulwark = c.unit_index("bulwark").unwrap();
        let h = Health::from_def(&c, bulwark);
        let max = c.units[bulwark].defense * c.combat.hp_per_defense;
        assert!(max > 0);
        assert_eq!((h.current, h.max), (max, max)); // defense * hp_per_defense
    }

    #[test]
    fn focus_target_overrides_nearest_enemy_and_clears_on_kill() {
        use bevy::app::{App, Update};
        use bevy::time::{Fixed, Time};
        use bevy::MinimalPlugins;
        use crate::sim::economy::UnitDefIdx;
        use crate::sim::replay::identify;
        use crate::sim::{apply_commands, CommandQueue, Order, Position};

        let c = content();
        let sentinel = c.unit_index("sentinel").unwrap();
        let mut app = App::new();
        app.add_plugins(MinimalPlugins)
            .insert_resource(Time::<Fixed>::from_hz(60.0))
            .insert_resource(c.clone())
            .init_resource::<CommandQueue>()
            .init_resource::<crate::sim::RateReport>()
            .init_resource::<crate::sim::Stockpiles>()
            .init_resource::<Casualties>()
            .add_systems(Update, (identify, apply_commands, combat, crate::sim::movement).chain());

        let attacker = app
            .world_mut()
            .spawn((
                Position(Vec2::ZERO),
                UnitDefIdx(sentinel),
                Faction::A,
                Health::from_def(&c, sentinel),
            ))
            .id();
        let close_enemy = app
            .world_mut()
            .spawn((
                Position(Vec2::new(30.0, 0.0)),
                UnitDefIdx(sentinel),
                Faction::B,
                Health::from_def(&c, sentinel),
            ))
            .id();
        let far_enemy = app
            .world_mut()
            .spawn((
                Position(Vec2::new(50.0, 0.0)),
                UnitDefIdx(sentinel),
                Faction::B,
                Health { current: 1, max: 100 },
            ))
            .id();

        identify(app.world_mut());
        app.world_mut().resource_mut::<CommandQueue>().0.push_back(
            Order::AttackTarget {
                units: vec![attacker],
                target: far_enemy,
            }
            .issued_by(Faction::A),
        );
        app.update();

        assert!(app.world().get_entity(far_enemy).is_err(), "focus target should be killed");
        assert!(
            app.world().get::<crate::sim::FocusTarget>(attacker).is_none(),
            "FocusTarget must clear on the killing tick"
        );
        assert_eq!(
            app.world().get::<Health>(close_enemy).unwrap().current,
            app.world().get::<Health>(close_enemy).unwrap().max,
            "closer enemy must remain untouched while focusing far enemy"
        );

        let worker_idx = c.unit_index("worker").unwrap();
        let worker = app
            .world_mut()
            .spawn((
                Position(Vec2::new(-20.0, 0.0)),
                UnitDefIdx(worker_idx),
                Faction::A,
                Health::from_def(&c, worker_idx),
            ))
            .id();
        identify(app.world_mut());
        app.world_mut().resource_mut::<CommandQueue>().0.push_back(
            Order::AttackTarget {
                units: vec![worker],
                target: close_enemy,
            }
            .issued_by(Faction::A),
        );
        app.update();
        assert!(
            app.world().get::<crate::sim::FocusTarget>(worker).is_none(),
            "unarmed worker must not retain FocusTarget after a combat tick"
        );
    }

    #[test]
    fn stop_order_halts_movement_and_clears_focus_and_gather() {
        use bevy::app::{App, Update};
        use bevy::MinimalPlugins;
        use crate::sim::economy::{release_gather_job, GatherPhase};
        use crate::sim::{apply_commands, CommandQueue, FocusTarget, GatherTarget, MoveTarget, Order, Position};

        let c = content();
        let mut app = App::new();
        app.add_plugins(MinimalPlugins)
            .insert_resource(c)
            .init_resource::<CommandQueue>()
            .init_resource::<crate::sim::Stockpiles>()
            .add_systems(Update, (crate::sim::replay::identify, apply_commands).chain());

        let node = app
            .world_mut()
            .spawn((Position(Vec2::new(100.0, 0.0)), crate::sim::ResourceNode { amount: 50 }))
            .id();
        let enemy = app
            .world_mut()
            .spawn((Position(Vec2::new(200.0, 0.0)), Faction::B))
            .id();
        let unit = app
            .world_mut()
            .spawn((
                Position(Vec2::ZERO),
                Faction::A,
                MoveTarget(Vec2::new(50.0, 0.0)),
                FocusTarget(enemy),
                GatherTarget(node),
                GatherPhase::ToNode,
            ))
            .id();

        app.update();
        app.world_mut()
            .resource_mut::<CommandQueue>()
            .0
            .push_back(Order::Stop { units: vec![unit] }.issued_by(Faction::A));
        app.update();

        assert!(app.world().get::<MoveTarget>(unit).is_none());
        assert!(app.world().get::<FocusTarget>(unit).is_none());
        assert!(app.world().get::<GatherTarget>(unit).is_none());
        assert!(app.world().get::<GatherPhase>(unit).is_none());
        let _ = release_gather_job;
    }

    #[test]
    fn attack_target_and_stop_round_trip_through_replay_log() {
        use crate::sim::replay::{LoggedOrder, SimIds};
        use crate::sim::{Order, Position};

        let c = content();
        let mut world = World::new();
        let a = world.spawn(Position(Vec2::ZERO)).id();
        let b = world.spawn(Position(Vec2::new(10.0, 0.0))).id();
        crate::sim::replay::identify(&mut world);
        let ids = world.resource::<SimIds>();
        let id_of = |e| ids.id_of(e).unwrap();

        for orig in [
            Order::AttackTarget { units: vec![a], target: b },
            Order::Stop { units: vec![a] },
        ] {
            let logged = LoggedOrder::of(&orig, &c, id_of).expect("logged");
            let text = ron::to_string(&logged).expect("serialize");
            let decoded: LoggedOrder = ron::from_str(&text).expect("deserialize");
            assert_eq!(logged, decoded);
            let restored = decoded.to_order(ids, &c).expect("restore");
            match (orig, restored) {
                (Order::AttackTarget { units: u1, target: t1 }, Order::AttackTarget { units: u2, target: t2 }) => {
                    assert_eq!((u1, t1), (u2, t2));
                }
                (Order::Stop { units: u1 }, Order::Stop { units: u2 }) => assert_eq!(u1, u2),
                other => panic!("round-trip mismatch: {other:?}"),
            }
        }
    }
}
