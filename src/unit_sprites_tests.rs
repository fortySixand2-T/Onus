//! The sprite player, on its own and on real battles stepped headlessly (a
//! module of the library's test binary: each test binary costs 1.8 GB on the
//! build box).

use super::*;
use crate::headless::{self, MatchSettings};
use crate::sim::battle::{BattleSetup, General, Roster};
use crate::sim::replay::StateHashLog;
use crate::sim::spatial::Faction;
use bevy::time::TimeUpdateStrategy;
use std::time::Duration;

const FOCUS: &str = "general_focus";

fn dir() -> std::path::PathBuf {
    std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("assets/data")
}
fn content() -> Content {
    Content::load_from_dir(&dir()).unwrap()
}
fn file() -> SpritesFile {
    SpritesFile::load_from_dir(&dir(), &content()).unwrap()
}

// ---- the data file ---------------------------------------------------------

#[test]
fn every_shipped_sheet_exists_at_its_declared_size() {
    let assets = dir().parent().unwrap().to_path_buf();
    let f = file();
    let c = content();
    assert_eq!(f.units.len(), 12, "six Generals plus all five combat units and Worker");
    let cell_by_unit: std::collections::BTreeMap<_, _> = f
        .units
        .iter()
        .map(|d| (d.unit.clone(), (d.cell_px, d.ranks, d.team)))
        .collect();
    for u in c.units.iter().map(|u| &u.id).chain(c.generals.iter().map(|g| &g.id)) {
        assert!(cell_by_unit.contains_key(u), "missing sprite entry for `{u}`");
    }
    let (asked, paths) = std::sync::mpsc::channel();
    let load = move |p| {
        asked.send(p).unwrap();
        Handle::default()
    };
    let mut art = UnitArt::new(f, &c, Handle::default(), load, |_| true);
    assert_eq!(paths.try_iter().count(), 0, "nothing is loaded before a unit needs it");
    for (unit, (_, ranks, _)) in &cell_by_unit {
        let unit = unit_index(&c, unit).unwrap();
        assert_eq!(art.request(unit, *ranks), Some(*ranks));
        assert_eq!(art.request(unit, 0), Some(0), "asking again loads nothing more");
    }
    let paths: Vec<String> = paths.try_iter().collect();
    assert_eq!(
        paths.len(),
        6 * 4 * 3 + 6 * 4 * 2,
        "six Generals (base + 2 ranks) plus six ordinary units (base + team)"
    );
    for p in paths {
        let png = std::fs::read(assets.join(&p)).unwrap_or_else(|e| panic!("{p}: {e}"));
        let side = |at: usize| u32::from_be_bytes(png[at..at + 4].try_into().unwrap());
        let unit = p.split('/').nth(1).unwrap();
        let want = cell_by_unit[unit].0 * 8;
        assert_eq!((side(16), side(20)), (want, want), "{p}");
    }
}

#[test]
fn a_bad_sprite_file_is_refused() {
    let c = content();
    let good = std::fs::read_to_string(dir().join(SPRITES_FILE)).unwrap();
    assert!(SpritesFile::from_ron(&good, &c).is_ok());
    for (from, to, why) in [
        ("unit: \"general_focus\"", "unit: \"nobody\"", "unknown unit"),
        ("cell_px: 384", "cell_px: 0", "not positive"),
        ("size: 144.0", "size: -1.0", "not positive"),
        ("idle: 6.0", "idle: 0.0", "rate"),
        ("windup_ticks: 12", "windup_ticks: 0", "windup_ticks"),
        ("death_hold_secs: 0.8", "death_hold_secs: -1.0", "death_hold_secs"),
    ] {
        assert!(good.contains(from), "{from}");
        let err = SpritesFile::from_ron(&good.replacen(from, to, 1), &c).unwrap_err();
        assert!(err.contains(why), "{err}");
    }
}

// ---- choosing a clip -------------------------------------------------------

#[test]
fn the_eight_directions_are_the_sheet_rows() {
    let dirs = [(0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1)];
    for (row, (x, y)) in dirs.into_iter().enumerate() {
        assert_eq!(facing_of(Vec2::new(x as f32, y as f32)), Some(row));
    }
    assert_eq!(facing_of(Vec2::ZERO), None);
}

