//! Tests for the building and resource sprite player (Step 4).

use super::*;
use crate::sim::economy::QueuedUnit;
use crate::sim::replay::StateHashLog;
use bevy::time::TimeUpdateStrategy;
use std::time::Duration;

fn dir() -> std::path::PathBuf {
    std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("assets/data")
}
fn content() -> Content {
    Content::load_from_dir(&dir()).unwrap()
}
fn file() -> BaseSpritesFile {
    BaseSpritesFile::load_from_dir(&dir(), &content()).unwrap()
}

fn fake_art(c: &Content, loaded: bool) -> BaseArt {
    let mut images = Assets::<Image>::default();
    BaseArt::new(
        file(),
        c,
        Handle::default(),
        move |_| images.add(Image::default()),
        move |_| loaded,
    )
}

#[test]
fn every_shipped_base_sheet_exists_at_its_declared_size() {
    let assets = dir().parent().unwrap().to_path_buf();
    let f = file();
    let c = content();
    assert_eq!(f.buildings.len(), 4);
    for b in &f.buildings {
        for clip in BuildingClip::ALL {
            for suffix in ["", "_team"] {
                let p = format!("sprites/{}/{}_{}{suffix}.png", b.asset, b.asset, clip.name());
                let png = std::fs::read(assets.join(&p)).unwrap_or_else(|e| panic!("{p}: {e}"));
                let u32_be = |at: usize| u32::from_be_bytes(png[at..at + 4].try_into().unwrap());
                let want_w = b.cell_px * clip.frames() as u32;
                let want_h = b.cell_px;
                assert_eq!((u32_be(16), u32_be(20)), (want_w, want_h), "{p}");
            }
        }
    }
    for s in AlloyState::ALL {
        let p = format!("sprites/{}/{}_{}.png", f.alloy.asset, f.alloy.asset, s.name());
        let png = std::fs::read(assets.join(&p)).unwrap_or_else(|e| panic!("{p}: {e}"));
        let u32_be = |at: usize| u32::from_be_bytes(png[at..at + 4].try_into().unwrap());
        assert_eq!((u32_be(16), u32_be(20)), (f.alloy.cell_px, f.alloy.cell_px), "{p}");
    }
    for clip in WellClip::ALL {
        for suffix in ["", "_team"] {
            let p = format!("sprites/{}/{}_{}{suffix}.png", f.ley_well.asset, f.ley_well.asset, clip.name());
            let png = std::fs::read(assets.join(&p)).unwrap_or_else(|e| panic!("{p}: {e}"));
            let u32_be = |at: usize| u32::from_be_bytes(png[at..at + 4].try_into().unwrap());
            assert_eq!((u32_be(16), u32_be(20)), (f.ley_well.cell_px * 8, f.ley_well.cell_px), "{p}");
        }
    }
    let _ = c;
}

#[test]
fn a_bad_base_sprite_file_is_refused() {
    let c = content();
    let good = std::fs::read_to_string(dir().join(BASE_SPRITES_FILE)).unwrap();
    assert!(BaseSpritesFile::from_ron(&good, &c).is_ok());
    for (from, to, why) in [
        ("building: \"hq\"", "building: \"citadel\"", "unknown building"),
        ("cell_px: 640", "cell_px: 0", "invalid size"),
        ("idle: 6.0", "idle: 0.0", "rate"),
    ] {
        let err = BaseSpritesFile::from_ron(&good.replacen(from, to, 1), &c).unwrap_err();
        assert!(err.contains(why), "{err}");
    }
}

