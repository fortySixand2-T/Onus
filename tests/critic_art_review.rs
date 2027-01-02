//! Critic tests for the art and controls branch. One binary on purpose: each
//! test binary costs about 1.8 GB on the build box.

use std::path::PathBuf;
use std::sync::{Arc, Mutex, Weak};
use std::time::Duration;

use bevy::asset::StrongHandle;
use bevy::input::mouse::MouseWheel;
use bevy::prelude::*;
use bevy::time::TimeUpdateStrategy;

use onus::campaign::story::Story;
use onus::campaign::{BattleOutcome, BattlePlan, Campaign, CampaignContent, Side};
use onus::campaign_client::{self as cc, CampaignSession, MapLayout, Screen};
use onus::campaign_view::{add_battle_view, add_campaign_view};
use onus::client::{CommandMode, ControlGroups, CursorWorld, Selectable, Selected};
use onus::headless::{self, MatchSettings};
use onus::sim::battle::{BattleSetup, Roster};
use onus::sim::replay::{CommandLog, ReplaySource, StateHashLog};
use onus::sim::*;
use onus::unit_sprites::{SpritesFile, UnitArt, Wreck};

fn dir() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("assets/data")
}
fn content() -> Content {
    Content::load_from_dir(&dir()).unwrap()
}
fn hashes(app: &App) -> Vec<u64> {
    app.world().resource::<StateHashLog>().0.clone()
}

/// What the view needs of `DefaultPlugins`, without a window.
fn view_resources(app: &mut App) {
    app.init_resource::<ButtonInput<KeyCode>>()
        .init_resource::<ButtonInput<MouseButton>>()
        .add_message::<MouseWheel>()
        .init_resource::<Assets<Image>>()
        .init_resource::<Assets<bevy::gizmos::GizmoAsset>>()
        .init_gizmo_group::<DefaultGizmoConfigGroup>();
}

// ---- the real campaign client and view --------------------------------------

fn hold(p: &BattlePlan) -> BattleOutcome {
    BattleOutcome::unchanged(p, Some(Side::Defend))
}

type Sheets = Arc<Mutex<Vec<Weak<StrongHandle>>>>;

fn held(s: &Sheets) -> usize {
    s.lock().unwrap().iter().filter(|w| w.strong_count() > 0).count()
}

fn campaign(seed: u64, cap: u32, view: bool) -> (App, Sheets) {
    let c = content();
    let mut campaign = CampaignContent::shipped_with_diplomacy(&c).unwrap();
    campaign.rules.battle.tick_cap = cap;
    let c = Campaign::new(c, campaign, seed, Some("house")).unwrap().with_live_battles();
    let story = Story::shipped(c.content(), c.campaign()).unwrap();
    let layout = MapLayout::shipped(c.campaign()).unwrap();
    let session = CampaignSession::new(c, story, layout, Box::new(hold));

    let sheets = Sheets::default();
    let mut app = App::new();
    app.add_plugins(MinimalPlugins)
        .insert_resource(Time::<Fixed>::from_hz(60.0))
        .insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(1.0 / 60.0)))
        .insert_resource(session.campaign.content().clone());
    view_resources(&mut app);
    cc::add_campaign_client(&mut app, Update);
    if view {
        add_campaign_view(&mut app);
        let content = session.campaign.content().clone();
        let file = SpritesFile::load_from_dir(&dir(), &content).unwrap();
        let (mut images, out) = (Assets::<Image>::default(), sheets.clone());
        app.insert_resource(UnitArt::new(
            file,
            &content,
            Handle::default(),
            move |_| {
                let h = images.add(Image::default());
                if let Handle::Strong(arc) = &h {
                    out.lock().unwrap().push(Arc::downgrade(arc));
                }
                h
            },
            |_| true,
        ));
    }
    app.insert_resource(StateHashLog::default());
    cc::start(&mut app, session);
    app.update();
    (app, sheets)
}

fn screen(app: &App) -> Screen {
    app.world().resource::<State<Screen>>().get().clone()
}

fn press(app: &mut App, key: KeyCode) {
    app.world_mut().resource_mut::<ButtonInput<KeyCode>>().press(key);
    app.update();
    let mut keys = app.world_mut().resource_mut::<ButtonInput<KeyCode>>();
    keys.release(key);
    keys.clear();
    app.update();
}