#[test]
fn a_direction_along_an_edge_does_not_flicker() {
    let at = |deg: f32| Vec2::new(deg.to_radians().sin(), -deg.to_radians().cos());
    assert_eq!(turn(0, at(24.0)), 0, "just over the edge: kept");
    assert_eq!(turn(1, at(21.0)), 1, "and kept from the other side");
    assert_eq!(turn(0, at(30.0)), 1, "clearly past it: turned");
    assert_eq!(turn(0, at(-24.0)), 0, "the wrap-around edge too");
    assert_eq!(turn(0, at(-30.0)), 7);
}

fn sight(x: f32, cooldown: u32, target: Option<Vec2>) -> Sight {
    Sight { pos: Vec2::new(x, 0.0), cooldown, target, gathering: false }
}

#[test]
fn a_unit_glides_while_it_moves_and_then_stands() {
    let mut a = UnitAnim::new(0, 0, sight(0.0, 0, None), 0);
    a.see(sight(1.0, 0, None), 12);
    assert_eq!((a.clip, a.facing), (Clip::Move, 2), "east");
    for _ in 0..STILL_TICKS - 1 {
        a.see(sight(1.0, 0, None), 12);
        assert_eq!(a.clip, Clip::Move, "a tick's pause is not a stop");
    }
    a.see(sight(1.0, 0, None), 12);
    assert_eq!((a.clip, a.facing), (Clip::Idle, 2), "and it keeps its direction");
    a.see(sight(1.01, 0, None), 12);
    assert_eq!(a.clip, Clip::Idle, "jostling is not travel");
}

#[test]
fn he_looks_where_he_goes_and_at_the_enemy_when_he_strikes() {
    let west = Some(Vec2::new(-40.0, 0.0));
    let mut a = UnitAnim::new(0, 0, sight(0.0, 50, west), 0);
    a.see(sight(1.0, 49, west), 12);
    assert_eq!((a.clip, a.facing), (Clip::Move, 2), "ordered away, he does not slide backwards");
    a.see(sight(2.0, 80, west), 12);
    assert_eq!((a.clip, a.facing), (Clip::Attack, 6), "a blow on the way is aimed");
    a.see(sight(3.0, 79, west), 12);
    assert_eq!(a.facing, 2);
    a.see(sight(3.0, 78, west), 12);
    assert_eq!(a.facing, 6, "standing, he faces the enemy");
}

#[test]
fn a_blow_shows_its_hit_frame_on_the_tick_it_lands() {
    let foe = Some(Vec2::new(0.0, 40.0));
    let rates = file().rates;
    let mut a = UnitAnim::new(0, 0, sight(0.0, 13, foe), 0);
    a.see(sight(0.0, 13, foe), 12);
    assert_eq!(a.clip, Clip::Idle, "waiting");
    let mut frames = Vec::new();
    for cooldown in (1..=12).rev() {
        a.see(sight(0.0, cooldown, foe), 12);
        a.advance(1.0 / 60.0, &rates);
        assert_eq!((a.clip, a.facing), (Clip::Attack, 4), "winding up, facing the enemy");
        frames.push(a.frame());
    }
    assert!(frames.is_sorted() && frames[0] == 0 && frames[11] == HIT_FRAME - 1, "{frames:?}");
    a.see(sight(0.0, 80, foe), 12);
    assert_eq!((a.clip, a.frame()), (Clip::Attack, HIT_FRAME));
    // The blow plays out, then he waits for the next.
    let mut last = HIT_FRAME;
    for cooldown in (40..80).rev() {
        a.advance(1.0 / 60.0, &rates);
        a.see(sight(0.0, cooldown, foe), 12);
        if a.clip == Clip::Attack {
            last = a.frame();
        }
    }
    assert_eq!((last, a.clip), (FRAMES - 1, Clip::Idle));
}

// ---- on a real battle ------------------------------------------------------

/// The Ley-Warden with a few units against another General with a few.
fn settings() -> MatchSettings {
    let rank = AuraRank { radius_milli: 1300, extra_factor: 1 };
    let army = || Roster::default().unit("sentinel").unit("sentinel").unit("arclight");
    let battle = BattleSetup::default()
        .with_ranked_general(Faction::A, FOCUS, Some(rank))
        .with_general(Faction::B, "general_synthesis")
        .with_roster(Faction::A, army())
        .with_roster(Faction::B, army());
    MatchSettings::default().with_seed(7).with_battle(battle).with_hashing(true)
}

