//! `cargo run -- showcase`: one real battle that has the Ley-Warden in it, to
//! look at the units drawn from sprite sheets. A General is only fielded in a
//! campaign battle, which takes some rounds to reach; this starts in one, on
//! the campaign's own battle rules, view and sim.
//!
//! The player commands the Aetherkin on the left, the Ley-Warden at the top
//! rank. House's AI plays the right, with a Ley-Warden of its own, unranked,
//! beside its General, so both looks are on the field. The camera starts close
//! on the player's Ley-Warden; Z switches to the campaign's battle zoom.

use bevy::prelude::*;

use crate::campaign::CampaignContent;
use crate::campaign_view::{add_battle_view, BATTLE_SCALE};
use crate::client::PLAYER_FACTION;
use crate::headless::{populate, MatchSettings};
use crate::sim::battle::{AuraRank, BattleSetup, BattleState, General, Roster};
use crate::sim::economy::UnitDefIdx;
use crate::sim::{AiCommanders, CommandQueue, Content, Faction, Order, Position};

const OPPONENT: Faction = Faction::B;
const SEED: u64 = 1;

/// The showcase's battle: both sides' armies and no buildings.
pub fn showcase_settings(content: &Content, campaign: &CampaignContent) -> MatchSettings {
    let top = campaign.ranks.last().expect("the campaign has a rank 0");
    let rank = AuraRank {
        radius_milli: top.radius_milli(),
        extra_factor: top.extra_factor,
    };
    let army = |units: &[(&str, usize)]| {
        units
            .iter()
            .flat_map(|(id, n)| std::iter::repeat_n(*id, *n))
            .fold(Roster::default(), |r, id| r.unit(id))
    };
    let setup = BattleSetup::default()
        .with_ranked_general(PLAYER_FACTION, "general_focus", Some(rank))
        .with_general(OPPONENT, "general_synthesis")
        .with_general(OPPONENT, "general_focus")
        .with_roster(PLAYER_FACTION, army(&[("bulwark", 2), ("sentinel", 2)]))
        .with_roster(OPPONENT, army(&[("bulwark", 2)]));
    let nation = |id: &str| content.nations.iter().find(|n| n.id == id).map(|n| n.id.clone());
    let mut settings = MatchSettings::default().with_seed(SEED).with_battle(setup);
    settings.nations = [nation("aetherkin"), nation("house")];
    settings
}

/// Put the showcase's battle on `world`, the opponent played by its AI.
pub fn field_showcase(world: &mut World) {
    let content = world.resource::<Content>().clone();
    let campaign = CampaignContent::shipped_with_diplomacy(&content)
        .unwrap_or_else(|e| panic!("the campaign does not load: {e}"));
    let settings = showcase_settings(&content, &campaign);
    let strategy = content
        .nations
        .iter()
        .find(|n| n.id == "house")
        .map_or(content.default_strategy.clone(), |n| n.strategy.clone());
    let commanders = AiCommanders::matchup(&content, SEED, &[(OPPONENT, strategy.as_str())])
        .unwrap_or_else(|e| panic!("a nation's strategy the content refuses: {e}"));
    populate(world, &settings, commanders).unwrap_or_else(|e| panic!("the showcase battle is refused: {e}"));
}

/// The showcase in a window.
pub fn build_showcase_app() -> App {
    let content = Content::load_default().expect("assets/data/*.ron load");
    let mut app = App::new();
    app.add_plugins(DefaultPlugins)
        .insert_resource(Time::<Fixed>::from_hz(60.0))
        .insert_resource(content)
        .init_resource::<CommandQueue>()
        .insert_resource(FollowWarden(true))
        .insert_resource(ShowcaseSpeed(1));
    crate::add_sim_systems(&mut app, FixedUpdate);
    add_battle_view(&mut app);
    app.add_systems(Startup, spawn_showcase_view).add_systems(
        Update,
        (
            retreat_key.run_if(crate::sim::victory::match_running),
            toggle_pause,
            cycle_speed,
            follow_or_overview.after(crate::camera::BattleCameraSet),
            show_result,
        ),
    );
    add_restart(&mut app);
    field_showcase(app.world_mut());
    app
}

/// How much closer than a battle's own zoom the close-up is.
const CLOSE_UP: f32 = 0.3;
/// How fast the clock runs, not how long a tick is: the sim steps by the
/// tick's length, so another length is another battle (F-105).
const PACES: [f32; 3] = [0.5, 1.0, 2.0];
const PACE_LABELS: [&str; 3] = ["0.5×", "1×", "2×"];

#[derive(Resource)]
struct FollowWarden(bool);