/// Enter until a battle is on the screen.
fn to_battle(app: &mut App) {
    for _ in 0..60 {
        if screen(app) == Screen::Battle {
            return;
        }
        press(app, KeyCode::Enter);
    }
    panic!("no battle; on {:?}", screen(app));
}

fn fight_out(app: &mut App, max: u32) {
    for _ in 0..max {
        if screen(app) != Screen::Battle {
            return;
        }
        headless::step(app);
    }
    panic!("the battle is still on after {max} ticks");
}

/// "A sprite sheet is loaded only while a unit or wreck on the field needs it,
/// and freed afterwards."
#[test]
fn a_finished_campaign_battle_frees_its_sheets() {
    let (mut app, sheets) = campaign(3, 120, true);
    to_battle(&mut app);
    headless::tick(&mut app, 30);
    let during = held(&sheets);
    assert!(during > 0, "the battle draws from sheets");
    fight_out(&mut app, 2_000);
    for _ in 0..30 {
        app.update();
    }
    let world = app.world_mut();
    assert_eq!(world.query_filtered::<(), With<UnitDefIdx>>().iter(world).count(), 0, "no unit is left");
    assert_eq!(world.query_filtered::<(), With<Wreck>>().iter(world).count(), 0, "no wreck is left");
    assert_eq!(held(&sheets), 0, "{during} sheets in the battle, still held on {:?}", screen(&app));
}

/// A building ghost picked in one battle must not place on the next one's
/// first click.
#[test]
fn an_input_mode_does_not_outlive_its_battle() {
    let (mut app, _) = campaign(3, 120, true);
    to_battle(&mut app);
    press(&mut app, KeyCode::KeyB);
    assert!(app.world().resource::<CommandMode>().build_slot.is_some(), "B picks a building");
    fight_out(&mut app, 2_000);
    to_battle(&mut app);
    headless::tick(&mut app, 3);
    assert_eq!(*app.world().resource::<CommandMode>(), CommandMode::default());
}

/// Every battle of a campaign, not only the first in a fresh world, plays the
/// same with and without the pictures.
#[test]
fn later_campaign_battles_play_the_same_with_and_without_the_view() {
    let mut later = 0;
    for seed in 3..9 {
        let (mut plain, _) = campaign(seed, 2_500, false);
        let (mut drawn, _) = campaign(seed, 2_500, true);
        for battle in 1..=4 {
            let on = [&mut plain, &mut drawn].map(|app| {
                for _ in 0..60 {
                    if matches!(screen(app), Screen::Battle | Screen::Over) {
                        break;
                    }
                    press(app, KeyCode::Enter);
                }
                let on = screen(app) == Screen::Battle;
                if on {
                    fight_out(app, 4_000);
                }
                on
            });
            assert_eq!(on[0], on[1], "seed {seed}: one campaign ended and the other did not");
            if !on[0] {
                break;
            }
            later += usize::from(battle > 1);
            let (a, b) = (hashes(&plain), hashes(&drawn));
            println!("seed {seed} battle {battle}: {} ticks so far", a.len());
            let at = a.iter().zip(&b).position(|(x, y)| x != y);
            assert_eq!((at, a.len()), (None, b.len()), "seed {seed} battle {battle} diverged");
        }
    }
    assert!(later >= 4, "only {later} battles in a used world");
}

/// A battle fielded in a world whose entity slots have been used before (the
/// showcase's R, a campaign's second battle) numbers its units as a new world
/// does, whatever client entities came and went.
#[test]
fn a_battle_in_a_used_world_is_numbered_as_in_a_new_one() {
    // The second has wells, laid out between HQs of which each side has two.
    let mut three = skirmish();
    three.economy = onus::sim::three::EconomyMode::ThreeResource;
    for side in &mut three.battle.as_mut().unwrap().sides {
        side.roster = side.roster.take().map(|r| r.building("hq").building("hq"));
    }
    for settings in [skirmish(), three] {
        numbered_the_same(&settings);
    }
}