/// The art without an asset server: a distinct image for every sheet.
fn art(content: &Content, loaded: bool) -> UnitArt {
    let mut images = Assets::<Image>::default();
    UnitArt::new(file(), content, Handle::default(), move |_| images.add(Image::default()), move |_| loaded)
}

fn bare() -> App {
    headless::battle(content(), &settings()).unwrap()
}

fn sprited() -> App {
    with_sprites(bare())
}

/// He has no army, so he has to do his own fighting.
fn duel() -> App {
    let battle = BattleSetup::default()
        .with_general(Faction::A, FOCUS)
        .with_general(Faction::B, "general_synthesis")
        .with_roster(Faction::B, Roster::default().unit("sentinel"));
    let settings = MatchSettings::default().with_seed(7).with_battle(battle);
    with_sprites(headless::battle(content(), &settings).unwrap())
}

fn with_sprites(mut app: App) -> App {
    app.insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(1.0 / 60.0)))
        .add_systems(Update, (crate::ui::attach_visuals, crate::ui::sync_transform));
    add_unit_sprites(&mut app);
    app.insert_resource(art(&content(), true));
    app
}

fn warden(app: &mut App) -> Option<Entity> {
    let idx = content().general_index(FOCUS).unwrap();
    let world = app.world_mut();
    let mut q = world.query_filtered::<(Entity, &UnitDefIdx), With<General>>();
    q.iter(world).find(|(_, u)| u.0 == idx).map(|(e, _)| e)
}

fn wrecks(app: &mut App) -> usize {
    let world = app.world_mut();
    world.query::<&Wreck>().iter(world).count()
}

#[test]
fn only_a_unit_with_sheets_loses_its_square() {
    let mut app = sprited();
    let c = content();
    let mut generals_only = file();
    generals_only.units.retain(|d| d.unit.starts_with("general_"));
    let mut images = Assets::<Image>::default();
    app.insert_resource(UnitArt::new(
        generals_only,
        &c,
        Handle::default(),
        move |_| images.add(Image::default()),
        move |_| true,
    ));
    headless::tick(&mut app, 3);
    let focus = c.general_index(FOCUS).unwrap();
    let synth = c.general_index("general_synthesis").unwrap();
    let w = warden(&mut app).unwrap();
    let world = app.world_mut();
    let mut q = world.query::<(Entity, &UnitDefIdx, &Sprite, Has<UnitAnim>)>();
    let (mut figures, mut squares) = (0, 0);
    for (_, u, s, animated) in q.iter(world) {
        let listed = u.0 == focus || u.0 == synth;
        assert_eq!(animated, listed);
        assert_eq!(s.rect.is_some(), animated);
        if animated { figures += 1 } else { squares += 1 }
    }
    assert_eq!((figures, squares), (2, 6), "eight units, two Generals with sheets");
    // Top rank on Ley-Warden: both layers, over the figure, showing its cell.
    let body = world.get::<Sprite>(w).unwrap().clone();
    let mut layers = world.query::<(&Sprite, &RankLayer, &Transform)>();
    let seen: Vec<_> = layers.iter(world).collect();
    assert_eq!(seen.len(), 2);
    for (s, _, t) in seen {
        assert_eq!(s.rect, body.rect);
        assert_ne!(s.image, body.image);
        assert!(t.translation.z > 0.0);
    }
}

#[test]
fn a_unit_whose_sheets_never_load_stays_a_square_and_leaves_no_wreck() {
    let mut app = sprited();
    app.insert_resource(art(&content(), false));
    headless::tick(&mut app, 3);
    let w = warden(&mut app).unwrap();
    assert!(app.world().get::<Sprite>(w).unwrap().rect.is_none());
    app.world_mut().despawn(w);
    headless::tick(&mut app, 2);
    assert_eq!(wrecks(&mut app), 0);
}

