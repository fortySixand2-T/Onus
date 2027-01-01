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
        .init_resource::<CommandQueue>();
    crate::add_sim_systems(&mut app, FixedUpdate);
    add_battle_view(&mut app);
    app.add_systems(Startup, spawn_showcase_view)
        .add_systems(Update, (retreat_key, show_result, follow_or_overview));
    field_showcase(app.world_mut());
    app
}

/// How much closer than a battle's own zoom the close-up is.
const CLOSE_UP: f32 = 0.3;

/// Z: the close-up on the player's Ley-Warden, or the whole field as a battle
/// shows it. With him gone the close-up stays where he fell.
fn follow_or_overview(
    keys: Res<ButtonInput<KeyCode>>,
    mut overview: Local<bool>,
    content: Res<Content>,
    generals: Query<(&UnitDefIdx, &Faction, &Position), With<General>>,
    mut camera: Single<(&mut Transform, &mut Projection), With<Camera2d>>,
) {
    if keys.just_pressed(KeyCode::KeyZ) {
        *overview = !*overview;
    }
    let (transform, projection) = &mut *camera;
    if let Projection::Orthographic(o) = &mut **projection {
        o.scale = if *overview { BATTLE_SCALE } else { BATTLE_SCALE * CLOSE_UP };
    }
    let focus = content.general_index("general_focus");
    let him = generals.iter().find(|(u, f, _)| Some(u.0) == focus && **f == PLAYER_FACTION);
    if *overview {
        transform.translation = Vec3::ZERO;
    } else if let Some((_, _, at)) = him {
        transform.translation = at.0.extend(0.0);
    }
}

#[derive(Component)]
struct ShowcasePanel;

fn spawn_showcase_view(mut commands: Commands) {
    commands.spawn((
        Camera2d,
        Projection::Orthographic(OrthographicProjection {
            scale: BATTLE_SCALE,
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

fn show_result(battle: Res<BattleState>, mut panel: Query<&mut Text, With<ShowcasePanel>>) {
    let result = battle.result().map(|r| match r.winner {
        Some(f) if f == PLAYER_FACTION => "\n\nYou won. Close the window and run it again to replay.",
        Some(_) => "\n\nYou lost. Close the window and run it again to replay.",
        None => "\n\nBoth sides lost. Close the window and run it again to replay.",
    });
    let text = format!(
        "Showcase: the Ley-Warden (yours, on the left, is at the top rank)\n\
         Left-drag: select   Right-click: move or attack   Z: near or far   T: retreat{}",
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
}