fn numbered_the_same(settings: &MatchSettings) {
    let run = |used: bool| {
        let mut app = App::new();
        app.add_plugins(MinimalPlugins)
            .insert_resource(Time::<Fixed>::from_hz(60.0))
            .insert_resource(content());
        onus::add_sim_systems(&mut app, Update);
        if used {
            // Client entities come and go, each slot a different number of times.
            let world = app.world_mut();
            for round in 1..=6usize {
                let v: Vec<Entity> = (0..400).map(|_| world.spawn(Transform::default()).id()).collect();
                let (gone, kept): (Vec<_>, Vec<_>) = v.into_iter().enumerate().partition(|(i, _)| i % (round + 1) == 0);
                for (_, e) in gone.into_iter().chain(kept) {
                    world.despawn(e);
                }
            }
        }
        headless::populate(app.world_mut(), settings, AiCommanders::default()).unwrap();
        headless::tick(&mut app, 1);
        let world = app.world_mut();
        let mut rows: Vec<(u64, String)> = world
            .query::<(&SimId, &Position, Option<&UnitDefIdx>)>()
            .iter(world)
            .map(|(id, p, d)| (id.0, format!("{:?} {:?}", d.map(|d| d.0), p.0)))
            .collect();
        rows.sort();
        headless::tick(&mut app, 2_000);
        (rows, hashes(&app))
    };
    let (new, used) = (run(false), run(true));
    assert_eq!(used.0, new.0, "the numbering depends on recycled slots");
    assert_eq!(used.1.iter().zip(&new.1).position(|(a, b)| a != b), None, "the battles diverge");
}

// ---- orders after the match ---------------------------------------------------

#[derive(Resource)]
struct Aim(Vec2);

/// "An order pushed onto a queue nothing will ever drain accumulates for the
/// rest of the session": A-click now emits orders too.
#[test]
fn no_order_is_queued_once_the_battle_is_decided() {
    let mut app = App::new();
    app.add_plugins(MinimalPlugins)
        .insert_resource(Time::<Fixed>::from_hz(60.0))
        .insert_resource(content())
        .insert_resource(Aim(Vec2::new(5_000.0, 5_000.0)));
    view_resources(&mut app);
    onus::add_sim_systems(&mut app, Update);
    add_battle_view(&mut app);
    // There is no window, so the cursor is put where the test points it.
    app.add_systems(
        Update,
        (|aim: Res<Aim>, mut c: ResMut<CursorWorld>| c.0 = Some(aim.0))
            .after(onus::input::update_cursor)
            .before(onus::input::selection),
    );
    let setup = BattleSetup::default()
        .with_general(Faction::A, "general_focus")
        .with_general(Faction::B, "general_focus")
        .with_roster(Faction::A, Roster::default().unit("sentinel"))
        .with_roster(Faction::B, Roster::default().unit("sentinel"));
    let settings = MatchSettings::default().with_battle(setup).with_hashing(true);
    headless::populate(app.world_mut(), &settings, AiCommanders::default()).unwrap();
    headless::tick(&mut app, 3);

    // B's General falls: A has won.
    let world = app.world_mut();
    let mut q = world.query_filtered::<(Entity, &Faction), With<onus::sim::battle::General>>();
    let foe = q.iter(world).find(|(_, f)| **f == Faction::B).unwrap().0;
    world.despawn(foe);
    headless::tick(&mut app, 3);
    assert!(app.world().resource::<MatchState>().is_over());
    let all = hashes(&app);
    let frozen = *all.last().unwrap();
    assert_eq!(all[all.len() - 2], frozen, "a decided battle is frozen");

    let world = app.world_mut();
    let mut q = world.query_filtered::<(Entity, &Faction), (With<UnitDefIdx>, With<Selectable>)>();
    let mine = q.iter(world).find(|(_, f)| **f == Faction::A).unwrap().0;
    world.entity_mut(mine).insert(Selected);
    for _ in 0..3 {
        press(&mut app, KeyCode::KeyA);
        app.world_mut().resource_mut::<ButtonInput<MouseButton>>().press(MouseButton::Left);
        app.update();
        app.world_mut().resource_mut::<ButtonInput<MouseButton>>().clear();
        app.world_mut().resource_mut::<ButtonInput<MouseButton>>().release(MouseButton::Left);
        app.update();
        app.world_mut().resource_mut::<ButtonInput<MouseButton>>().clear();
    }
    headless::tick(&mut app, 2);
    let queued = format!("{:?}", app.world().resource::<CommandQueue>().0.len());
    let now = *hashes(&app).last().unwrap();
    assert_eq!((queued.as_str(), now == frozen), ("0", true), "orders queued after the end; hash unchanged?");
}