/// "It glides, turns and attacks in a real match": the AI plays both sides.
#[test]
fn in_a_real_battle_he_glides_turns_and_strikes() {
    let mut app = duel();
    let (mut clips, mut facings) = (Vec::new(), Vec::new());
    let (mut hits, mut ordered) = (0, false);
    let mut before = 0;
    for _ in 0..20_000 {
        headless::step(&mut app);
        let Some(w) = warden(&mut app) else { break };
        let world = app.world();
        let Some(a) = world.get::<UnitAnim>(w).cloned() else { continue };
        if !clips.contains(&a.clip) {
            clips.push(a.clip);
        }
        if !facings.contains(&a.facing) {
            facings.push(a.facing);
        }
        let cooldown = world.get::<AttackCooldown>(w).map_or(0, |c| c.0);
        if cooldown > before {
            hits += 1;
            assert_eq!((a.clip, a.frame()), (Clip::Attack, HIT_FRAME), "the hit frame, on the hit");
        }
        before = cooldown;
        // The picture is the state's cell.
        let cell = file().units[0].cell_px as f32;
        let r = world.get::<Sprite>(w).unwrap().rect.unwrap();
        assert_eq!(r.min, Vec2::new(a.frame() as f32, a.facing as f32) * cell);
        if world.resource::<BattleState>().result().is_some() {
            break;
        }
        if hits == 3 && !ordered {
            // The duel is on a line, so send him off it.
            ordered = true;
            let dest = world.get::<Position>(w).unwrap().0 + Vec2::new(0.0, 200.0);
            let order = crate::sim::Order::MoveTo { units: vec![w], dest }.issued_by(Faction::A);
            app.world_mut().resource_mut::<crate::sim::CommandQueue>().0.push_back(order);
        }
    }
    for clip in [Clip::Idle, Clip::Move, Clip::Attack] {
        assert!(clips.contains(&clip), "never showed {clip:?}: {clips:?} by tick {}", app.world().resource::<MatchState>().tick());
    }
    assert!(hits > 0, "he struck");
    assert!(facings.contains(&2) && facings.contains(&4), "east to the enemy, north when sent: {facings:?}");
}

#[test]
fn a_death_plays_once_where_he_fell_and_holds_the_battle_until_it_has() {
    let mut app = sprited();
    headless::tick(&mut app, 5);
    let w = warden(&mut app).unwrap();
    let at = app.world().get::<Position>(w).unwrap().0;
    app.world_mut().despawn(w); // as the sim's death pass does
    let done = |app: &mut App| app.world_mut().run_system_cached(deaths_done).unwrap();
    assert!(done(&mut app));
    let mut frames = Vec::new();
    for _ in 0..200 {
        headless::step(&mut app);
        let world = app.world_mut();
        let mut q = world.query::<(&Wreck, &Transform)>();
        if let Some((wreck, t)) = q.iter(world).next() {
            assert_eq!(wreck.anim.clip, Clip::Death);
            assert!(t.translation.truncate().distance(at) < 5.0);
            frames.push(wreck.anim.frame());
            if wreck.anim.frame() < FRAMES - 1 {
                assert!(!done(&mut app), "still falling");
            }
        }
    }
    frames.dedup();
    assert_eq!(frames, (0..FRAMES).collect::<Vec<_>>(), "every frame, once, and then he lies there");
    assert_eq!(wrecks(&mut app), 1);
    assert!(done(&mut app), "and the battle may end");
}

#[test]
fn leaving_the_field_is_not_a_death() {
    // Escaped in a retreat: the sim takes him off the field alive.
    let mut app = sprited();
    headless::tick(&mut app, 5);
    app.world_mut().resource_mut::<crate::sim::CommandQueue>().0.push_back(
        crate::sim::Order::Retreat { faction: Faction::A }.issued_by(Faction::A),
    );
    for _ in 0..5_000 {
        headless::step(&mut app);
        if warden(&mut app).is_none() {
            break;
        }
    }
    let idx = content().general_index(FOCUS).unwrap();
    assert!(app.world().resource::<BattleState>().escaped().iter().any(|e| e.unit == idx), "he got away");
    headless::tick(&mut app, 3);
    assert_eq!(wrecks(&mut app), 0);

    // Cleared with the battle: the wrecks go, and nobody new falls.
    let mut app = sprited();
    headless::tick(&mut app, 5);
    let w = warden(&mut app).unwrap();
    app.world_mut().despawn(w); // as the sim's death pass does
    headless::tick(&mut app, 3);
    assert_eq!(wrecks(&mut app), 1);
    clear(app.world_mut());
    assert_eq!(wrecks(&mut app), 0);

    let mut app = sprited();
    headless::tick(&mut app, 5);
    let w = warden(&mut app).unwrap();
    clear(app.world_mut());
    app.world_mut().despawn(w);
    headless::tick(&mut app, 3);
    assert_eq!(wrecks(&mut app), 0, "cleared, not killed");
}

