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
            retreat_key,
            toggle_pause,
            cycle_speed,
            restart_showcase,
            follow_or_overview.after(crate::camera::BattleCameraSet),
            show_result,
        ),
    );
    field_showcase(app.world_mut());
    app
}

/// How much closer than a battle's own zoom the close-up is.
const CLOSE_UP: f32 = 0.3;
const SPEED_HZ: [f64; 3] = [30.0, 60.0, 120.0];
const SPEED_LABELS: [&str; 3] = ["0.5×", "1×", "2×"];

#[derive(Resource)]
struct FollowWarden(bool);

#[derive(Resource)]
struct ShowcaseSpeed(usize);

/// Z toggles close-up follow on the Ley-Warden vs battle overview. Any manual
/// pan/zoom input automatically hands camera control to the player.
fn follow_or_overview(
    keys: Res<ButtonInput<KeyCode>>,
    mut follow: ResMut<FollowWarden>,
    cam_cfg: Option<Res<crate::camera::BattleCamera>>,
    content: Res<Content>,
    generals: Query<(&UnitDefIdx, &Faction, &Position), With<General>>,
    mut camera: Single<(&mut Transform, &mut Projection), With<Camera2d>>,
) {
    if cam_cfg.as_deref().is_some_and(|c| c.user_moved) {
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
    mut fixed: ResMut<Time<Fixed>>,
) {
    let mut idx = speed.0;
    if keys.just_pressed(KeyCode::BracketLeft) {
        idx = idx.saturating_sub(1);
    } else if keys.just_pressed(KeyCode::BracketRight) {
        idx = (idx + 1).min(SPEED_HZ.len() - 1);
    } else {
        return;
    }
    if idx != speed.0 {
        speed.0 = idx;
        fixed.set_timestep_hz(SPEED_HZ[idx]);
    }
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
    crate::battle_fx::clear(world);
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
    if let Some(mut fixed) = world.get_resource_mut::<Time<Fixed>>() {
        fixed.set_timestep_hz(60.0);
    }
    if let Some(mut speed) = world.get_resource_mut::<ShowcaseSpeed>() {
        speed.0 = 1;
    }
    if let Some(mut follow) = world.get_resource_mut::<FollowWarden>() {
        follow.0 = true;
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
        SPEED_LABELS[speed.0]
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
        app.add_systems(Update, restart_showcase);
        field_showcase(app.world_mut());

        for _ in 0..30 {
            crate::headless::step(&mut app);
        }
        assert!(app.world().resource::<crate::MatchState>().tick() >= 30);

        app.world_mut().resource_mut::<ButtonInput<KeyCode>>().press(KeyCode::KeyR);
        app.update();
        assert!(
            app.world().resource::<crate::MatchState>().tick() <= 1,
            "expected reset tick <= 1, got {}",
            app.world().resource::<crate::MatchState>().tick()
        );
        assert_eq!(app.world().resource::<ShowcaseSpeed>().0, 1);
        assert!(app.world().resource::<FollowWarden>().0);
    }
}