#[derive(Resource)]
struct ShowcaseSpeed(usize);

/// Z toggles close-up follow on the Ley-Warden vs battle overview. Any manual
/// pan/zoom input automatically hands camera control to the player.
fn follow_or_overview(
    keys: Res<ButtonInput<KeyCode>>,
    mut follow: ResMut<FollowWarden>,
    cam_cfg: Option<ResMut<crate::camera::BattleCamera>>,
    content: Res<Content>,
    generals: Query<(&UnitDefIdx, &Faction, &Position), With<General>>,
    mut camera: Single<(&mut Transform, &mut Projection), With<Camera2d>>,
) {
    if let Some(mut cam) = cam_cfg.filter(|c| c.user_moved) {
        cam.user_moved = false;
        follow.0 = false;
    }
    let toggled = keys.just_pressed(KeyCode::KeyZ);
    if toggled {
        follow.0 = !follow.0;
    }
    let (transform, projection) = &mut *camera;
    if toggled {
        if let Projection::Orthographic(o) = &mut **projection {
            o.scale = if follow.0 { BATTLE_SCALE * CLOSE_UP } else { BATTLE_SCALE };
        }
        if !follow.0 {
            transform.translation.x = 0.0;
            transform.translation.y = 0.0;
        }
    }
    if follow.0 {
        let focus = content.general_index("general_focus");
        if let Some((_, _, at)) = generals.iter().find(|(u, f, _)| Some(u.0) == focus && **f == PLAYER_FACTION) {
            transform.translation.x = at.0.x;
            transform.translation.y = at.0.y;
        }
    }
}

fn toggle_pause(
    keys: Res<ButtonInput<KeyCode>>,
    mut gate: ResMut<crate::sim::TickGate>,
) {
    if keys.just_pressed(KeyCode::Space) {
        let open = gate.is_open();
        gate.set(!open);
    }
}

fn cycle_speed(
    keys: Res<ButtonInput<KeyCode>>,
    mut speed: ResMut<ShowcaseSpeed>,
    mut clock: ResMut<Time<Virtual>>,
) {
    let mut idx = speed.0;
    if keys.just_pressed(KeyCode::BracketLeft) {
        idx = idx.saturating_sub(1);
    } else if keys.just_pressed(KeyCode::BracketRight) {
        idx = (idx + 1).min(PACES.len() - 1);
    } else {
        return;
    }
    if idx != speed.0 {
        speed.0 = idx;
        clock.set_relative_speed(PACES[idx]);
    }
}

/// R works between the frames' own schedules. In `Update`, another system may
/// have queued a change to a unit that the restart then removes, which is a
/// panic when the change is applied (F-105).
fn add_restart(app: &mut App) {
    app.add_systems(
        RunFixedMainLoop,
        restart_showcase.in_set(RunFixedMainLoopSystems::BeforeFixedMainLoop),
    );
}

/// R: cleanly restart the showcase battle without relaunching the app.
fn restart_showcase(world: &mut World) {
    let pressed = world
        .get_resource::<ButtonInput<KeyCode>>()
        .is_some_and(|k| k.just_pressed(KeyCode::KeyR));
    if !pressed {
        return;
    }
    let gone: Vec<Entity> = world
        .query_filtered::<Entity, Or<(With<Position>, With<crate::sim::SimId>)>>()
        .iter(world)
        .collect();
    for e in gone {
        world.despawn(e);
    }
    crate::unit_sprites::clear(world);
    crate::base_sprites::clear(world);
    crate::battle_fx::clear(world);
    crate::fx_sprites::clear(world);
    crate::camera::clear_shake(world);
    crate::client::reset_battle_input(world);
    world.remove_resource::<BattleState>();
    world.remove_resource::<crate::sim::battle::AuraField>();
    world.remove_resource::<crate::sim::ai::BattleAiJournal>();
    world.remove_resource::<crate::sim::nation::NationRules>();
    world.remove_resource::<crate::sim::three::ThreeEconomy>();
    world.insert_resource(crate::sim::MatchState::default());
    world.insert_resource(CommandQueue::default());
    world.insert_resource(crate::sim::replay::SimIds::default());
    world.insert_resource(crate::sim::combat::Casualties::default());
    world.insert_resource(crate::sim::economy::Produced::default());
    field_showcase(world);
    if let Some(mut gate) = world.get_resource_mut::<crate::sim::TickGate>() {
        gate.open();
    }
    if let Some(mut clock) = world.get_resource_mut::<Time<Virtual>>() {
        clock.set_relative_speed(1.0);
    }
    if let Some(mut speed) = world.get_resource_mut::<ShowcaseSpeed>() {
        speed.0 = 1;
    }
    if let Some(mut follow) = world.get_resource_mut::<FollowWarden>() {
        follow.0 = true;
    }
    if let Some(mut cam) = world.get_resource_mut::<crate::camera::BattleCamera>() {
        cam.user_moved = false;
        cam.drag_anchor = None;
    }
    for mut projection in world.query_filtered::<&mut Projection, With<Camera2d>>().iter_mut(world) {
        if let Projection::Orthographic(o) = &mut *projection {
            o.scale = BATTLE_SCALE * CLOSE_UP;
        }
    }
}