/// Presentation reads the sim and never changes it: the same battle, tick for
/// tick, with and without the pictures.
#[test]
fn a_battle_plays_the_same_with_and_without_sprites() {
    let (mut plain, mut drawn) = (bare(), sprited());
    headless::tick(&mut plain, 3_000);
    headless::tick(&mut drawn, 3_000);
    let hashes = |app: &App| format!("{:?}", app.world().resource::<StateHashLog>());
    assert_eq!(hashes(&plain), hashes(&drawn));
}

// ---- what is in memory -----------------------------------------------------

/// The game's own loading, from the real files: 72 General sheets are 2.5 GiB
/// uncompressed, so only the ones on the field may be in memory.
#[test]
fn only_the_sheets_on_the_field_are_in_memory() {
    use bevy::asset::AssetPlugin;
    use bevy::image::{CompressedImageFormats, ImageLoader};

    let clock = |app: &mut App, d| app.insert_resource(TimeUpdateStrategy::ManualDuration(d)).update();
    let images = |app: &App| app.world().resource::<Assets<Image>>().len();
    let figures = |app: &mut App| {
        let world = app.world_mut();
        world.query::<&UnitAnim>().iter(world).count()
    };
    let mut app = bare();
    app.add_plugins(AssetPlugin::default())
        .init_asset::<Image>()
        .register_asset_loader(ImageLoader::new(CompressedImageFormats::NONE))
        .add_systems(Update, (crate::ui::attach_visuals, crate::ui::sync_transform));
    add_unit_sprites(&mut app);

    // The sim stands still while the sheets load.
    let start = std::time::Instant::now();
    clock(&mut app, Duration::ZERO);
    while figures(&mut app) < 8 {
        assert!(start.elapsed() < Duration::from_secs(120), "the sheets never loaded");
        std::thread::sleep(Duration::from_millis(5));
        app.update();
    }
    println!("all 8 units drawn after {:?}", start.elapsed());
    for _ in 0..200 {
        std::thread::sleep(Duration::from_millis(5));
        app.update();
    }
    // Ley-Warden (top rank: 3 layers) + synthesis General (1) + sentinel (base + team)
    // + arclight (base + team), 4 clips each, plus the shadow.
    assert_eq!(images(&app), 4 * 3 + 4 + 4 * 2 + 4 * 2 + 1);

    // A fallen General keeps his sheets while his wreck lies there.
    let w = warden(&mut app).unwrap();
    app.world_mut().despawn(w);
    for _ in 0..200 {
        clock(&mut app, Duration::from_millis(16));
    }
    assert_eq!(wrecks(&mut app), 1);
    assert_eq!(images(&app), 4 * 3 + 4 + 4 * 2 + 4 * 2 + 1, "his wreck is still drawn");

    // The field is cleared: only the shadow stays.
    let world = app.world_mut();
    let units: Vec<Entity> = world.query_filtered::<Entity, With<UnitDefIdx>>().iter(world).collect();
    for e in units {
        world.despawn(e);
    }
    clear(world);
    for _ in 0..3 {
        clock(&mut app, Duration::ZERO);
    }
    assert_eq!(images(&app), 1, "the battle's sheets are freed");
}

// ---- F-100 S6: same-tick entity numbering determinism ---------------------

