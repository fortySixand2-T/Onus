//! Input → intent. Reads mouse/keyboard and the world cursor, updates the
//! client-side selection, and pushes sim orders onto the [`CommandQueue`].
//! Nothing here mutates sim state (`Position`/`MoveTarget`) directly.

use bevy::prelude::*;

use crate::battle_fx::OrderFeedback;
use crate::client::*;
use crate::sim::*;
use crate::unit_sprites::UnitArt;

/// Resolve the OS cursor to a world position via the 2D camera.
pub fn update_cursor(
    windows: Query<&Window>,
    camera_q: Query<(&Camera, &GlobalTransform)>,
    mut cursor: ResMut<CursorWorld>,
) {
    let (Ok(window), Ok((camera, cam_tf))) = (windows.single(), camera_q.single()) else {
        cursor.0 = None;
        return;
    };
    cursor.0 = window
        .cursor_position()
        .and_then(|p| camera.viewport_to_world_2d(cam_tf, p).ok());
}

/// Ctrl (or Cmd) is held: a digit assigns a control group, and no key gives an order.
fn ctrl_held(keys: &ButtonInput<KeyCode>) -> bool {
    keys.any_pressed([
        KeyCode::ControlLeft,
        KeyCode::ControlRight,
        KeyCode::SuperLeft,
        KeyCode::SuperRight,
    ])
}

fn is_friendly(faction: Option<&Faction>) -> bool {
    faction.is_none_or(|f| *f == PLAYER_FACTION)
}

/// Half-extent of a selectable's hit box: scaled for sprites & buildings so
/// Generals (`144 px`) and Bulwarks/Rippers (`96 px`) click accurately.
fn half_extent(
    kind: Option<&UnitKind>,
    def: Option<&UnitDefIdx>,
    is_building: bool,
    art: Option<&UnitArt>,
) -> f32 {
    if is_building {
        return BUILDING_SIZE * 0.5;
    }
    if let Some(k) = kind {
        let base = unit_size(*k) * 0.5;
        if let (Some(a), Some(d)) = (art, def) {
            if let Some(sz) = a.sprite_size(d.0) {
                return (sz * 0.34).max(base);
            }
        }
        return base;
    }
    RESOURCE_SIZE * 0.5
}

fn within(cursor: Vec2, center: Vec2, half: f32) -> bool {
    let d = (cursor - center).abs();
    d.x <= half && d.y <= half
}

fn in_rect(p: Vec2, min: Vec2, max: Vec2) -> bool {
    p.x >= min.x && p.x <= max.x && p.y >= min.y && p.y <= max.y
}

fn clear_selection(commands: &mut Commands, selected: &Query<Entity, With<Selected>>) {
    for e in selected {
        commands.entity(e).remove::<Selected>();
    }
}

type SelectableItem<'a> = (
    Entity,
    &'a Position,
    Option<&'a UnitKind>,
    Option<&'a UnitDefIdx>,
    Option<&'a Faction>,
    Option<&'a ResourceNode>,
    Has<Building>,
);

type PickedSelectable = (Entity, Option<UnitKind>, Option<UnitDefIdx>, Option<Faction>, bool);
type SelectedUnitItem<'a> = (Entity, Option<&'a Faction>);
type SelectedUnitFilter = (With<Selected>, With<UnitKind>);
type SelectedFriendlyFilter = (With<Selected>, Or<(With<UnitKind>, With<Building>)>);

/// Topmost selectable under the cursor: the containing box with the nearest center.
fn pick(
    selectables: &Query<SelectableItem, With<Selectable>>,
    cursor: Vec2,
    art: Option<&UnitArt>,
) -> Option<PickedSelectable> {
    let mut best = None;
    for (e, pos, kind, def, faction, _res, is_bldg) in selectables {
        if within(cursor, pos.0, half_extent(kind, def, is_bldg, art)) {
            let d = pos.0.distance_squared(cursor);
            if best.is_none_or(|(_, _, _, _, _, bd)| d < bd) {
                best = Some((e, kind.copied(), def.copied(), faction.copied(), is_bldg, d));
            }
        }
    }
    best.map(|(e, k, d, f, b, _)| (e, k, d, f, b))
}

/// Those of `units` that can attack. An attack order takes a unit off its job,
/// so a worker selected with the army is left to its gathering.
fn armed(
    units: &[Entity],
    selectables: &Query<SelectableItem, With<Selectable>>,
    content: Option<&Content>,
) -> Vec<Entity> {
    let can_attack = |e: &Entity| {
        let def = selectables.get(*e).ok().and_then(|(_, _, _, def, ..)| def);
        let def = def.zip(content).and_then(|(d, c)| c.unit_def(d.0));
        def.is_none_or(|d| d.offense > 0)
    };
    units.iter().copied().filter(can_attack).collect()
}

