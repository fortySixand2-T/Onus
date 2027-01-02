//! Third critic pass over the art and controls branch: combat effects on the
//! blows that matter, and groups recalled while a building is selected.

use std::path::PathBuf;
use std::time::Duration;

use bevy::input::mouse::MouseWheel;
use bevy::prelude::*;
use bevy::time::TimeUpdateStrategy;

use onus::battle_fx::{CombatFxState, FxEventKind};
use onus::campaign_view::add_battle_view;
use onus::client::{ControlGroups, Selected};
use onus::headless::{self, MatchSettings};
use onus::sim::battle::{BattleSetup, BattleState, Roster};
use onus::sim::economy::{Building, UnitDefIdx};
use onus::sim::*;

fn app_with(settings: &MatchSettings) -> App {
    let dir = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("assets/data");
    let mut app = App::new();
    app.add_plugins(MinimalPlugins)
        .insert_resource(Time::<Fixed>::from_hz(60.0))
        .insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(1.0 / 60.0)))
        .insert_resource(Content::load_from_dir(&dir).unwrap())
        .init_resource::<ButtonInput<KeyCode>>()
        .init_resource::<ButtonInput<MouseButton>>()
        .add_message::<MouseWheel>()
        .init_resource::<Assets<Image>>()
        .init_resource::<Assets<bevy::gizmos::GizmoAsset>>()
        .init_gizmo_group::<DefaultGizmoConfigGroup>();
    onus::add_sim_systems(&mut app, FixedUpdate);
    add_battle_view(&mut app);
    headless::populate(app.world_mut(), settings, AiCommanders::default()).unwrap();
    app
}

fn battle(a: Roster, b: Roster) -> App {
    let setup = BattleSetup::default().with_roster(Faction::A, a).with_roster(Faction::B, b);
    app_with(&MatchSettings::default().with_battle(setup))
}

fn units(app: &mut App, side: Faction) -> Vec<Entity> {
    let world = app.world_mut();
    let mut v: Vec<(SimId, Entity)> = world
        .query_filtered::<(Entity, &Faction, &SimId), With<UnitDefIdx>>()
        .iter(world)
        .filter(|(_, f, _)| **f == side)
        .map(|(e, _, id)| (*id, e))
        .collect();
    v.sort();
    v.into_iter().map(|(_, e)| e).collect()
}

fn put(app: &mut App, e: Entity, at: Vec2) {
    app.world_mut().get_mut::<Position>(e).unwrap().0 = at;
}

/// Effects by kind, seen over the frames since the last call to `take`.
fn take(app: &mut App) -> (usize, usize, usize) {
    let mut fx = app.world_mut().resource_mut::<CombatFxState>();
    let n = |f: fn(&FxEventKind) -> bool| fx.events.iter().filter(|e| f(&e.kind)).count();
    let out = (
        n(|k| matches!(k, FxEventKind::Beam { .. })),
        n(|k| matches!(k, FxEventKind::NemesisCrit { .. })),
        n(|k| matches!(k, FxEventKind::DeathBurst { .. })),
    );
    fx.events.clear();
    out
}

/// One Arclight strikes one Bulwark (its nemesis) holding `hp`.
/// Returns (beams, crits, death bursts) of the first blow.
fn first_blow(hp: Option<u32>) -> (usize, usize, usize) {
    let mut app = battle(
        Roster::default().unit("arclight"),
        Roster::default().unit("bulwark").unit("bulwark"),
    );
    app.update();
    app.update();
    let arclight = units(&mut app, Faction::A)[0];
    let prey = units(&mut app, Faction::B)[0];
    put(&mut app, arclight, Vec2::ZERO);
    put(&mut app, prey, Vec2::new(90.0, 0.0));
    if let Some(hp) = hp {
        app.world_mut().get_mut::<Health>(prey).unwrap().current = hp;
    }
    let before = app.world().get::<Health>(prey).unwrap().current;
    take(&mut app);
    for _ in 0..240 {
        app.update();
        let now = app.world().get::<Health>(prey).map(|h| h.current);
        if now != Some(before) {
            return take(&mut app);
        }
    }
    panic!("the Arclight never struck");
}

#[test]
fn a_blow_that_wounds_shows_its_beam_and_crit() {
    assert_eq!(first_blow(None), (1, 1, 0));
}

