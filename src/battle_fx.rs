//! G2 readability core: floating HP bars, 2× Nemesis counter bursts, craft
//! attack VFX, General aura rings, order confirmation decals, selected unit
//! order lines, and build/attack-move cursor ghosts.
//!
//! Client-only: spawns **zero ECS entities** (renders purely via `Gizmos` from
//! plain resources), so sim determinism and golden replays are untouched.

use std::collections::BTreeMap;

use bevy::prelude::*;

use crate::client::{team_accent_color, BUILDING_SIZE, CursorWorld, CommandMode, PLAYER_FACTION, Selected};
use crate::sim::battle::{AuraField, AuraRank, BattleState, General};
use crate::sim::combat::StatBonus;
use crate::sim::economy::{Building, Stockpiles, UnitDefIdx};
use crate::sim::nation::NationRules;
use crate::sim::replay::SimId;
use crate::sim::{
    AttackCooldown, AttackMoveDest, Content, Faction, FocusTarget, GatherTarget, Health,
    MatchState, MoveTarget, Position, Target,
};
use crate::unit_sprites::UnitArt;

// ---- resources & events ----------------------------------------------------

#[derive(Debug, Clone, Copy)]
pub enum OrderDecalKind {
    Move,
    AttackMove,
    AttackTarget,
    Gather,
    Place,
}

#[derive(Debug, Clone, Copy)]
pub struct OrderDecal {
    pub pos: Vec2,
    pub kind: OrderDecalKind,
    pub age: f32,
    pub duration: f32,
}

/// Client-side transient order-confirmation decals (zero ECS entity churn).
#[derive(Resource, Default, Debug)]
pub struct OrderFeedback {
    pub decals: Vec<OrderDecal>,
}

impl OrderFeedback {
    fn push(&mut self, pos: Vec2, kind: OrderDecalKind, duration: f32) {
        if self.decals.len() > 64 {
            self.decals.remove(0);
        }
        self.decals.push(OrderDecal {
            pos,
            kind,
            age: 0.0,
            duration,
        });
    }

    pub fn push_move(&mut self, pos: Vec2) {
        self.push(pos, OrderDecalKind::Move, 0.45);
    }

    pub fn push_attack_move(&mut self, pos: Vec2) {
        self.push(pos, OrderDecalKind::AttackMove, 0.50);
    }

    pub fn push_attack_target(&mut self, pos: Vec2) {
        self.push(pos, OrderDecalKind::AttackTarget, 0.50);
    }

    pub fn push_gather(&mut self, pos: Vec2) {
        self.push(pos, OrderDecalKind::Gather, 0.45);
    }

    pub fn push_place(&mut self, pos: Vec2) {
        self.push(pos, OrderDecalKind::Place, 0.45);
    }
}

#[derive(Debug, Clone)]
pub enum FxEventKind {
    Beam { from: Vec2, to: Vec2, color: Color },
    Bolt { from: Vec2, to: Vec2, color: Color },
    Slash { center: Vec2, dir: Vec2, color: Color },
    Slam { center: Vec2, color: Color },
    HitSpark { pos: Vec2 },
    NemesisCrit { pos: Vec2 },
    DeathBurst { pos: Vec2, color: Color },
}

#[derive(Debug, Clone)]
pub struct FxEvent {
    pub kind: FxEventKind,
    pub age: f32,
    pub duration: f32,
}

#[derive(Resource, Default, Debug)]
pub struct CombatFxState {
    pub last_tick: Option<u32>,
    /// Each unit's cooldown and target when last looked at.
    pub attackers: BTreeMap<Entity, (u32, Option<Entity>)>,
    pub seen: BTreeMap<Entity, Seen>,
    pub events: Vec<FxEvent>,
}

/// Clear all transient FX and order decals (on showcase restart or battle end).
pub fn clear(world: &mut World) {
    if let Some(mut fx) = world.get_resource_mut::<CombatFxState>() {
        *fx = CombatFxState::default();
    }
    if let Some(mut fb) = world.get_resource_mut::<OrderFeedback>() {
        fb.decals.clear();
    }
}