#[test]
fn same_tick_trained_units_keep_identical_sim_ids_with_sprites_and_wrecks() {
    use crate::sim::economy::{Building, ProductionQueue, Stockpiles};
    use crate::sim::{CommandQueue, Order, Position};

    fn make_world(sprited: bool) -> App {
        let c = content();
        let mut app = App::new();
        app.add_plugins(MinimalPlugins)
            .insert_resource(Time::<Fixed>::from_hz(60.0))
            .insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(1.0 / 60.0)))
            .insert_resource(c.clone())
            .insert_resource(Stockpiles::starting(5_000))
            .init_resource::<CommandQueue>()
            .init_resource::<crate::sim::RateReport>()
            .init_resource::<StateHashLog>();
        crate::add_sim_systems(&mut app, Update);
        if sprited {
            app.init_resource::<Assets<Image>>()
                .init_resource::<Assets<bevy::gizmos::GizmoAsset>>()
                .init_gizmo_group::<DefaultGizmoConfigGroup>()
                .add_systems(Update, (crate::ui::attach_visuals, crate::ui::sync_transform));
            crate::ground::add_ground(&mut app);
            add_unit_sprites(&mut app);
            app.insert_resource(art(&c, true));
        }

        let hq = c.building_index("hq").unwrap();
        let foundry = c.building_index("foundry").unwrap();
        let gene_vats = c.building_index("gene_vats").unwrap();
        for (faction, x) in [(Faction::A, -600.0), (Faction::B, 600.0)] {
            app.world_mut().spawn((
                Position(Vec2::new(x, 0.0)),
                Building { def: hq },
                faction,
                ProductionQueue::default(),
                crate::sim::combat::Health::from_building_def(&c, hq),
            ));
            app.world_mut().spawn((
                Position(Vec2::new(x, 150.0)),
                Building { def: foundry },
                faction,
                ProductionQueue::default(),
                crate::sim::combat::Health::from_building_def(&c, foundry),
            ));
            app.world_mut().spawn((
                Position(Vec2::new(x, -150.0)),
                Building { def: gene_vats },
                faction,
                ProductionQueue::default(),
                crate::sim::combat::Health::from_building_def(&c, gene_vats),
            ));
        }
        app
    }

    let mut plain = make_world(false);
    let mut drawn = make_world(true);

    // Tick once so initial buildings receive SimIds and sprites.
    headless::step(&mut plain);
    headless::step(&mut drawn);

    let c = content();
    let bulwark = c.unit_index("bulwark").unwrap();
    let ripper = c.unit_index("ripper").unwrap();
    let foundry = c.building_index("foundry").unwrap();

    // Queue same-tick training on all 4 barracks, plus two same-tick building placements.
    for app in [&mut plain, &mut drawn] {
        let mut q = app.world_mut().query::<(Entity, &Building, &Faction)>();
        let barracks: Vec<_> = q
            .iter(app.world())
            .filter(|(_, b, _)| b.def != c.building_index("hq").unwrap())
            .map(|(e, b, f)| (e, b.def, *f))
            .collect();
        let mut cmds = app.world_mut().resource_mut::<CommandQueue>();
        for (e, bdef, f) in barracks {
            let unit = if bdef == foundry { bulwark } else { ripper };
            cmds.0.push_back(Order::Train { building: e, unit }.issued_by(f));
        }
        cmds.0.push_back(
            Order::Place {
                faction: Faction::A,
                building: foundry,
                pos: Vec2::new(-450.0, 220.0),
            }
            .issued_by(Faction::A),
        );
        cmds.0.push_back(
            Order::Place {
                faction: Faction::B,
                building: foundry,
                pos: Vec2::new(450.0, 220.0),
            }
            .issued_by(Faction::B),
        );
    }

    // In the sprited app only, overflow Bevy 0.19's 128-slot `local_free` buffer
    // so recycled slots reach `shared.free`, placing `s2` (gen 1) on top of `s1`
    // (gen 2) so two simultaneous spawns pop `gen 1` then `gen 2` — inverting
    // `Entity::to_bits()` order relative to fresh gen-0 `!index` order.
    let mut local_free_used = 0usize;
    let mut leave_two_inverted = |app: &mut App| {
        let flush_n = 129 - local_free_used;
        let g0: Vec<Entity> = (0..flush_n)
            .map(|_| app.world_mut().spawn(Transform::default()).id())
            .collect();
        for e in g0 {
            app.world_mut().despawn(e);
        }
        // `local_free` now holds 1 item; `shared.free` holds 128 gen-1 slots.
        let s1 = app.world_mut().spawn(Transform::default()).id(); // gen 1
        for _ in 0..127 {
            let _ = app.world_mut().spawn(Transform::default()).id();
        }
        let s2 = app.world_mut().spawn(Transform::default()).id(); // fresh gen 0
        let pads: Vec<Entity> = (0..125)
            .map(|_| app.world_mut().spawn(Transform::default()).id())
            .collect();
        for e in pads {
            app.world_mut().despawn(e);
        }
        // `local_free` has 126 items: append `s1` (gen 2) and `s2` (gen 1), then flush.
        app.world_mut().despawn(s1);
        app.world_mut().despawn(s2);
        let trigger = app.world_mut().spawn(Transform::default()).id();
        app.world_mut().despawn(trigger);
        local_free_used = 1;
    };
    leave_two_inverted(&mut drawn);

    // Tick once to apply both same-tick Place orders, then advance right up to
    // Ripper completion (1040 ticks) and invert the top two free-list slots again.
    headless::tick(&mut plain, 1);
    headless::tick(&mut drawn, 1);

    headless::tick(&mut plain, 1_039);
    headless::tick(&mut drawn, 1_039);
    leave_two_inverted(&mut drawn);

    headless::tick(&mut plain, 2);
    headless::tick(&mut drawn, 2);

    // Advance up to Bulwark completion (1300 ticks) and invert again.
    headless::tick(&mut plain, 258);
    headless::tick(&mut drawn, 258);
    leave_two_inverted(&mut drawn);

    headless::tick(&mut plain, 20);
    headless::tick(&mut drawn, 20);

    let snapshot = |app: &mut App| {
        let world = app.world_mut();
        let mut q = world.query::<(&SimId, &Faction, Option<&UnitDefIdx>, Option<&Building>, &Position)>();
        let mut rows: Vec<_> = q
            .iter(world)
            .map(|(id, f, u, b, p)| {
                (
                    id.0,
                    matches!(f, Faction::B),
                    u.map(|x| x.0),
                    b.map(|x| x.def),
                    p.0.x.to_bits(),
                    p.0.y.to_bits(),
                )
            })
            .collect();
        rows.sort_unstable();
        rows
    };

    let plain_snap = snapshot(&mut plain);
    let drawn_snap = snapshot(&mut drawn);
    assert_eq!(plain_snap.len(), 12, "6 initial buildings + 2 placed foundries + 2 rippers + 2 bulwarks");
    assert_eq!(plain_snap, drawn_snap, "SimIds diverged under client entity churn");
    let hashes = |app: &App| format!("{:?}", app.world().resource::<StateHashLog>());
    assert_eq!(hashes(&plain), hashes(&drawn), "StateHashLog diverged under client entity churn");
}