fn pick_enemy(
    selectables: &Query<SelectableItem, With<Selectable>>,
    cursor: Vec2,
    art: Option<&UnitArt>,
) -> Option<(Entity, Vec2)> {
    let mut best: Option<(Entity, Vec2, f32)> = None;
    for (e, pos, kind, def, faction, _res, is_bldg) in selectables {
        let enemy = (kind.is_some() || is_bldg) && faction.is_some_and(|f| *f != PLAYER_FACTION);
        if enemy && within(cursor, pos.0, half_extent(kind, def, is_bldg, art)) {
            let d = pos.0.distance_squared(cursor);
            if best.is_none_or(|(_, _, bd)| d < bd) {
                best = Some((e, pos.0, d));
            }
        }
    }
    best.map(|(e, p, _)| (e, p))
}

/// Left-mouse selection & modal targeting: click, box-drag (friendly only),
/// double-click type-select (friendly only), shift-toggle, `A`-click attack-move,
/// click-to-place building ghost, and `Esc` cancel.
#[allow(clippy::too_many_arguments)]
pub fn selection(
    mouse: Res<ButtonInput<MouseButton>>,
    keys: Res<ButtonInput<KeyCode>>,
    time: Res<Time<Real>>,
    content: Option<Res<Content>>,
    open: OrdersOpen,
    cursor: Res<CursorWorld>,
    mut drag: ResMut<DragState>,
    mut clicks: ResMut<ClickTracker>,
    art: Option<Res<UnitArt>>,
    mut mode: Option<ResMut<CommandMode>>,
    mut feedback: Option<ResMut<OrderFeedback>>,
    mut queue: ResMut<CommandQueue>,
    selectables: Query<SelectableItem, With<Selectable>>,
    selected_units: Query<SelectedUnitItem, SelectedUnitFilter>,
    selected_q: Query<Entity, With<Selected>>,
    mut commands: Commands,
) {
    let shift = keys.pressed(KeyCode::ShiftLeft) || keys.pressed(KeyCode::ShiftRight);

    // Selecting always works; a targeting mode, which gives an order on the next
    // click, only while orders are taken.
    let open = open.get();
    if keys.just_pressed(KeyCode::Escape) || !open {
        if let Some(m) = mode.as_deref_mut() {
            m.attack_move = false;
            m.build_slot = None;
        }
    }

    if open && keys.just_pressed(KeyCode::KeyA) && !ctrl_held(&keys) && !drag_under_way(&mouse) {
        let has_friendly = selected_units.iter().any(|(_, f)| is_friendly(f));
        if has_friendly {
            if let Some(m) = mode.as_deref_mut() {
                m.attack_move = true;
                m.build_slot = None;
            }
        }
    }

    let Some(cur) = cursor.0 else { return };

    if mouse.just_pressed(MouseButton::Left) {
        drag.start = Some(cur);
    }

    if !mouse.just_released(MouseButton::Left) {
        return;
    }

    let start = drag.start.take().unwrap_or(cur);
    let min = start.min(cur);
    let max = start.max(cur);
    let is_drag = (max - min).length() > DRAG_THRESHOLD;

    // Modal click-to-place building ghost preview.
    if let Some(m) = mode.as_deref_mut() {
        if let Some(building) = m.build_slot {
            queue.0.push_back(
                Order::Place {
                    faction: PLAYER_FACTION,
                    building,
                    pos: cur,
                }
                .issued_by(PLAYER_FACTION),
            );
            if let Some(fb) = feedback.as_deref_mut() {
                fb.push_place(cur);
            }
            if !shift {
                m.build_slot = None;
            }
            return;
        }
        if m.attack_move {
            let units: Vec<Entity> = selected_units
                .iter()
                .filter(|(_, f)| is_friendly(*f))
                .map(|(e, _)| e)
                .collect();
            if !units.is_empty() {
                let fighters = armed(&units, &selectables, content.as_deref());
                let enemy = pick_enemy(&selectables, cur, art.as_deref()).filter(|_| !fighters.is_empty());
                if let Some((target, tpos)) = enemy {
                    queue.0.push_back(
                        Order::AttackTarget { units: fighters, target }.issued_by(PLAYER_FACTION),
                    );
                    if let Some(fb) = feedback.as_deref_mut() {
                        fb.push_attack_target(tpos);
                    }
                } else {
                    queue
                        .0
                        .push_back(Order::AttackMove { units, dest: cur }.issued_by(PLAYER_FACTION));
                    if let Some(fb) = feedback.as_deref_mut() {
                        fb.push_attack_move(cur);
                    }
                }
            }
            m.attack_move = false;
            return;
        }
    }

    if is_drag {
        // Box-select: friendly units whose center falls inside the rectangle.
        if !shift {
            clear_selection(&mut commands, &selected_q);
        }
        for (e, pos, kind, _def, faction, _res, _bldg) in &selectables {
            if kind.is_some() && is_friendly(faction) && in_rect(pos.0, min, max) {
                commands.entity(e).insert(Selected);
            }
        }
        return;
    }

    // Single click.
    match pick(&selectables, cur, art.as_deref()) {
        Some((e, kind, def, faction, _is_bldg)) => {
            let now = time.elapsed_secs();
            let is_double =
                clicks.last_entity == Some(e) && (now - clicks.last_time) < DOUBLE_CLICK_SECS;
            clicks.last_time = now;
            clicks.last_entity = Some(e);

            let friendly = is_friendly(faction.as_ref());
            if !friendly {
                // Enemy units/buildings are inspect-only (never mixed into friendly orders).
                clear_selection(&mut commands, &selected_q);
                commands.entity(e).insert(Selected);
            } else if shift {
                if selected_q.get(e).is_ok() {
                    commands.entity(e).remove::<Selected>();
                } else {
                    commands.entity(e).insert(Selected);
                }
            } else if is_double && kind.is_some() {
                clear_selection(&mut commands, &selected_q);
                for (e2, _pos, kind2, def2, faction2, _res, _bldg) in &selectables {
                    if !is_friendly(faction2) {
                        continue;
                    }
                    let same = match (def, def2) {
                        (Some(d1), Some(d2)) => d1.0 == d2.0,
                        _ => kind2.copied() == kind,
                    };
                    if same {
                        commands.entity(e2).insert(Selected);
                    }
                }
            } else {
                clear_selection(&mut commands, &selected_q);
                commands.entity(e).insert(Selected);
            }
        }
        None => {
            if !shift {
                clear_selection(&mut commands, &selected_q);
            }
        }
    }
}