/// System set for battle FX so campaign can gate it inside `BattleView`.
#[derive(SystemSet, Debug, Clone, PartialEq, Eq, Hash)]
pub struct BattleFx;

/// Register combat VFX, HP bars, aura rings, order decals, and cursor ghosts.
pub fn add_battle_fx(app: &mut App) {
    app.init_resource::<OrderFeedback>()
        .init_resource::<CombatFxState>()
        .add_systems(
            Update,
            (
                detect_combat_fx,
                tick_and_draw_battle_fx,
                draw_health_bars,
                draw_aura_rings,
                draw_order_lines_and_cursor,
            )
                .chain()
                .in_set(BattleFx),
        );
}

// ---- detecting sim-tick combat events --------------------------------------

fn is_nemesis_pair(content: &Content, atk: usize, def: usize) -> bool {
    let (Some(a), Some(d)) = (content.unit_def(atk), content.unit_def(def)) else {
        return false;
    };
    a.nemesis.as_deref() == Some(d.id.as_str())
}

fn push_attack_fx(fx: &mut CombatFxState, content: &Content, atk_idx: usize, from: Vec2, to: Vec2, is_nemesis: bool) {
    let id = content.unit_def(atk_idx).map(|u| u.id.as_str()).unwrap_or("");
    let (kind, dur) = match id {
        "arclight" | "general_focus" => (
            FxEventKind::Beam {
                from,
                to,
                color: Color::srgba(0.68, 0.36, 1.0, 0.95),
            },
            0.26,
        ),
        "bulwark" | "sentinel" | "general_logistics" => (
            FxEventKind::Bolt {
                from,
                to,
                color: Color::srgba(1.0, 0.72, 0.22, 0.95),
            },
            0.18,
        ),
        "ripper" | "general_frenzy" | "general_synthesis" => (
            FxEventKind::Slash {
                center: to,
                dir: (to - from).normalize_or(Vec2::X),
                color: if id == "ripper" || id == "general_frenzy" {
                    Color::srgba(0.45, 0.98, 0.30, 0.95)
                } else {
                    Color::srgba(1.0, 0.56, 0.20, 0.95)
                },
            },
            0.20,
        ),
        _ => (
            FxEventKind::Slam {
                center: to,
                color: if id == "ravager" {
                    Color::srgba(0.48, 0.95, 0.32, 0.90)
                } else {
                    Color::srgba(1.0, 0.62, 0.20, 0.90)
                },
            },
            0.28,
        ),
    };
    if fx.events.len() < 160 {
        fx.events.push(FxEvent { kind, age: 0.0, duration: dur });
    }
    if is_nemesis && fx.events.len() < 160 {
        fx.events.push(FxEvent {
            kind: FxEventKind::NemesisCrit { pos: to },
            age: 0.0,
            duration: 0.55,
        });
    }
}

/// What was last seen of something on the field: enough to draw the blow that
/// kills it after it is gone.
#[derive(Debug, Clone, Copy)]
pub struct Seen {
    pos: Vec2,
    unit: Option<usize>,
    faction: Faction,
    /// Current and full. None until the first hit on some buildings, which the
    /// sim gives their HP then.
    hp: Option<(u32, u32)>,
    id: Option<SimId>,
}