// ---- keys -----------------------------------------------------------------------

fn keys_app() -> App {
    let mut app = App::new();
    app.add_plugins(MinimalPlugins)
        .insert_resource(content())
        .init_resource::<ButtonInput<KeyCode>>()
        .init_resource::<CursorWorld>()
        .init_resource::<CommandMode>()
        .init_resource::<ControlGroups>()
        .init_resource::<CommandQueue>()
        .add_systems(Update, (onus::input::emit_build_commands, onus::input::control_groups_and_idle).chain());
    app
}

/// Ctrl+1 assigns a control group. It must not also buy a unit.
#[test]
fn assigning_a_group_with_a_building_selected_trains_nothing() {
    let mut app = keys_app();
    let hq = app.world().resource::<Content>().building_index("hq").unwrap();
    let b = app.world_mut().spawn((Position(Vec2::ZERO), Building { def: hq }, Faction::A, Selected)).id();
    app.world_mut().resource_mut::<ButtonInput<KeyCode>>().press(KeyCode::ControlLeft);
    press(&mut app, KeyCode::Digit1);
    assert_eq!(app.world().resource::<ControlGroups>().groups[0], vec![b], "the group is assigned");
    assert_eq!(app.world().resource::<CommandQueue>().0.len(), 0, "Ctrl+1 also ordered a unit");
}

/// A dead member, its slot since recycled by an enemy, is not recalled.
#[test]
fn a_group_never_recalls_the_dead_or_their_recycled_slots() {
    let mut app = keys_app();
    let unit = |app: &mut App, f| {
        app.world_mut().spawn((Position(Vec2::ZERO), UnitDefIdx(1), UnitKind::Soldier, f)).id()
    };
    let (a, b) = (unit(&mut app, Faction::A), unit(&mut app, Faction::A));
    app.world_mut().resource_mut::<ControlGroups>().groups[3] = vec![a, b];
    app.world_mut().despawn(a);
    for _ in 0..300 {
        unit(&mut app, Faction::B);
    }
    press(&mut app, KeyCode::Digit4);
    let world = app.world_mut();
    let got: Vec<Entity> = world.query_filtered::<Entity, With<Selected>>().iter(world).collect();
    assert_eq!(got, vec![b]);
    app.world_mut().despawn(b);
    press(&mut app, KeyCode::Digit4);
    let world = app.world_mut();
    assert_eq!(world.query_filtered::<(), With<Selected>>().iter(world).count(), 0);
}

// ---- the new orders ---------------------------------------------------------------

fn skirmish() -> MatchSettings {
    let army = || Roster::default().unit("sentinel").unit("arclight").unit("bulwark").unit("worker");
    let setup = BattleSetup::default()
        .with_general(Faction::A, "general_focus")
        .with_general(Faction::B, "general_synthesis")
        .with_roster(Faction::A, army())
        .with_roster(Faction::B, army());
    MatchSettings::default().with_seed(7).with_battle(setup).with_hashing(true)
}

fn of(app: &mut App, f: Faction) -> Vec<Entity> {
    let world = app.world_mut();
    let mut v: Vec<(u64, Entity)> = world
        .query_filtered::<(&SimId, Entity, &Faction), With<UnitDefIdx>>()
        .iter(world)
        .filter(|(_, _, x)| **x == f)
        .map(|(id, e, _)| (id.0, e))
        .collect();
    v.sort_unstable();
    v.into_iter().map(|(_, e)| e).collect()
}

fn order(app: &mut App, o: Order, f: Faction) {
    app.world_mut().resource_mut::<CommandQueue>().0.push_back(o.issued_by(f));
}