/// Spec: "craft-matched attack VFX on `AttackCooldown` rise" and the
/// `NemesisCrit` starburst. The blow that kills is a blow.
#[test]
fn a_blow_that_kills_shows_its_beam_and_crit() {
    assert_eq!(first_blow(Some(1)), (1, 1, 1));
}

/// Spec: "`DeathBurst` on death". One unit having left the field earlier in
/// the battle does not change that.
#[test]
fn a_death_bursts_after_another_unit_has_escaped() {
    let deaths_after = |escape: bool| {
        let mut app = battle(
            Roster::default().unit("sentinel").unit("sentinel"),
            Roster::default().unit("bulwark").unit("bulwark"),
        );
        app.update();
        app.update();
        let own = units(&mut app, Faction::A);
        let foe = units(&mut app, Faction::B);
        if escape {
            app.world_mut()
                .resource_mut::<CommandQueue>()
                .0
                .push_back(Order::Retreat { faction: Faction::A }.issued_by(Faction::A));
            put(&mut app, own[0], Vec2::new(-5_000.0, 0.0));
            put(&mut app, own[1], Vec2::new(300.0, 0.0));
            for _ in 0..10 {
                app.update();
            }
            assert_eq!(app.world().resource::<BattleState>().escaped().len(), 1, "one escaped");
            assert!(app.world().get::<Position>(own[1]).is_some(), "one is still on the field");
        }
        take(&mut app);
        let at = app.world().get::<Position>(own[1]).unwrap().0;
        put(&mut app, foe[0], at + Vec2::new(20.0, 0.0));
        app.world_mut().get_mut::<Health>(own[1]).unwrap().current = 1;
        for _ in 0..240 {
            app.update();
            if app.world().get::<Health>(own[1]).is_none() {
                return take(&mut app).2;
            }
        }
        panic!("the unit never died");
    };
    assert_eq!(deaths_after(false), 1, "with nobody escaped");
    assert_eq!(deaths_after(true), 1, "after one escaped");
}

// ---- groups with a building selected ----------------------------------------

fn tap(app: &mut App, key: KeyCode) {
    app.world_mut().resource_mut::<ButtonInput<KeyCode>>().press(key);
    app.update();
    let mut keys = app.world_mut().resource_mut::<ButtonInput<KeyCode>>();
    keys.release(key);
    keys.clear();
    app.update();
}

fn hq_and_worker() -> (App, Entity, Entity) {
    let mut app = app_with(&MatchSettings::default());
    app.world_mut().insert_resource(ControlGroups::default());
    app.update();
    let world = app.world_mut();
    let hq = world
        .query_filtered::<(Entity, &Faction), With<Building>>()
        .iter(world)
        .find(|(_, f)| **f == Faction::A)
        .unwrap()
        .0;
    let worker = app.world().resource::<Content>().unit_index("worker").unwrap();
    app.world_mut()
        .resource_mut::<CommandQueue>()
        .0
        .push_back(Order::Train { building: hq, unit: worker }.issued_by(Faction::A));
    for _ in 0..3_000 {
        app.update();
        if let Some(&unit) = units(&mut app, Faction::A).first() {
            return (app, hq, unit);
        }
    }
    panic!("no worker was trained");
}

/// Digits 4..9 train nothing, so a selected HQ is no reason to ignore them.
#[test]
fn a_group_past_three_is_recalled_with_a_building_selected() {
    let (mut app, hq, unit) = hq_and_worker();
    app.world_mut().resource_mut::<ControlGroups>().groups[4] = vec![unit];
    app.world_mut().entity_mut(hq).insert(Selected);
    tap(&mut app, KeyCode::Digit5);
    assert!(app.world().get::<Selected>(unit).is_some(), "group 5 was not recalled");
}

/// Recalling the HQ's group with 1 selects it; that press trains nothing.
#[test]
fn recalling_a_building_does_not_train_in_the_same_press() {
    for round in 0..25 {
        let (mut app, hq, _) = hq_and_worker();
        app.world_mut().resource_mut::<ControlGroups>().groups[0] = vec![hq];
        let purse = *app.world().resource::<economy::Stockpiles>();
        tap(&mut app, KeyCode::Digit1);
        assert!(app.world().get::<Selected>(hq).is_some());
        let now = *app.world().resource::<economy::Stockpiles>();
        assert_eq!(format!("{now:?}"), format!("{purse:?}"), "round {round}: it trained");
    }
}