#[derive(Component)]
struct ShowcasePanel;

fn spawn_showcase_view(mut commands: Commands) {
    commands.spawn((
        Camera2d,
        Projection::Orthographic(OrthographicProjection {
            scale: BATTLE_SCALE * CLOSE_UP,
            ..OrthographicProjection::default_2d()
        }),
    ));
    commands.spawn((
        Text::new(""),
        Node {
            position_type: PositionType::Absolute,
            left: Val::Px(10.0),
            top: Val::Px(10.0),
            ..default()
        },
        ShowcasePanel,
    ));
}

fn retreat_key(keys: Res<ButtonInput<KeyCode>>, mut queue: ResMut<CommandQueue>) {
    if keys.just_pressed(KeyCode::KeyT) {
        queue
            .0
            .push_back(Order::Retreat { faction: PLAYER_FACTION }.issued_by(PLAYER_FACTION));
    }
}

fn show_result(
    battle: Res<BattleState>,
    speed: Res<ShowcaseSpeed>,
    gate: Res<crate::sim::TickGate>,
    mut panel: Query<&mut Text, With<ShowcasePanel>>,
) {
    let result = battle.result().map(|r| match r.winner {
        Some(f) if f == PLAYER_FACTION => "\n\nYou won. Press R to replay.",
        Some(_) => "\n\nYou lost. Press R to replay.",
        None => "\n\nBoth sides lost. Press R to replay.",
    });
    let state_label = if gate.is_open() {
        PACE_LABELS[speed.0]
    } else {
        "PAUSED"
    };
    let text = format!(
        "Showcase: Ley-Warden + Bulwarks  [{state_label}]\n\
         Drag: select  Right-click: move/focus  A+Click: attack-move  S: stop\n\
         Arrows/Wheel: pan/zoom  Z: follow/far  Space: pause  [/]: speed  T: retreat  R: restart{}",
        result.unwrap_or("")
    );
    for mut t in &mut panel {
        if t.0 != text {
            t.0 = text.clone();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::sim::AttackCooldown;

    /// The battle the user opens shows what it is for: with the player giving
    /// no orders, both Ley-Wardens are fielded and the player's lands several
    /// blows. (Bulwarks hit weakly; Rippers fell him before he strikes.)
    #[test]
    fn the_showcase_fields_both_ley_wardens_and_the_players_fights() {
        let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("assets/data");
        let content = Content::load_from_dir(&dir).unwrap();
        let idx = content.general_index("general_focus").unwrap();
        let mut app = App::new();
        app.add_plugins(MinimalPlugins)
            .insert_resource(Time::<Fixed>::from_hz(60.0))
            .insert_resource(content);
        crate::add_sim_systems(&mut app, Update);
        field_showcase(app.world_mut());
        let mut wardens =
            app.world_mut().query_filtered::<(&UnitDefIdx, &Faction, Option<&AttackCooldown>), With<General>>();
        assert_eq!(wardens.iter(app.world()).filter(|(u, ..)| u.0 == idx).count(), 2);
        let (mut blows, mut before) = (0, 0);
        for _ in 0..60 * 60 {
            crate::headless::step(&mut app);
            let his = wardens.iter(app.world()).find(|(u, f, _)| u.0 == idx && **f == PLAYER_FACTION);
            let Some((_, _, cooldown)) = his else { break };
            let now = cooldown.map_or(0, |c| c.0);
            blows += usize::from(now > before);
            before = now;
        }
        let tick = app.world().resource::<crate::MatchState>().tick();
        assert!(blows >= 3, "{blows} blows by tick {tick}");
    }

    #[test]
    fn showcase_restart_resets_battle_cleanly() {
        let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("assets/data");
        let content = Content::load_from_dir(&dir).unwrap();
        let mut app = App::new();
        app.add_plugins(MinimalPlugins)
            .insert_resource(Time::<Fixed>::from_hz(60.0))
            .insert_resource(content)
            .init_resource::<ButtonInput<KeyCode>>()
            .init_resource::<CommandQueue>()
            .insert_resource(FollowWarden(false))
            .insert_resource(ShowcaseSpeed(2));
        crate::add_sim_systems(&mut app, Update);
        add_restart(&mut app);
        field_showcase(app.world_mut());

        for _ in 0..30 {
            crate::headless::step(&mut app);
        }
        assert!(app.world().resource::<crate::MatchState>().tick() >= 30);
        app.world_mut().resource_mut::<Time<Virtual>>().set_relative_speed(2.0);
        app.insert_resource(crate::client::CommandMode { attack_move: true, build_slot: None });

        app.world_mut().resource_mut::<ButtonInput<KeyCode>>().press(KeyCode::KeyR);
        app.update();
        assert!(
            app.world().resource::<crate::MatchState>().tick() <= 1,
            "expected reset tick <= 1, got {}",
            app.world().resource::<crate::MatchState>().tick()
        );
        assert_eq!(app.world().resource::<ShowcaseSpeed>().0, 1);
        assert_eq!(app.world().resource::<Time<Virtual>>().relative_speed(), 1.0);
        assert_eq!(*app.world().resource::<crate::client::CommandMode>(), crate::client::CommandMode::default());
        assert!(app.world().resource::<FollowWarden>().0);
    }

    /// The showcase from R to its `frames`-th frame of 1/60 s, with `key`
    /// pressed on the first. Returns the hash of every tick played.
    fn played_with(key: Option<KeyCode>, frames: u32) -> Vec<u64> {
        use bevy::time::TimeUpdateStrategy;
        use std::time::Duration;

        let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("assets/data");
        let mut app = App::new();
        app.add_plugins(MinimalPlugins)
            .insert_resource(Time::<Fixed>::from_hz(60.0))
            .insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(1.0 / 60.0)))
            .insert_resource(Content::load_from_dir(&dir).unwrap())
            .init_resource::<ButtonInput<KeyCode>>()
            .insert_resource(crate::sim::replay::StateHashLog::default())
            .insert_resource(ShowcaseSpeed(1));
        crate::add_sim_systems(&mut app, FixedUpdate);
        app.add_systems(Update, cycle_speed);
        field_showcase(app.world_mut());
        let tick_length = app.world().resource::<Time<Fixed>>().timestep();
        if let Some(key) = key {
            app.world_mut().resource_mut::<ButtonInput<KeyCode>>().press(key);
        }
        for _ in 0..frames {
            app.update();
            app.world_mut().resource_mut::<ButtonInput<KeyCode>>().clear();
        }
        assert_eq!(app.world().resource::<Time<Fixed>>().timestep(), tick_length, "{key:?} changed the tick");
        app.world().resource::<crate::sim::replay::StateHashLog>().0.clone()
    }

    /// `[` and `]` change how fast the battle is shown and nothing about it:
    /// half and twice the ticks in the same time, each tick the same.
    #[test]
    fn the_speed_keys_change_the_pace_and_not_the_battle() {
        let normal = played_with(None, 2_400);
        let half = played_with(Some(KeyCode::BracketLeft), 2_400);
        let double = played_with(Some(KeyCode::BracketRight), 1_200);
        let about = |n: usize, want: usize| n.abs_diff(want) <= 3;
        assert!(about(normal.len(), 2_400), "{} ticks at 1x", normal.len());
        assert!(about(half.len(), 1_200), "{} ticks at 0.5x", half.len());
        assert!(about(double.len(), 2_400), "{} ticks at 2x", double.len());
        for (name, other) in [("0.5x", &half), ("2x", &double)] {
            let at = normal.iter().zip(other).position(|(a, b)| a != b);
            assert_eq!(at, None, "{name} plays another battle");
        }
    }

    /// Double-tapping a control group takes the camera to it and leaves it
    /// there, though the showcase was following the Ley-Warden.
    #[test]
    fn a_double_tapped_group_takes_the_camera_from_the_follow() {
        use crate::client::{ControlGroups, CursorWorld};

        let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("assets/data");
        let mut app = App::new();
        app.add_plugins(MinimalPlugins)
            .insert_resource(Content::load_from_dir(&dir).unwrap())
            .init_resource::<ButtonInput<KeyCode>>()
            .init_resource::<ButtonInput<MouseButton>>()
            .add_message::<bevy::input::mouse::MouseWheel>()
            .init_resource::<CursorWorld>()
            .init_resource::<ControlGroups>()
            .init_resource::<crate::camera::BattleCamera>()
            .insert_resource(FollowWarden(true))
            .add_systems(
                Update,
                // The group first: what it says must outlast the camera's turn.
                (
                    crate::input::control_groups_and_idle,
                    crate::camera::pan_and_zoom_camera,
                    follow_or_overview,
                )
                    .chain(),
            );
        field_showcase(app.world_mut());
        let camera = app
            .world_mut()
            .spawn((Camera2d, Projection::Orthographic(OrthographicProjection::default_2d())))
            .id();
        let sentinel = app.world().resource::<Content>().unit_index("sentinel").unwrap();
        let world = app.world_mut();
        let (unit, at) = world
            .query::<(Entity, &UnitDefIdx, &Faction, &Position)>()
            .iter(world)
            .find(|(_, u, f, _)| u.0 == sentinel && **f == PLAYER_FACTION)
            .map(|(e, _, _, p)| (e, p.0))
            .unwrap();
        world.resource_mut::<ControlGroups>().groups[4] = vec![unit];
        let camera_at = |app: &App| app.world().get::<Transform>(camera).unwrap().translation.truncate();
        app.update();
        assert!(camera_at(&app).distance(at) > 10.0, "it follows the Warden, not the unit");
        for _ in 0..2 {
            app.world_mut().resource_mut::<ButtonInput<KeyCode>>().press(KeyCode::Digit5);
            app.update();
            let mut keys = app.world_mut().resource_mut::<ButtonInput<KeyCode>>();
            keys.release(KeyCode::Digit5);
            keys.clear();
        }
        for _ in 0..3 {
            app.update();
            assert!(camera_at(&app).distance(at) < 1.0, "{} is not {at}", camera_at(&app));
        }
    }

    /// The showcase with its whole view, without a window.
    fn viewed() -> App {
        let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("assets/data");
        let mut app = App::new();
        app.add_plugins(MinimalPlugins)
            .insert_resource(Time::<Fixed>::from_hz(60.0))
            .insert_resource(bevy::time::TimeUpdateStrategy::ManualDuration(
                std::time::Duration::from_secs_f64(1.0 / 60.0),
            ))
            .insert_resource(Content::load_from_dir(&dir).unwrap())
            .init_resource::<ButtonInput<KeyCode>>()
            .init_resource::<ButtonInput<MouseButton>>()
            .add_message::<bevy::input::mouse::MouseWheel>()
            .init_resource::<Assets<Image>>()
            .init_resource::<Assets<bevy::gizmos::GizmoAsset>>()
            .init_gizmo_group::<DefaultGizmoConfigGroup>()
            .insert_resource(FollowWarden(true))
            .insert_resource(ShowcaseSpeed(1));
        crate::add_sim_systems(&mut app, FixedUpdate);
        add_battle_view(&mut app);
        app.add_systems(Startup, spawn_showcase_view)
            .add_systems(Update, follow_or_overview.after(crate::camera::BattleCameraSet));
        add_restart(&mut app);
        field_showcase(app.world_mut());
        app
    }

    fn tap(app: &mut App, key: KeyCode) {
        app.world_mut().resource_mut::<ButtonInput<KeyCode>>().press(key);
        app.update();
        let mut keys = app.world_mut().resource_mut::<ButtonInput<KeyCode>>();
        keys.release(key);
        keys.clear();
    }

    /// R on any frame, also while the view is still dressing the units, and
    /// again right after: nothing queued for a removed unit is left to fail.
    #[test]
    fn r_is_safe_on_every_frame() {
        for first in 0..4 {
            for second in 0..3 {
                let mut app = viewed();
                for _ in 0..first {
                    app.update();
                }
                tap(&mut app, KeyCode::KeyR);
                for _ in 0..second {
                    app.update();
                }
                tap(&mut app, KeyCode::KeyR);
                app.update();
                app.update();
                let world = app.world_mut();
                assert_eq!(world.query_filtered::<(), With<General>>().iter(world).count(), 3);
            }
        }
    }

    /// R also takes the camera back to the close-up it started with.
    #[test]
    fn r_restores_the_close_up() {
        let mut app = viewed();
        let scale = |app: &mut App| {
            let world = app.world_mut();
            match world.query_filtered::<&Projection, With<Camera2d>>().single(world).unwrap() {
                Projection::Orthographic(o) => o.scale,
                _ => panic!("not orthographic"),
            }
        };
        app.update();
        let near = scale(&mut app);
        tap(&mut app, KeyCode::KeyZ);
        assert!(scale(&mut app) > near * 2.0);
        tap(&mut app, KeyCode::KeyR);
        app.update();
        assert_eq!(scale(&mut app), near);
        assert!(app.world().resource::<FollowWarden>().0);
    }
}
