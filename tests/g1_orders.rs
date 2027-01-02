//! The focus-fire and stop orders (G1): what they do in the sim, and that a
//! replay log keeps them. Here and not in `combat.rs`: the lockstep guard
//! (`tests/critic_m6.rs`) reads `src/sim/` for systems that push orders.

use std::path::PathBuf;

use bevy::prelude::*;
use onus::sim::combat::{combat, Casualties};
use onus::sim::{Content, Faction, Health};

fn content() -> Content {
    Content::load_from_dir(&PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("assets/data")).expect("content loads")
}

#[test]
fn focus_target_overrides_nearest_enemy_and_clears_on_kill() {
    use bevy::app::{App, Update};
    use bevy::time::{Fixed, Time};
    use bevy::MinimalPlugins;
    use onus::sim::economy::UnitDefIdx;
    use onus::sim::replay::identify;
    use onus::sim::{apply_commands, CommandQueue, Order, Position};

    let c = content();
    let sentinel = c.unit_index("sentinel").unwrap();
    let mut app = App::new();
    app.add_plugins(MinimalPlugins)
        .insert_resource(Time::<Fixed>::from_hz(60.0))
        .insert_resource(c.clone())
        .init_resource::<CommandQueue>()
        .init_resource::<onus::sim::RateReport>()
        .init_resource::<onus::sim::Stockpiles>()
        .init_resource::<Casualties>()
        .add_systems(Update, (identify, apply_commands, combat, onus::sim::movement).chain());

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
        app.world().get::<onus::sim::FocusTarget>(attacker).is_none(),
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
        app.world().get::<onus::sim::FocusTarget>(worker).is_none(),
        "unarmed worker must not retain FocusTarget after a combat tick"
    );
}

#[test]
fn stop_order_halts_movement_and_clears_focus_and_gather() {
    use bevy::app::{App, Update};
    use bevy::MinimalPlugins;
    use onus::sim::economy::GatherPhase;
    use onus::sim::{apply_commands, CommandQueue, FocusTarget, GatherTarget, MoveTarget, Order, Position};

    let c = content();
    let mut app = App::new();
    app.add_plugins(MinimalPlugins)
        .insert_resource(c)
        .init_resource::<CommandQueue>()
        .init_resource::<onus::sim::Stockpiles>()
        .add_systems(Update, (onus::sim::replay::identify, apply_commands).chain());

    let node = app
        .world_mut()
        .spawn((Position(Vec2::new(100.0, 0.0)), onus::sim::ResourceNode { amount: 50 }))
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
}

#[test]
fn attack_target_and_stop_round_trip_through_replay_log() {
    use onus::sim::replay::{LoggedOrder, SimIds};
    use onus::sim::{Order, Position};

    let c = content();
    let mut world = World::new();
    let a = world.spawn(Position(Vec2::ZERO)).id();
    let b = world.spawn(Position(Vec2::new(10.0, 0.0))).id();
    onus::sim::replay::identify(&mut world);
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