#[allow(clippy::type_complexity)]
fn detect_combat_fx(
    sim: Res<MatchState>,
    content: Res<Content>,
    battle: Option<Res<BattleState>>,
    mut fx: ResMut<CombatFxState>,
    attackers: Query<(Entity, &Position, &UnitDefIdx, &Faction, Option<&AttackCooldown>, Option<&Target>)>,
    field: Query<
        (Entity, &Position, &Faction, Option<&UnitDefIdx>, Option<&Health>, Option<&SimId>),
        Or<(With<UnitDefIdx>, With<Building>)>,
    >,
) {
    let tick = sim.tick();
    if fx.last_tick == Some(tick) {
        return;
    }
    let one_tick = fx.last_tick.is_some_and(|t| t.checked_add(1) == Some(tick));
    fx.last_tick = Some(tick);

    let now: BTreeMap<Entity, Seen> = field
        .iter()
        .map(|(e, pos, faction, unit, hp, id)| {
            let seen = Seen {
                pos: pos.0,
                unit: unit.map(|u| u.0),
                faction: *faction,
                hp: hp.map(|h| (h.current, h.max)),
                id: id.copied(),
            };
            (e, seen)
        })
        .collect();
    let before = std::mem::take(&mut fx.seen);
    // What is gone died, unless that very unit got off the field.
    let escaped = |id: Option<SimId>| {
        battle
            .as_ref()
            .is_some_and(|b| b.escaped().iter().any(|x| Some(x.sim_id) == id))
    };
    let dead: BTreeMap<Entity, Seen> = before
        .iter()
        .filter(|(e, s)| !now.contains_key(e) && !escaped(s.id))
        .map(|(e, s)| (*e, *s))
        .collect();

    let mut next = BTreeMap::new();
    for (e, pos, def, faction, cd, target) in &attackers {
        let cd = cd.map_or(0, |c| c.0);
        let target = target.map(|t| t.0);
        if let Some(&(prev_cd, prev_target)) = fx.attackers.get(&e) {
            if cd > prev_cd {
                // The sim drops a target that died, so a killing blow has none,
                // or, when more ticks than one have passed, already the next.
                let felled = prev_target.and_then(|t| dead.get(&t));
                let standing = target.and_then(|t| now.get(&t));
                let struck = match (standing, felled) {
                    (Some(s), None) => Some(s),
                    (Some(s), Some(_)) if one_tick => Some(s),
                    (_, Some(d)) => Some(d),
                    // It found its target and felled it between two looks.
                    (None, None) => dead
                        .values()
                        .filter(|d| d.faction != *faction)
                        .min_by(|a, b| a.pos.distance_squared(pos.0).total_cmp(&b.pos.distance_squared(pos.0))),
                };
                if let Some(s) = struck {
                    push_attack_fx(
                        &mut fx,
                        &content,
                        def.0,
                        pos.0 + Vec2::new(0.0, 12.0),
                        s.pos + Vec2::new(0.0, 10.0),
                        s.unit.is_some_and(|u| is_nemesis_pair(&content, def.0, u)),
                    );
                }
            }
        }
        next.insert(e, (cd, target));
    }
    fx.attackers = next;

    for (e, s) in &now {
        let hit = match (before.get(e), s.hp) {
            (Some(b), Some((hp, max))) => hp < b.hp.map_or(max, |(was, _)| was),
            _ => false,
        };
        if hit && fx.events.len() < 180 {
            fx.events.push(FxEvent {
                kind: FxEventKind::HitSpark { pos: s.pos + Vec2::new(0.0, 10.0) },
                age: 0.0,
                duration: 0.12,
            });
        }
    }
    for s in dead.values() {
        if fx.events.len() < 180 {
            let color = if s.faction == PLAYER_FACTION {
                Color::srgba(0.35, 0.72, 1.0, 0.85)
            } else {
                Color::srgba(1.0, 0.42, 0.25, 0.85)
            };
            fx.events.push(FxEvent {
                kind: FxEventKind::DeathBurst { pos: s.pos, color },
                age: 0.0,
                duration: 0.30,
            });
        }
    }
    fx.seen = now;
}

// ---- rendering FX & decals -------------------------------------------------