#[test]
fn building_switches_work_damaged_critical_and_leaves_ruin_on_destruction() {
    let c = content();
    let hq = c.building_index("hq").unwrap();
    let mut app = App::new();
    app.add_plugins(MinimalPlugins)
        .insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(1.0 / 60.0)))
        .insert_resource(c.clone())
        .insert_resource(fake_art(&c, true));
    add_base_sprites(&mut app);

    let e = app
        .world_mut()
        .spawn((
            Building { def: hq },
            Faction::A,
            Position(Vec2::new(20.0, -30.0)),
            Health { current: 100, max: 100 },
            ProductionQueue::default(),
            Sprite::from_color(Color::WHITE, Vec2::splat(56.0)),
            Transform::default(),
        ))
        .id();
    app.update();
    assert_eq!(app.world().get::<BuildingAnim>(e).unwrap().clip, BuildingClip::Idle);

    app.world_mut().get_mut::<ProductionQueue>(e).unwrap().items.push_back(QueuedUnit {
        unit: 0,
        ticks_left: 60,
    });
    app.update();
    assert_eq!(app.world().get::<BuildingAnim>(e).unwrap().clip, BuildingClip::Work);

    app.world_mut().get_mut::<Health>(e).unwrap().current = 50;
    app.update();
    assert_eq!(app.world().get::<BuildingAnim>(e).unwrap().clip, BuildingClip::Damaged);

    app.world_mut().get_mut::<Health>(e).unwrap().current = 20;
    app.update();
    assert_eq!(app.world().get::<BuildingAnim>(e).unwrap().clip, BuildingClip::Critical);

    app.world_mut().despawn(e);
    app.update();
    let ruins = app.world_mut().query::<&BuildingRuin>().iter(app.world()).count();
    assert_eq!(ruins, 1);

    clear(app.world_mut());
    assert_eq!(app.world_mut().query::<&BuildingRuin>().iter(app.world()).count(), 0);
}

#[test]
fn alloy_node_shrinks_across_full_half_low_empty() {
    let c = content();
    let mut app = App::new();
    app.add_plugins(MinimalPlugins)
        .insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(1.0 / 60.0)))
        .insert_resource(c.clone())
        .insert_resource(fake_art(&c, true));
    add_base_sprites(&mut app);

    let e = app
        .world_mut()
        .spawn((
            ResourceNode { amount: 1500 },
            Position(Vec2::ZERO),
            Sprite::from_color(Color::WHITE, Vec2::splat(34.0)),
            Transform::default(),
        ))
        .id();
    app.update();
    assert_eq!(app.world().get::<AlloyNodeAnim>(e).unwrap().state, AlloyState::Full);
    app.world_mut().get_mut::<ResourceNode>(e).unwrap().amount = 750;
    app.update();
    assert_eq!(app.world().get::<AlloyNodeAnim>(e).unwrap().state, AlloyState::Half);
    app.world_mut().get_mut::<ResourceNode>(e).unwrap().amount = 300;
    app.update();
    assert_eq!(app.world().get::<AlloyNodeAnim>(e).unwrap().state, AlloyState::Low);
    app.world_mut().get_mut::<ResourceNode>(e).unwrap().amount = 0;
    app.update();
    assert_eq!(app.world().get::<AlloyNodeAnim>(e).unwrap().state, AlloyState::Empty);
}

#[test]
fn ley_well_switches_idle_held_contested_and_tints_runes() {
    let c = content();
    let mut app = App::new();
    app.add_plugins(MinimalPlugins)
        .insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(1.0 / 60.0)))
        .insert_resource(c.clone())
        .init_resource::<crate::sim::Stockpiles>()
        .insert_resource(fake_art(&c, true));
    app.add_systems(Update, crate::sim::three::channel);
    add_base_sprites(&mut app);

    crate::sim::three::install(app.world_mut(), crate::sim::three::EconomyMode::ThreeResource).unwrap();
    crate::sim::three::spawn_wells(app.world_mut(), Vec2::new(-400.0, 0.0), Vec2::new(400.0, 0.0));
    let (e, well_pos) = {
        let mut q = app.world_mut().query::<(Entity, &Position, &LeyWell)>();
        let (e, p, _) = q.iter(app.world()).next().unwrap();
        (e, p.0)
    };
    app.world_mut()
        .entity_mut(e)
        .insert((Sprite::from_color(Color::WHITE, Vec2::splat(30.0)), Transform::default()));
    app.update();
    assert_eq!(app.world().get::<LeyWellAnim>(e).unwrap().clip, WellClip::Idle);

    let worker = c.unit_index("worker").unwrap();
    app.world_mut().spawn((
        Position(well_pos),
        crate::sim::economy::UnitDefIdx(worker),
        Faction::A,
    ));
    app.update();
    assert_eq!(app.world().get::<LeyWellAnim>(e).unwrap().clip, WellClip::Held);
    assert_eq!(app.world().get::<LeyWellAnim>(e).unwrap().team_color, crate::client::SIDE_COLORS[0]);

    app.world_mut().spawn((
        Position(well_pos),
        crate::sim::economy::UnitDefIdx(worker),
        Faction::B,
    ));
    app.update();
    assert_eq!(app.world().get::<LeyWellAnim>(e).unwrap().clip, WellClip::Contested);
    assert_eq!(app.world().get::<LeyWellAnim>(e).unwrap().team_color, crate::client::WELL_CONTESTED_COLOR);
}