/// Right-mouse command & `S` Stop: focus-fire enemy, gather resource, or move.
/// Emits [`Order`]s; the sim applies them in `FixedUpdate`.
#[allow(clippy::too_many_arguments)]
pub fn emit_commands(
    mouse: Res<ButtonInput<MouseButton>>,
    keys: Res<ButtonInput<KeyCode>>,
    content: Option<Res<Content>>,
    cursor: Res<CursorWorld>,
    art: Option<Res<UnitArt>>,
    mut mode: Option<ResMut<CommandMode>>,
    mut feedback: Option<ResMut<OrderFeedback>>,
    selectables: Query<SelectableItem, With<Selectable>>,
    selected_units: Query<SelectedUnitItem, SelectedUnitFilter>,
    mut queue: ResMut<CommandQueue>,
) {
    let units: Vec<Entity> = selected_units
        .iter()
        .filter(|(_, f)| is_friendly(*f))
        .map(|(e, _)| e)
        .collect();

    if keys.just_pressed(KeyCode::KeyS) && !ctrl_held(&keys) && !units.is_empty() {
        queue
            .0
            .push_back(Order::Stop { units: units.clone() }.issued_by(PLAYER_FACTION));
        if let Some(m) = mode.as_deref_mut() {
            m.attack_move = false;
        }
    }

    if !mouse.just_pressed(MouseButton::Right) {
        return;
    }

    // Right-click cancels an active targeting or build-ghost mode.
    if let Some(m) = mode.as_deref_mut() {
        if m.build_slot.is_some() || m.attack_move {
            m.build_slot = None;
            m.attack_move = false;
            return;
        }
    }

    let Some(cur) = cursor.0 else { return };
    if units.is_empty() {
        return;
    }

    // 1. Enemy unit or building under cursor → focus-fire (`Order::AttackTarget`),
    // by those who can; with nobody armed it is a move, below.
    let fighters = armed(&units, &selectables, content.as_deref());
    let enemy = pick_enemy(&selectables, cur, art.as_deref()).filter(|_| !fighters.is_empty());
    if let Some((target, tpos)) = enemy {
        queue
            .0
            .push_back(Order::AttackTarget { units: fighters, target }.issued_by(PLAYER_FACTION));
        if let Some(fb) = feedback.as_deref_mut() {
            fb.push_attack_target(tpos);
        }
        return;
    }

    // 2. Resource node under cursor → gather.
    let mut node = None;
    for (e, pos, kind, _def, _fac, res, _bldg) in &selectables {
        if kind.is_none() && res.is_some() && within(cur, pos.0, RESOURCE_SIZE * 0.5) {
            node = Some((e, pos.0));
            break;
        }
    }

    match node {
        Some((node, node_pos)) => {
            queue.0.push_back(
                Order::Gather {
                    units,
                    node,
                    node_pos,
                }
                .issued_by(PLAYER_FACTION),
            );
            if let Some(fb) = feedback.as_deref_mut() {
                fb.push_gather(node_pos);
            }
        }
        None => {
            queue
                .0
                .push_back(Order::MoveTo { units, dest: cur }.issued_by(PLAYER_FACTION));
            if let Some(fb) = feedback.as_deref_mut() {
                fb.push_move(cur);
            }
        }
    }
}