fn draw_2x_glyph(gizmos: &mut Gizmos, origin: Vec2, scale: f32, color: Color) {
    // Crisp geometric "2"
    let two = [
        Vec2::new(-1.1, 0.5),
        Vec2::new(-0.9, 0.85),
        Vec2::new(-0.3, 0.85),
        Vec2::new(-0.2, 0.45),
        Vec2::new(-1.1, -0.5),
        Vec2::new(-0.15, -0.5),
    ]
    .map(|p| origin + p * scale);
    gizmos.linestrip_2d(two, color);

    // Crisp geometric "X"
    gizmos.line_2d(
        origin + Vec2::new(0.25, 0.75) * scale,
        origin + Vec2::new(1.05, -0.45) * scale,
        color,
    );
    gizmos.line_2d(
        origin + Vec2::new(1.05, 0.75) * scale,
        origin + Vec2::new(0.25, -0.45) * scale,
        color,
    );
}

fn tick_and_draw_battle_fx(
    time: Res<Time>,
    mut fx: ResMut<CombatFxState>,
    mut feedback: ResMut<OrderFeedback>,
    mut gizmos: Gizmos,
) {
    let dt = time.delta_secs();
    fx.events.retain_mut(|ev| {
        ev.age += dt;
        ev.age < ev.duration
    });
    for ev in &fx.events {
        let u = (ev.age / ev.duration).clamp(0.0, 1.0);
        let alpha = 1.0 - u;
        match ev.kind {
            FxEventKind::Beam { from, to, color } => {
                let c = color.with_alpha(alpha);
                let core = Color::srgba(1.0, 0.94, 1.0, alpha);
                let perp = (to - from).normalize_or(Vec2::X).perp();
                gizmos.line_2d(from, to, core);
                gizmos.line_2d(from + perp * 2.0, to + perp * 2.0, c);
                gizmos.line_2d(from - perp * 2.0, to - perp * 2.0, c);
                gizmos.circle_2d(Isometry2d::from_translation(to), 6.0 + 10.0 * u, c);
            }
            FxEventKind::Bolt { from, to, color } => {
                let head = from.lerp(to, u);
                let tail = from.lerp(to, (u - 0.35).max(0.0));
                gizmos.line_2d(tail, head, color.with_alpha(alpha));
                gizmos.circle_2d(Isometry2d::from_translation(from), 8.0 * (1.0 - u), color.with_alpha(alpha));
            }
            FxEventKind::Slash { center, dir, color } => {
                let c = color.with_alpha(alpha);
                let base_ang = dir.to_angle();
                let r = 20.0 + 10.0 * u;
                let pts: Vec<Vec2> = (0..=8)
                    .map(|k| {
                        let a = base_ang + (-0.9 + 1.8 * k as f32 / 8.0);
                        center + Vec2::from_angle(a) * r
                    })
                    .collect();
                gizmos.linestrip_2d(pts, c);
            }
            FxEventKind::Slam { center, color } => {
                let r = 10.0 + 36.0 * u;
                gizmos.ellipse_2d(Isometry2d::from_translation(center), Vec2::new(r, r * 0.56), color.with_alpha(alpha));
            }
            FxEventKind::HitSpark { pos } => {
                let c = Color::srgba(1.0, 0.98, 0.88, alpha);
                let s = 7.0 + 8.0 * u;
                gizmos.line_2d(pos + Vec2::new(-s, 0.0), pos + Vec2::new(s, 0.0), c);
                gizmos.line_2d(pos + Vec2::new(0.0, -s), pos + Vec2::new(0.0, s), c);
            }
            FxEventKind::NemesisCrit { pos } => {
                let gold = Color::srgba(1.0, 0.86, 0.22, alpha);
                let white = Color::srgba(1.0, 1.0, 0.95, alpha);
                let r = 14.0 + 28.0 * u;
                // Expanding counter diamond + rays
                let d = [
                    pos + Vec2::new(0.0, r),
                    pos + Vec2::new(r * 0.85, 0.0),
                    pos + Vec2::new(0.0, -r),
                    pos + Vec2::new(-r * 0.85, 0.0),
                    pos + Vec2::new(0.0, r),
                ];
                gizmos.linestrip_2d(d, gold);
                gizmos.circle_2d(Isometry2d::from_translation(pos), r * 0.62, white);
                // Rising "2X" callout
                draw_2x_glyph(&mut gizmos, pos + Vec2::new(0.0, 28.0 + 26.0 * u), 9.0, gold);
            }
            FxEventKind::DeathBurst { pos, color } => {
                let r = 12.0 + 34.0 * u;
                gizmos.ellipse_2d(Isometry2d::from_translation(pos), Vec2::new(r, r * 0.56), color.with_alpha(alpha));
            }
        }
    }

    feedback.decals.retain_mut(|d| {
        d.age += dt;
        d.age < d.duration
    });
    for d in &feedback.decals {
        let u = (d.age / d.duration).clamp(0.0, 1.0);
        let alpha = 1.0 - u;
        let color = match d.kind {
            OrderDecalKind::Move => Color::srgba(0.35, 0.96, 0.45, alpha),
            OrderDecalKind::AttackMove | OrderDecalKind::AttackTarget => {
                Color::srgba(1.0, 0.28, 0.25, alpha)
            }
            OrderDecalKind::Gather => Color::srgba(1.0, 0.85, 0.20, alpha),
            OrderDecalKind::Place => Color::srgba(0.45, 0.82, 1.0, alpha),
        };
        let r = match d.kind {
            OrderDecalKind::AttackTarget => 26.0 - 10.0 * u,
            _ => 8.0 + 18.0 * u,
        };
        gizmos.ellipse_2d(Isometry2d::from_translation(d.pos), Vec2::new(r, r * 0.56), color);
        if matches!(d.kind, OrderDecalKind::AttackMove | OrderDecalKind::AttackTarget) {
            let s = 7.0;
            gizmos.line_2d(d.pos + Vec2::new(-s, 0.0), d.pos + Vec2::new(s, 0.0), color);
            gizmos.line_2d(d.pos + Vec2::new(0.0, -s), d.pos + Vec2::new(0.0, s), color);
        }
    }
}