/// A whole battle under focus fire, stops, a friendly target, a dead target and
/// a retreat replays tick for tick from its own log, through its text form.
#[test]
fn a_battle_with_the_new_orders_replays_tick_for_tick() {
    const TICKS: u32 = 3_000;
    let mut app = headless::battle(content(), &skirmish()).unwrap();
    headless::tick(&mut app, 2);
    let (mut focused, mut ghost) = (0, None);
    for t in 2..TICKS {
        let (a, b) = (of(&mut app, Faction::A), of(&mut app, Faction::B));
        if let (Some(&own), Some(&foe)) = (a.first(), b.last()) {
            match t % 200 {
                10 => order(&mut app, Order::AttackTarget { units: a.clone(), target: foe }, Faction::A),
                60 => order(&mut app, Order::AttackMove { units: a.clone(), dest: Vec2::ZERO }, Faction::A),
                61 => order(&mut app, Order::AttackTarget { units: a.clone(), target: foe }, Faction::A),
                120 => order(&mut app, Order::Stop { units: a.clone() }, Faction::A),
                121 => order(&mut app, Order::AttackTarget { units: a.clone(), target: own }, Faction::A),
                130 => order(&mut app, Order::AttackTarget { units: a.clone(), target: ghost.unwrap_or(foe) }, Faction::A),
                _ => {}
            }
            ghost = ghost.or(Some(foe));
        }
        if t == 2_400 {
            order(&mut app, Order::Retreat { faction: Faction::A }, Faction::A);
        }
        headless::step(&mut app);
        let world = app.world_mut();
        focused += world.query::<&FocusTarget>().iter(world).count();
    }
    assert!(focused > 0, "nobody ever focused");
    let log = app.world().resource::<CommandLog>().log().clone();
    let text = ron::to_string(&log).unwrap();
    assert!(text.contains("AttackTarget") && text.contains("Stop"));
    let log: MatchLog = ron::from_str(&text).unwrap();

    let mut rep = headless::battle(content(), &skirmish()).unwrap();
    rep.insert_resource(AiCommanders::default());
    rep.insert_resource(CommandLog::new(log.seed));
    rep.insert_resource(ReplaySource::new(log));
    headless::tick(&mut rep, TICKS);
    assert_eq!(rep.world().resource::<ReplaySource>().rejection(), None);
    let (x, y) = (hashes(&app), hashes(&rep));
    assert_eq!((x.len(), x.iter().zip(&y).position(|(a, b)| a != b)), (y.len(), None));
}

/// A retreat ordered before, with or after a focus order wins; nobody in a
/// retreating army keeps a focus. And who an order of focus leaves standing
/// idle is only ever its own side.
#[test]
fn a_retreating_army_keeps_no_focus_and_an_enemy_cannot_be_commanded() {
    let mut app = headless::battle(content(), &skirmish()).unwrap();
    app.insert_resource(AiCommanders::default());
    headless::tick(&mut app, 2);
    let (a, b) = (of(&mut app, Faction::A), of(&mut app, Faction::B));
    // B's units are named by A: refused.
    order(&mut app, Order::AttackTarget { units: b.clone(), target: a[0] }, Faction::A);
    headless::step(&mut app);
    assert!(b.iter().all(|e| app.world().get::<FocusTarget>(*e).is_none()));
    // Same tick, both orders, retreat first.
    order(&mut app, Order::Retreat { faction: Faction::A }, Faction::A);
    order(&mut app, Order::AttackTarget { units: a.clone(), target: b[0] }, Faction::A);
    for _ in 0..5 {
        headless::step(&mut app);
        assert!(a.iter().all(|e| app.world().get::<FocusTarget>(*e).is_none()));
        order(&mut app, Order::AttackTarget { units: a.clone(), target: b[0] }, Faction::A);
    }
}

/// The state hash sees a focus, and only while it is held.
#[test]
fn the_hash_covers_a_focus() {
    let mut app = headless::battle(content(), &skirmish()).unwrap();
    app.insert_resource(AiCommanders::default());
    headless::tick(&mut app, 2);
    let (a, b) = (of(&mut app, Faction::A), of(&mut app, Faction::B));
    let world = app.world_mut();
    let h = |w: &mut World| onus::sim::replay::state_hash(w);
    let none = h(world);
    world.entity_mut(a[0]).insert(FocusTarget(b[0]));
    let first = h(world);
    world.entity_mut(a[0]).insert(FocusTarget(b[1]));
    let second = h(world);
    world.entity_mut(a[0]).remove::<FocusTarget>();
    assert!(none != first && first != second && none == h(world));
}