/// Build/train hotkeys → build ghost mode (or instant `Order::Place` when
/// `CommandMode` is absent in bare economy tests) and `Order::Train` on
/// `Digit1..3` or `Q`/`W`/`E`. Nothing while Ctrl or Cmd is held: `Ctrl+1`
/// assigns a control group.
#[allow(clippy::too_many_arguments)]
pub fn emit_build_commands(
    keys: Res<ButtonInput<KeyCode>>,
    cursor: Res<CursorWorld>,
    content: Res<Content>,
    mut mode: Option<ResMut<CommandMode>>,
    groups: Option<Res<ControlGroups>>,
    time: Option<Res<Time<Real>>>,
    mouse: Option<Res<ButtonInput<MouseButton>>>,
    selected_buildings: Query<(Entity, &Building, Option<&Faction>), With<Selected>>,
    mut queue: ResMut<CommandQueue>,
) {
    if ctrl_held(&keys) {
        return;
    }
    let mid_drag = mouse.is_some_and(|m| drag_under_way(&m));
    // The second tap of a digit that has just recalled a group with a building
    // in it centers the camera, and trains nothing.
    let centers = |slot: usize| match (&groups, &time) {
        (Some(g), Some(t)) => g.is_second_tap(slot, t.elapsed_secs()),
        _ => false,
    };
    let placeable = content
        .buildings
        .iter()
        .enumerate()
        .filter(|(_, b)| !b.dropoff)
        .map(|(i, _)| i);
    for (slot, building) in placeable.enumerate() {
        if PLACE_KEYS.get(slot).is_some_and(|k| keys.just_pressed(*k)) {
            if let Some(m) = mode.as_deref_mut() {
                if !mid_drag {
                    m.build_slot = Some(building);
                    m.attack_move = false;
                }
            } else if let Some(cur) = cursor.0 {
                queue.0.push_back(
                    Order::Place {
                        faction: PLAYER_FACTION,
                        building,
                        pos: cur,
                    }
                    .issued_by(PLAYER_FACTION),
                );
            }
        }
    }

    for (entity, building, faction) in &selected_buildings {
        if !is_friendly(faction) {
            continue;
        }
        let Some(def) = content.buildings.get(building.def) else {
            continue;
        };
        for (slot, unit_id) in def.produces.iter().enumerate() {
            let pressed = (TRAIN_KEYS.get(slot).is_some_and(|k| keys.just_pressed(*k)) && !centers(slot))
                || TRAIN_ALT_KEYS.get(slot).is_some_and(|k| keys.just_pressed(*k));
            if pressed {
                if let Some(unit) = content.unit_index(unit_id) {
                    queue.0.push_back(
                        Order::Train {
                            building: entity,
                            unit,
                        }
                        .issued_by(PLAYER_FACTION),
                    );
                }
            }
        }
    }
}

const GROUP_KEYS: [KeyCode; 9] = [
    KeyCode::Digit1,
    KeyCode::Digit2,
    KeyCode::Digit3,
    KeyCode::Digit4,
    KeyCode::Digit5,
    KeyCode::Digit6,
    KeyCode::Digit7,
    KeyCode::Digit8,
    KeyCode::Digit9,
];

/// The left button has been down since an earlier frame: its release ends that
/// drag or click, and must not become the order of a mode armed meanwhile.
fn drag_under_way(mouse: &ButtonInput<MouseButton>) -> bool {
    mouse.pressed(MouseButton::Left) && !mouse.just_pressed(MouseButton::Left)
}