// ---- floating HP bars & buff pips ------------------------------------------

#[allow(clippy::type_complexity)]
fn draw_health_bars(
    mut gizmos: Gizmos,
    art: Option<Res<UnitArt>>,
    base_art: Option<Res<crate::base_sprites::BaseArt>>,
    auras: Option<Res<AuraField>>,
    content: Res<Content>,
    entities: Query<(
        Entity,
        &Position,
        Option<&Health>,
        &Faction,
        Option<&UnitDefIdx>,
        Has<General>,
        Option<&Building>,
        Has<Selected>,
    )>,
) {
    for (e, pos, hp, faction, def, is_gen, building, is_sel) in &entities {
        let is_bldg = building.is_some();
        // A building without HP yet has not been hit: a full bar.
        let full = building.map(|b| Health::from_building_def(&content, b.def));
        let Some(hp) = hp.copied().or(full) else { continue };
        if hp.max == 0 {
            continue;
        }
        let damaged = hp.current < hp.max;
        if !damaged && !is_gen && !is_bldg && !is_sel {
            continue;
        }
        let (width, y_off) = if let Some(b) = building {
            if let Some(sz) = base_art.as_deref().and_then(|ba| ba.building_size(b.def)) {
                (58.0, sz * 0.56)
            } else {
                (54.0, BUILDING_SIZE * 0.72)
            }
        } else if is_gen {
            (48.0, 62.0)
        } else if let (Some(a), Some(d)) = (art.as_deref(), def) {
            if let Some(sz) = a.sprite_size(d.0) {
                (34.0, sz * 0.44)
            } else {
                (28.0, 22.0)
            }
        } else {
            (28.0, 22.0)
        };
        let frac = (hp.current as f32 / hp.max as f32).clamp(0.0, 1.0);
        let center = pos.0 + Vec2::new(0.0, y_off);
        let left = center.x - width * 0.5;
        let fill_color = if *faction == PLAYER_FACTION {
            if frac > 0.55 {
                Color::srgb(0.28, 0.90, 0.36)
            } else if frac > 0.28 {
                Color::srgb(0.98, 0.76, 0.20)
            } else {
                Color::srgb(0.95, 0.26, 0.22)
            }
        } else {
            Color::srgb(0.95, 0.32, 0.26)
        };
        let bg = Color::srgba(0.08, 0.08, 0.10, 0.85);
        for dy in [-1.5, 0.0, 1.5] {
            gizmos.line_2d(Vec2::new(left, center.y + dy), Vec2::new(left + width, center.y + dy), bg);
            if frac > 0.0 {
                gizmos.line_2d(
                    Vec2::new(left, center.y + dy),
                    Vec2::new(left + width * frac, center.y + dy),
                    fill_color,
                );
            }
        }
        // Subtle tick divisions on high-HP pools.
        if hp.max >= 160 {
            let ticks = (hp.max / 80).clamp(2, 6);
            for t in 1..ticks {
                let x = left + width * (t as f32 / ticks as f32);
                gizmos.line_2d(
                    Vec2::new(x, center.y - 2.0),
                    Vec2::new(x, center.y + 2.0),
                    Color::srgba(0.05, 0.05, 0.05, 0.85),
                );
            }
        }
        // Aura / Synthesis buff pip beside the HP bar.
        if auras.as_deref().is_some_and(|a| a.get(e) != StatBonus::NONE) {
            let pip = Vec2::new(left - 6.0, center.y);
            let pip_col = Color::srgb(1.0, 0.85, 0.30);
            gizmos.linestrip_2d(
                [
                    pip + Vec2::new(0.0, 3.5),
                    pip + Vec2::new(3.5, 0.0),
                    pip + Vec2::new(0.0, -3.5),
                    pip + Vec2::new(-3.5, 0.0),
                    pip + Vec2::new(0.0, 3.5),
                ],
                pip_col,
            );
        }
    }
}