// ---- _team layer & nation-accent tinting -----------------------------------

#[test]
fn a_unit_with_team_layer_draws_its_nation_accent_and_frees_it_on_clear() {
    let c = content();
    let ron = r#"(
        units: [
            (unit: "bulwark", ranks: 0, team: true, cell_px: 256, size: 96.0, shadow: (46.0, 24.0)),
        ],
        rates: (idle: 6.0, travel: 12.0, attack: 15.0, death: 12.0),
        windup_ticks: 12,
        death_hold_secs: 0.8,
    )"#;
    let f = SpritesFile::from_ron(ron, &c).unwrap();
    let (asked, paths) = std::sync::mpsc::channel();
    let mut images = Assets::<Image>::default();
    let unit_art = UnitArt::new(
        f,
        &c,
        Handle::default(),
        move |p| {
            asked.send(p).unwrap();
            images.add(Image::default())
        },
        |_| true,
    );

    let bulwark_idx = c.unit_index("bulwark").unwrap();
    let mut app = App::new();
    app.add_plugins(MinimalPlugins)
        .insert_resource(Time::<Fixed>::from_hz(60.0))
        .insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(1.0 / 60.0)))
        .insert_resource(c.clone())
        .init_resource::<MatchState>()
        .add_systems(Update, (crate::ui::attach_visuals, crate::ui::sync_transform));
    add_unit_sprites(&mut app);
    app.insert_resource(unit_art);

    let e_a = app
        .world_mut()
        .spawn((
            crate::sim::Position(Vec2::new(-100.0, 0.0)),
            UnitDefIdx(bulwark_idx),
            crate::sim::UnitKind::Soldier,
            Faction::A,
        ))
        .id();
    let e_b = app
        .world_mut()
        .spawn((
            crate::sim::Position(Vec2::new(100.0, 0.0)),
            UnitDefIdx(bulwark_idx),
            crate::sim::UnitKind::Soldier,
            Faction::B,
        ))
        .id();

    headless::tick(&mut app, 3);
    let requested: Vec<String> = paths.try_iter().collect();
    assert_eq!(requested.len(), 8, "4 base clips + 4 _team clips: {requested:?}");
    assert!(requested.iter().any(|p| p == "sprites/bulwark/bulwark_idle_team.png"));

    // Without NationRules, TeamLayer falls back to SIDE_COLORS.
    let team_color_of = |app: &mut App, parent: Entity| {
        let world = app.world_mut();
        let children: Vec<Entity> = world.get::<Children>(parent).unwrap().iter().collect();
        children
            .into_iter()
            .find_map(|ch| {
                world.get::<TeamLayer>(ch)?;
                Some((
                    world.get::<Sprite>(ch).unwrap().color,
                    world.get::<Sprite>(ch).unwrap().rect,
                    world.get::<Transform>(ch).unwrap().translation.z,
                ))
            })
            .unwrap()
    };
    let (ca, ra, za) = team_color_of(&mut app, e_a);
    let (cb, _, _) = team_color_of(&mut app, e_b);
    assert_eq!(ca, crate::client::SIDE_COLORS[0]);
    assert_eq!(cb, crate::client::SIDE_COLORS[1]);
    assert_eq!(ra, app.world().get::<Sprite>(e_a).unwrap().rect);
    assert!(za > 0.0 && za < LAYER_STEP);

    // Install NationRules: TeamLayer updates dynamically to nations.ron accent RGB.
    let house_id = c.nations.iter().position(|n| n.id == "house").unwrap();
    let forge_id = c.nations.iter().position(|n| n.id == "forgeborn").unwrap();
    crate::sim::nation::install(
        app.world_mut(),
        &[Some("house".to_string()), Some("forgeborn".to_string())],
    )
    .unwrap();
    headless::step(&mut app);
    let (ha, _, _) = team_color_of(&mut app, e_a);
    let (fb, _, _) = team_color_of(&mut app, e_b);
    assert_eq!(ha, Color::linear_rgb(c.nations[house_id].accent.0, c.nations[house_id].accent.1, c.nations[house_id].accent.2));
    assert_eq!(fb, Color::linear_rgb(c.nations[forge_id].accent.0, c.nations[forge_id].accent.1, c.nations[forge_id].accent.2));

    // Death preserves the team accent on the wreck.
    app.world_mut().despawn(e_a);
    headless::tick(&mut app, 2);
    let wreck = app.world_mut().query_filtered::<Entity, With<Wreck>>().single(app.world()).unwrap();
    let (wc, _, _) = team_color_of(&mut app, wreck);
    assert_eq!(wc, ha);

    // Clearing the field releases both base and _team sheets.
    app.world_mut().despawn(e_b);
    clear(app.world_mut());
    headless::tick(&mut app, 2);
    let art_res = app.world().resource::<UnitArt>();
    assert!(art_res.sets[&bulwark_idx].sheets.is_empty());
    assert!(art_res.sets[&bulwark_idx].team.is_none());
}