/// Control groups (`Ctrl+1..9` assign, `1..9` recall unless a
/// selected building trains something with that digit, double-tap centers camera) and `.` idle worker cycle (G1).
#[allow(clippy::too_many_arguments, clippy::type_complexity)]
pub fn control_groups_and_idle(
    keys: Res<ButtonInput<KeyCode>>,
    time: Res<Time<Real>>,
    content: Res<Content>,
    mut groups: Option<ResMut<ControlGroups>>,
    mut idle_cycle: Option<ResMut<IdleWorkerCycle>>,
    selected_q: Query<Entity, With<Selected>>,
    selected_bldgs: Query<(&Building, Option<&Faction>), With<Selected>>,
    selected_friendly: Query<SelectedUnitItem, SelectedFriendlyFilter>,
    alive_pos: Query<&Position>,
    idle_workers: Query<(Entity, &Position, &UnitDefIdx, Option<&Faction>), (Without<GatherTarget>, Without<MoveTarget>)>,
    mut cameras: Query<&mut Transform, With<Camera2d>>,
    mut battle_camera: Option<ResMut<crate::camera::BattleCamera>>,
    mut commands: Commands,
) {
    let ctrl = ctrl_held(&keys);
    // A digit that trains something in a selected building keeps doing that.
    let trains = |slot: usize| {
        slot < TRAIN_KEYS.len()
            && selected_bldgs.iter().any(|(b, f)| {
                is_friendly(f) && content.buildings.get(b.def).is_some_and(|d| d.produces.len() > slot)
            })
    };

    if let Some(groups) = groups.as_deref_mut() {
        for (idx, key) in GROUP_KEYS.iter().enumerate() {
            if !keys.just_pressed(*key) {
                continue;
            }
            if ctrl {
                groups.groups[idx] = selected_friendly
                    .iter()
                    .filter(|(_, f)| is_friendly(*f))
                    .map(|(e, _)| e)
                    .collect();
                continue;
            }
            let now = time.elapsed_secs();
            let double = groups.is_second_tap(idx, now);
            if !double && trains(idx) {
                continue;
            }
            groups.groups[idx].retain(|e| alive_pos.get(*e).is_ok());
            if groups.groups[idx].is_empty() {
                continue;
            }
            clear_selection(&mut commands, &selected_q);
            let mut sum = Vec2::ZERO;
            for &e in &groups.groups[idx] {
                commands.entity(e).insert(Selected);
                if let Ok(p) = alive_pos.get(e) {
                    sum += p.0;
                }
            }
            groups.last_group = Some(idx);
            groups.last_time = now;
            if double {
                let c = sum / groups.groups[idx].len() as f32;
                if let Ok(mut tf) = cameras.single_mut() {
                    tf.translation.x = c.x;
                    tf.translation.y = c.y;
                    if let Some(cam) = battle_camera.as_deref_mut() {
                        cam.user_moved = true;
                    }
                }
            }
        }
    }

    if keys.just_pressed(KeyCode::Period) {
        let mut workers: Vec<(Entity, Vec2)> = idle_workers
            .iter()
            .filter(|(_, _, def, f)| {
                is_friendly(*f) && content.units.get(def.0).is_some_and(|u| u.gathers)
            })
            .map(|(e, p, _, _)| (e, p.0))
            .collect();
        workers.sort_unstable_by_key(|(e, _)| e.to_bits());
        if !workers.is_empty() {
            let pick_idx = match idle_cycle.as_deref_mut() {
                Some(cy) => {
                    let i = cy.0 % workers.len();
                    cy.0 = (cy.0 + 1) % workers.len();
                    i
                }
                None => 0,
            };
            let (e, pos) = workers[pick_idx];
            clear_selection(&mut commands, &selected_q);
            commands.entity(e).insert(Selected);
            if let Ok(mut tf) = cameras.single_mut() {
                tf.translation.x = pos.x;
                tf.translation.y = pos.y;
                if let Some(cam) = battle_camera.as_deref_mut() {
                    cam.user_moved = true;
                }
            }
        }
    }
}