// ---- diegetic General aura rings -------------------------------------------

fn draw_aura_rings(
    mut gizmos: Gizmos,
    content: Res<Content>,
    rules: Option<Res<NationRules>>,
    generals: Query<(&Position, &Faction, &UnitDefIdx, Option<&AuraRank>), With<General>>,
) {
    for (pos, faction, def, rank) in &generals {
        let Some(g) = content.general_at(def.0) else {
            continue;
        };
        let radius = match rank {
            Some(r) => g.aura.radius * r.radius_milli as f32 / 1000.0,
            None => g.aura.radius,
        };
        let color = team_accent_color(&content, rules.as_deref(), *faction).with_alpha(0.28);
        gizmos.circle_2d(Isometry2d::from_translation(pos.0), radius, color);
    }
}

// ---- selected unit order lines & cursor ghosts -----------------------------

#[allow(clippy::type_complexity)]
fn draw_order_lines_and_cursor(
    mut gizmos: Gizmos,
    content: Res<Content>,
    stock: Option<Res<Stockpiles>>,
    cursor: Option<Res<CursorWorld>>,
    mode: Option<Res<CommandMode>>,
    selected: Query<
        (
            &Position,
            Option<&Faction>,
            Option<&MoveTarget>,
            Option<&AttackMoveDest>,
            Option<&FocusTarget>,
            Option<&GatherTarget>,
        ),
        With<Selected>,
    >,
    positions: Query<&Position>,
) {
    for (pos, faction, mv, am, ft, gt) in &selected {
        if faction.is_some_and(|f| *f != PLAYER_FACTION) {
            continue;
        }
        if let Some(ft) = ft {
            if let Ok(tpos) = positions.get(ft.0) {
                gizmos.line_2d(pos.0, tpos.0, Color::srgba(1.0, 0.25, 0.22, 0.55));
                gizmos.circle_2d(Isometry2d::from_translation(tpos.0), 14.0, Color::srgba(1.0, 0.25, 0.22, 0.75));
            }
        } else if let Some(gt) = gt {
            if let Ok(npos) = positions.get(gt.0) {
                gizmos.line_2d(pos.0, npos.0, Color::srgba(1.0, 0.85, 0.20, 0.45));
            }
        } else if let Some(am) = am {
            gizmos.line_2d(pos.0, am.0, Color::srgba(1.0, 0.35, 0.28, 0.45));
        } else if let Some(mv) = mv {
            gizmos.line_2d(pos.0, mv.0, Color::srgba(0.35, 0.96, 0.45, 0.40));
        }
    }

    let (Some(mode), Some(cur)) = (mode.as_deref(), cursor.and_then(|c| c.0)) else {
        return;
    };
    if mode.attack_move {
        let c = Color::srgb(1.0, 0.28, 0.25);
        gizmos.circle_2d(Isometry2d::from_translation(cur), 14.0, c);
        gizmos.line_2d(cur + Vec2::new(-20.0, 0.0), cur + Vec2::new(20.0, 0.0), c);
        gizmos.line_2d(cur + Vec2::new(0.0, -20.0), cur + Vec2::new(0.0, 20.0), c);
    } else if let Some(bldg) = mode.build_slot {
        let affordable = content
            .buildings
            .get(bldg)
            .zip(stock.as_deref())
            .is_some_and(|(d, s)| s.alloy(PLAYER_FACTION) >= d.alloy_cost);
        let c = if affordable {
            Color::srgba(0.35, 0.96, 0.45, 0.90)
        } else {
            Color::srgba(1.0, 0.28, 0.25, 0.90)
        };
        gizmos.rect_2d(Isometry2d::from_translation(cur), Vec2::splat(BUILDING_SIZE), c);
        gizmos.line_2d(cur + Vec2::new(-12.0, -12.0), cur + Vec2::new(12.0, 12.0), c);
        gizmos.line_2d(cur + Vec2::new(-12.0, 12.0), cur + Vec2::new(12.0, -12.0), c);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn combat_fx_detects_nemesis_counter_and_clears_cleanly() {
        let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("assets/data");
        let content = Content::load_from_dir(&dir).unwrap();
        let arclight = content.unit_index("arclight").unwrap();
        let bulwark = content.unit_index("bulwark").unwrap();

        let mut app = App::new();
        app.add_plugins(MinimalPlugins)
            .insert_resource(content)
            .init_resource::<MatchState>()
            .init_resource::<CombatFxState>()
            .init_resource::<OrderFeedback>()
            .add_systems(Update, (crate::sim::victory::match_end, detect_combat_fx).chain());

        let prey = app
            .world_mut()
            .spawn((
                Position(Vec2::new(80.0, 0.0)),
                UnitDefIdx(bulwark),
                Faction::B,
                Health { current: 180, max: 180 },
            ))
            .id();
        let atk = app
            .world_mut()
            .spawn((
                Position(Vec2::ZERO),
                UnitDefIdx(arclight),
                Faction::A,
                AttackCooldown(0),
                Target(prey),
                SimId(1),
            ))
            .id();

        app.update();
        assert!(app.world().resource::<CombatFxState>().events.is_empty());

        // Advance tick (via match_end) and raise cooldown (a blow landed against nemesis!).
        app.world_mut().get_mut::<AttackCooldown>(atk).unwrap().0 = 100;
        app.world_mut().get_mut::<Health>(prey).unwrap().current = 90;
        app.update();

        let fx = app.world().resource::<CombatFxState>();
        assert!(fx.events.iter().any(|e| matches!(e.kind, FxEventKind::Beam { .. })));
        assert!(fx.events.iter().any(|e| matches!(e.kind, FxEventKind::NemesisCrit { .. })));
        assert!(fx.events.iter().any(|e| matches!(e.kind, FxEventKind::HitSpark { .. })));

        app.world_mut().resource_mut::<OrderFeedback>().push_move(Vec2::ZERO);
        clear(app.world_mut());
        assert!(app.world().resource::<CombatFxState>().events.is_empty());
        assert!(app.world().resource::<OrderFeedback>().decals.is_empty());
    }
}