#[test]
fn worker_drills_while_harvesting_and_faces_deposit() {
    let mut app = sprited();
    let c = content();
    let worker_idx = c.unit_index("worker").unwrap();
    let node = app
        .world_mut()
        .spawn((
            Position(Vec2::new(100.0, 0.0)),
            crate::sim::ResourceNode { amount: 500 },
        ))
        .id();
    let worker = app
        .world_mut()
        .spawn((
            Position(Vec2::new(60.0, 0.0)),
            UnitDefIdx(worker_idx),
            crate::sim::UnitKind::Worker,
            Faction::A,
            GatherTarget(node),
            GatherPhase::Harvesting { ticks_left: 90 },
        ))
        .id();

    let mut seen_frames = Vec::new();
    for _ in 0..40 {
        headless::step(&mut app);
        if let Some(anim) = app.world().get::<UnitAnim>(worker) {
            assert_eq!(anim.clip, Clip::Attack, "Worker loops attack/drill clip while harvesting");
            assert_eq!(anim.facing, 2, "Worker faces east toward deposit");
            seen_frames.push(anim.frame());
        }
    }
    assert!(seen_frames.contains(&0), "starts at frame 0: {seen_frames:?}");
    assert!(
        seen_frames.iter().any(|&f| f >= HIT_FRAME),
        "advances past HIT_FRAME instead of stalling in wind-up: {seen_frames:?}"
    );
    let wrapped = seen_frames.windows(2).any(|w| w[1] < w[0]);
    assert!(wrapped, "gathering clip wraps smoothly across FRAMES: {seen_frames:?}");
}