/// The pre-match nation pick (C2): arrows cycle your nation and the
/// opponent's, E toggles the economy (C3), Enter starts.
pub fn pick_nations(
    keys: Res<ButtonInput<KeyCode>>,
    content: Res<Content>,
    mut pick: ResMut<NationPick>,
) {
    if pick.phase != PickPhase::Picking {
        return;
    }
    let n = content.nations.len();
    for (key, opponent, forward) in [
        (NATION_PREV_KEY, false, false),
        (NATION_NEXT_KEY, false, true),
        (OPPONENT_PREV_KEY, true, false),
        (OPPONENT_NEXT_KEY, true, true),
    ] {
        if keys.just_pressed(key) {
            let side = if opponent { &mut pick.opponent } else { &mut pick.player };
            *side = cycle_nation(*side, n, forward);
        }
    }
    if keys.just_pressed(ECONOMY_KEY) {
        pick.economy = toggle_economy(&content, pick.economy);
    }
    if keys.just_pressed(START_KEY) {
        pick.phase = PickPhase::Chosen;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn test_app() -> App {
        let mut app = App::new();
        app.add_plugins(MinimalPlugins)
            .init_resource::<ButtonInput<MouseButton>>()
            .init_resource::<ButtonInput<KeyCode>>()
            .init_resource::<CursorWorld>()
            .init_resource::<DragState>()
            .init_resource::<ClickTracker>()
            .init_resource::<CommandMode>()
            .init_resource::<ControlGroups>()
            .init_resource::<IdleWorkerCycle>()
            .init_resource::<CommandQueue>()
            .insert_resource(Content::load_default().unwrap())
            .init_resource::<Stockpiles>()
            .add_systems(
                Update,
                (selection, emit_commands, emit_build_commands, control_groups_and_idle).chain(),
            );
        app
    }

    fn click_left(app: &mut App, pos: Vec2) {
        let mut mouse = app.world_mut().resource_mut::<ButtonInput<MouseButton>>();
        mouse.clear();
        mouse.press(MouseButton::Left);
        mouse.release(MouseButton::Left);
        app.world_mut().resource_mut::<CursorWorld>().0 = Some(pos);
        app.update();
        app.world_mut().resource_mut::<ButtonInput<MouseButton>>().clear();
    }

    fn click_right(app: &mut App, pos: Vec2) {
        let mut mouse = app.world_mut().resource_mut::<ButtonInput<MouseButton>>();
        mouse.clear();
        mouse.press(MouseButton::Right);
        mouse.release(MouseButton::Right);
        app.world_mut().resource_mut::<CursorWorld>().0 = Some(pos);
        app.update();
        app.world_mut().resource_mut::<ButtonInput<MouseButton>>().clear();
    }

    #[test]
    fn box_drag_and_double_click_ignore_enemy_units() {
        let mut app = test_app();
        let c = app.world().resource::<Content>().clone();
        let s_def = c.unit_index("sentinel").unwrap();
        let mine = app
            .world_mut()
            .spawn((Position(Vec2::ZERO), UnitKind::Scout, UnitDefIdx(s_def), Faction::A, Selectable))
            .id();
        let foe = app
            .world_mut()
            .spawn((Position(Vec2::new(20.0, 0.0)), UnitKind::Scout, UnitDefIdx(s_def), Faction::B, Selectable))
            .id();

        // Box drag over both.
        app.world_mut().resource_mut::<ButtonInput<MouseButton>>().press(MouseButton::Left);
        app.world_mut().resource_mut::<CursorWorld>().0 = Some(Vec2::new(-50.0, -50.0));
        app.update();
        let mut mouse = app.world_mut().resource_mut::<ButtonInput<MouseButton>>();
        mouse.clear();
        mouse.release(MouseButton::Left);
        app.world_mut().resource_mut::<CursorWorld>().0 = Some(Vec2::new(50.0, 50.0));
        app.update();
        app.world_mut().resource_mut::<ButtonInput<MouseButton>>().clear();

        assert!(app.world().get::<Selected>(mine).is_some());
        assert!(app.world().get::<Selected>(foe).is_none());

        // Double click friendly -> still excludes enemy.
        click_left(&mut app, Vec2::ZERO);
        click_left(&mut app, Vec2::ZERO);
        assert!(app.world().get::<Selected>(mine).is_some());
        assert!(app.world().get::<Selected>(foe).is_none());
    }

    #[test]
    fn right_click_enemy_issues_attack_target_order() {
        let mut app = test_app();
        let c = app.world().resource::<Content>().clone();
        let b_def = c.unit_index("bulwark").unwrap();
        let mine = app
            .world_mut()
            .spawn((Position(Vec2::ZERO), UnitKind::Soldier, UnitDefIdx(b_def), Faction::A, Selectable, Selected))
            .id();
        let foe = app
            .world_mut()
            .spawn((Position(Vec2::new(120.0, 0.0)), UnitKind::Soldier, UnitDefIdx(b_def), Faction::B, Selectable))
            .id();

        click_right(&mut app, Vec2::new(120.0, 0.0));
        let cmd = app.world().resource::<CommandQueue>().0.front().unwrap();
        assert!(matches!(cmd.order(), Order::AttackTarget { units, target } if units == &[mine] && *target == foe));
    }

    #[test]
    fn attack_move_mode_left_click_emits_attack_move_and_clears_mode() {
        let mut app = test_app();
        let c = app.world().resource::<Content>().clone();
        let b_def = c.unit_index("bulwark").unwrap();
        let mine = app
            .world_mut()
            .spawn((Position(Vec2::ZERO), UnitKind::Soldier, UnitDefIdx(b_def), Faction::A, Selectable, Selected))
            .id();

        app.world_mut().resource_mut::<ButtonInput<KeyCode>>().press(KeyCode::KeyA);
        app.update();
        app.world_mut().resource_mut::<ButtonInput<KeyCode>>().clear();
        assert!(app.world().resource::<CommandMode>().attack_move);

        click_left(&mut app, Vec2::new(250.0, 40.0));
        assert!(!app.world().resource::<CommandMode>().attack_move);
        let cmd = app.world().resource::<CommandQueue>().0.front().unwrap();
        assert!(matches!(cmd.order(), Order::AttackMove { units, dest } if units == &[mine] && *dest == Vec2::new(250.0, 40.0)));
    }

    #[test]
    fn build_ghost_places_on_left_click_and_cancels_on_escape() {
        let mut app = test_app();
        app.world_mut().resource_mut::<ButtonInput<KeyCode>>().press(PLACE_KEYS[0]);
        app.update();
        app.world_mut().resource_mut::<ButtonInput<KeyCode>>().reset_all();
        assert!(app.world().resource::<CommandMode>().build_slot.is_some());

        app.world_mut().resource_mut::<ButtonInput<KeyCode>>().press(KeyCode::Escape);
        app.update();
        app.world_mut().resource_mut::<ButtonInput<KeyCode>>().reset_all();
        assert!(app.world().resource::<CommandMode>().build_slot.is_none());

        app.world_mut().resource_mut::<ButtonInput<KeyCode>>().press(PLACE_KEYS[0]);
        app.update();
        app.world_mut().resource_mut::<ButtonInput<KeyCode>>().reset_all();
        assert!(app.world().resource::<CommandMode>().build_slot.is_some(), "re-entering build mode failed");
        click_left(&mut app, Vec2::new(-200.0, 100.0));
        assert!(app.world().resource::<CommandMode>().build_slot.is_none());
        let cmd = app.world().resource::<CommandQueue>().0.front().expect("Order::Place missing");
        assert!(matches!(cmd.order(), Order::Place { pos, .. } if *pos == Vec2::new(-200.0, 100.0)));
    }

    #[test]
    fn control_groups_save_and_recall_alive_units() {
        let mut app = test_app();
        let u = app
            .world_mut()
            .spawn((Position(Vec2::new(30.0, 0.0)), UnitKind::Soldier, Faction::A, Selectable, Selected))
            .id();

        let mut keys = app.world_mut().resource_mut::<ButtonInput<KeyCode>>();
        keys.press(KeyCode::ControlLeft);
        keys.press(KeyCode::Digit1);
        app.update();
        app.world_mut().resource_mut::<ButtonInput<KeyCode>>().reset_all();

        app.world_mut().entity_mut(u).remove::<Selected>();
        app.world_mut().resource_mut::<ButtonInput<KeyCode>>().press(KeyCode::Digit1);
        app.update();
        assert!(
            app.world().get::<Selected>(u).is_some(),
            "groups[0]={:?}",
            app.world().resource::<ControlGroups>().groups[0]
        );
    }

    /// A-click and the build ghost order on a left click. Before the match has
    /// started and after it is decided nothing drains the queue, so they are
    /// off; selecting is not.
    #[test]
    fn a_click_orders_nothing_before_the_start_or_after_the_end() {
        for (phase, over, queued) in [
            (PickPhase::Picking, false, 0),
            (PickPhase::Playing, false, 2),
            (PickPhase::Playing, true, 0),
        ] {
            let mut app = test_app();
            let mut pick = NationPick::for_content(app.world().resource::<Content>());
            pick.phase = phase;
            app.insert_resource(pick);
            let state = if over { decided() } else { MatchState::default() };
            app.insert_resource(state);
            let mine = app
                .world_mut()
                .spawn((Position(Vec2::ZERO), UnitKind::Scout, UnitDefIdx(0), Faction::A, Selectable))
                .id();
            click_left(&mut app, Vec2::ZERO);
            assert!(app.world().get::<Selected>(mine).is_some(), "selecting works: {phase:?}, over {over}");

            // A, then a click on empty ground.
            app.world_mut().resource_mut::<ButtonInput<KeyCode>>().press(KeyCode::KeyA);
            app.update();
            let mut keys = app.world_mut().resource_mut::<ButtonInput<KeyCode>>();
            keys.release(KeyCode::KeyA);
            keys.clear();
            click_left(&mut app, Vec2::new(900.0, 900.0));
            // A ghost already up, then a click.
            app.world_mut().resource_mut::<CommandMode>().build_slot = Some(1);
            click_left(&mut app, Vec2::new(900.0, 900.0));
            let n = app.world().resource::<CommandQueue>().0.len();
            assert_eq!(n, queued, "{phase:?}, over {over}");
        }
    }

    fn decided() -> MatchState {
        let mut state = MatchState::default();
        state.conclude(Some(Faction::A));
        state
    }

    /// Ctrl or Cmd with a key is the system's or a control group's, never an
    /// order: not Stop, not attack-move.
    #[test]
    fn a_or_s_with_ctrl_or_cmd_orders_nothing() {
        for (held, armed, queued) in [(None, true, 1), (Some(KeyCode::ControlLeft), false, 0), (Some(KeyCode::SuperLeft), false, 0)] {
            let mut app = test_app();
            app.world_mut().spawn((Position(Vec2::ZERO), UnitKind::Scout, UnitDefIdx(0), Faction::A, Selectable, Selected));
            let mut keys = app.world_mut().resource_mut::<ButtonInput<KeyCode>>();
            if let Some(k) = held {
                keys.press(k);
            }
            keys.press(KeyCode::KeyA);
            app.update();
            assert_eq!(app.world().resource::<CommandMode>().attack_move, armed, "{held:?}+A");
            let mut keys = app.world_mut().resource_mut::<ButtonInput<KeyCode>>();
            keys.clear();
            keys.press(KeyCode::KeyS);
            app.update();
            assert_eq!(app.world().resource::<CommandQueue>().0.len(), queued, "{held:?}+S");
        }
    }

    /// `.` offers workers with nothing to do, not one on its way somewhere.
    #[test]
    fn the_idle_key_skips_a_walking_worker() {
        let mut app = test_app();
        let worker = app.world().resource::<Content>().unit_index("worker").unwrap();
        let mut spawn = |x: f32| app.world_mut().spawn((Position(Vec2::new(x, 0.0)), UnitDefIdx(worker), Faction::A)).id();
        let (walking, idle) = (spawn(0.0), spawn(50.0));
        app.world_mut().entity_mut(walking).insert(MoveTarget(Vec2::X));
        for _ in 0..2 {
            let mut keys = app.world_mut().resource_mut::<ButtonInput<KeyCode>>();
            keys.release(KeyCode::Period);
            keys.clear();
            keys.press(KeyCode::Period);
            app.update();
            assert!(app.world().get::<Selected>(idle).is_some());
            assert!(app.world().get::<Selected>(walking).is_none());
        }
    }

    /// The second tap of a group with an HQ in it centers on it, and the HQ it
    /// has just selected does not take the tap for a training order.
    #[test]
    fn double_tapping_a_group_with_a_building_trains_nothing() {
        let mut app = test_app();
        let hq = app.world().resource::<Content>().buildings.iter().position(|b| b.id == "hq").unwrap();
        let at = Vec2::new(300.0, 40.0);
        let hq = app.world_mut().spawn((Position(at), Building { def: hq }, Faction::A, Selectable)).id();
        let camera = app.world_mut().spawn((Camera2d, Transform::default())).id();
        app.world_mut().resource_mut::<ControlGroups>().groups[0] = vec![hq];
        for _ in 0..2 {
            let mut keys = app.world_mut().resource_mut::<ButtonInput<KeyCode>>();
            keys.press(KeyCode::Digit1);
            app.update();
            let mut keys = app.world_mut().resource_mut::<ButtonInput<KeyCode>>();
            keys.release(KeyCode::Digit1);
            keys.clear();
        }
        assert!(app.world().resource::<CommandQueue>().0.is_empty());
        assert_eq!(app.world().get::<Transform>(camera).unwrap().translation.truncate(), at);
    }

    /// A or a build key in the middle of a box drag does not turn its release
    /// into an order.
    #[test]
    fn a_mode_key_during_a_drag_leaves_the_drag_a_selection() {
        for key in [KeyCode::KeyA, PLACE_KEYS[0]] {
            let mut app = test_app();
            let unit = app
                .world_mut()
                .spawn((Position(Vec2::ZERO), UnitKind::Scout, UnitDefIdx(0), Faction::A, Selectable, Selected))
                .id();
            app.world_mut().resource_mut::<CursorWorld>().0 = Some(Vec2::splat(-50.0));
            app.world_mut().resource_mut::<ButtonInput<MouseButton>>().press(MouseButton::Left);
            app.update();
            app.world_mut().resource_mut::<ButtonInput<MouseButton>>().clear();
            app.world_mut().resource_mut::<ButtonInput<KeyCode>>().press(key);
            app.update();
            app.world_mut().resource_mut::<ButtonInput<KeyCode>>().clear();
            app.world_mut().resource_mut::<CursorWorld>().0 = Some(Vec2::splat(50.0));
            app.world_mut().resource_mut::<ButtonInput<MouseButton>>().release(MouseButton::Left);
            app.update();
            assert!(app.world().resource::<CommandQueue>().0.is_empty(), "{key:?} made it an order");
            assert!(app.world().get::<Selected>(unit).is_some());
        }
    }

    /// Right-clicking an enemy with the army and a worker selected sends the
    /// army; the worker keeps its job. A worker alone just walks there.
    #[test]
    fn an_attack_order_leaves_the_workers_out() {
        let mut app = test_app();
        let c = app.world().resource::<Content>();
        let (worker, ripper) = (c.unit_index("worker").unwrap(), c.unit_index("ripper").unwrap());
        let mut spawn = |x: f32, unit, side| {
            app.world_mut()
                .spawn((Position(Vec2::new(x, 0.0)), UnitKind::Scout, UnitDefIdx(unit), side, Selectable))
                .id()
        };
        let (w, r, foe) = (spawn(0.0, worker, Faction::A), spawn(50.0, ripper, Faction::A), spawn(300.0, ripper, Faction::B));
        app.world_mut().entity_mut(w).insert(Selected);
        app.world_mut().entity_mut(r).insert(Selected);
        app.world_mut().resource_mut::<CursorWorld>().0 = Some(Vec2::new(300.0, 0.0));
        let right_click = |app: &mut App| {
            app.world_mut().resource_mut::<ButtonInput<MouseButton>>().press(MouseButton::Right);
            app.update();
            let mut mouse = app.world_mut().resource_mut::<ButtonInput<MouseButton>>();
            mouse.release(MouseButton::Right);
            mouse.clear();
            let mut queue = app.world_mut().resource_mut::<CommandQueue>();
            let order = queue.0.front().expect("an order").order().clone();
            *queue = CommandQueue::default();
            order
        };
        match right_click(&mut app) {
            Order::AttackTarget { units, target } => assert_eq!((units, target), (vec![r], foe)),
            other => panic!("{other:?}"),
        }
        app.world_mut().entity_mut(r).remove::<Selected>();
        assert!(matches!(right_click(&mut app), Order::MoveTo { .. }));
    }
}