#[test]
fn only_base_sheets_on_field_load_and_release_all_frees_them() {
    let c = content();
    let hq = c.building_index("hq").unwrap();
    let (asked, paths) = std::sync::mpsc::channel();
    let mut images = Assets::<Image>::default();
    let art = BaseArt::new(
        file(),
        &c,
        Handle::default(),
        move |p| {
            asked.send(p).unwrap();
            images.add(Image::default())
        },
        |_| true,
    );
    let mut app = App::new();
    app.add_plugins(MinimalPlugins)
        .insert_resource(c)
        .insert_resource(art);
    add_base_sprites(&mut app);

    app.update();
    assert_eq!(paths.try_iter().count(), 0, "nothing loads with an empty field");

    app.world_mut().spawn((
        Building { def: hq },
        Faction::A,
        Position(Vec2::ZERO),
        Sprite::from_color(Color::WHITE, Vec2::splat(56.0)),
        Transform::default(),
    ));
    app.update();
    assert_eq!(paths.try_iter().count(), 10, "only HQ's 5 base + 5 team sheets loaded");

    release_all(app.world_mut());
    let art = app.world().resource::<BaseArt>();
    assert!(art.buildings[&hq].base.is_none());
    assert!(art.buildings[&hq].team.is_none());
    assert!(art.alloy.states.is_none());
    assert!(art.ley_well.base.is_none());
}

#[test]
fn a_skirmish_plays_identically_with_and_without_base_sprites() {
    fn build(with_art: bool) -> App {
        let c = content();
        let alloy = c.economy.starting_alloy;
        let mut app = App::new();
        app.add_plugins(MinimalPlugins)
            .insert_resource(Time::<Fixed>::from_hz(60.0))
            .insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(1.0 / 60.0)))
            .insert_resource(c.clone())
            .insert_resource(crate::sim::Stockpiles::starting(alloy))
            .init_resource::<crate::sim::CommandQueue>()
            .init_resource::<crate::sim::RateReport>()
            .init_resource::<StateHashLog>();
        crate::add_sim_systems(&mut app, Update);
        let hq = c.building_index("hq").unwrap();
        for (f, x) in [(Faction::A, -400.0), (Faction::B, 400.0)] {
            app.world_mut().spawn((
                Position(Vec2::new(x, 0.0)),
                Building { def: hq },
                f,
                ProductionQueue::default(),
                Health::from_building_def(&c, hq),
                Sprite::from_color(Color::WHITE, Vec2::splat(56.0)),
                Transform::default(),
            ));
        }
        if with_art {
            app.insert_resource(fake_art(&c, true));
            add_base_sprites(&mut app);
        }
        app
    }
    let (mut plain, mut drawn) = (build(false), build(true));
    for _ in 0..300 {
        crate::headless::step(&mut plain);
        crate::headless::step(&mut drawn);
    }
    assert_eq!(
        format!("{:?}", plain.world().resource::<StateHashLog>()),
        format!("{:?}", drawn.world().resource::<StateHashLog>()),
    );
}
