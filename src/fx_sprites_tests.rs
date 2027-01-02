use std::path::Path;
use std::time::Duration;

use bevy::asset::RenderAssetUsages;
use bevy::time::TimeUpdateStrategy;

use super::*;
use crate::battle_fx::{add_battle_fx, CombatFxState, FxEvent, HitFlashes};
use crate::camera::{add_battle_camera, CameraShake};
use crate::headless::{self, MatchSettings};
use crate::sim::battle::{BattleSetup, General, Roster};
use crate::sim::content::Content;
use crate::sim::economy::{Building, UnitDefIdx};
use crate::sim::replay::StateHashLog;
use crate::sim::{Faction, Position};
use crate::unit_sprites::{Sight, TeamLayer, UnitAnim};

fn data_dir() -> std::path::PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("assets/data")
}

fn sprites_dir() -> std::path::PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("assets/sprites/fx")
}

fn read_rgba_png(path: &Path) -> (u32, u32, Vec<u8>) {
    let data = std::fs::read(path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
    let img = bevy::image::Image::from_buffer(
        &data,
        bevy::image::ImageType::Extension("png"),
        bevy::image::CompressedImageFormats::NONE,
        true,
        bevy::image::ImageSampler::Default,
        RenderAssetUsages::MAIN_WORLD,
    )
    .expect("valid PNG");
    (img.width(), img.height(), img.data.expect("decoded RGBA"))
}

fn stub_art() -> FxArt {
    let file = FxSpritesFile::load_from_dir(&data_dir()).unwrap();
    FxArt::new(file, |_| Handle::default(), |_| true)
}

#[test]
fn fx_sprites_ron_loads_and_validates_all_10_sheets_on_disk() {
    let file = FxSpritesFile::load_from_dir(&data_dir()).unwrap();
    assert_eq!(file.effects.len(), 10);
    for d in &file.effects {
        let path = sprites_dir().join(format!("{}.png", d.id));
        let (w, h, px) = read_rgba_png(&path);
        assert_eq!(w, d.cell_px * FX_FRAMES as u32, "{} width", d.id);
        assert_eq!(h, d.cell_px, "{} height", d.id);
        let c = d.cell_px as usize;
        let stride = w as usize * 4;
        for f in 0..FX_FRAMES {
            let mut nonempty = 0usize;
            let mut margin = c;
            for y in 0..c {
                for x in 0..c {
                    let a = px[y * stride + (f * c + x) * 4 + 3];
                    if a > 16 {
                        nonempty += 1;
                    }
                    if a > 8 {
                        margin = margin.min(y).min(x).min(c - 1 - y).min(c - 1 - x);
                    }
                }
            }
            assert!(nonempty > 0, "{} frame {f} is empty", d.id);
            if d.id == "fx_beam" {
                let mut diff = 0.0f32;
                for y in 0..c {
                    let l = y * stride + (f * c) * 4;
                    let r = y * stride + (f * c + c - 1) * 4;
                    for ch in 0..4 {
                        diff += (px[l + ch] as f32 - px[r + ch] as f32).abs();
                    }
                }
                let mean = diff / (c as f32 * 4.0);
                assert!(mean < 4.0, "fx_beam frame {f} wrap seam too high: {mean:.2}");
            } else {
                assert!(margin >= 2, "{} frame {f} margin too tight: {margin}px", d.id);
            }
        }
    }
}

#[test]
fn malformed_fx_sprites_ron_is_rejected() {
    let missing = r#"(
        effects: [ (id: "fx_nemesis", cell_px: 256, size: 112.0, fps: 14.5, loops: false) ],
        hit_flash_secs: 0.08,
        general_death_shake: (amplitude: 9.0, duration: 0.34),
        hq_death_shake: (amplitude: 14.0, duration: 0.48),
    )"#;
    assert!(FxSpritesFile::from_ron(missing).is_err());

    let bad_name = missing.replace("fx_nemesis", "fx_nope");
    assert!(FxSpritesFile::from_ron(&bad_name).is_err());

    let valid = std::fs::read_to_string(data_dir().join(FX_SPRITES_FILE)).unwrap();
    let bad_fps = valid.replace("fps: 14.5", "fps: 0.0");
    assert!(FxSpritesFile::from_ron(&bad_fps).is_err());
    let bad_flash = valid.replace("hit_flash_secs: 0.08", "hit_flash_secs: -1.0");
    assert!(FxSpritesFile::from_ron(&bad_flash).is_err());
}

#[test]
fn fx_sprites_spawn_animate_and_despawn_for_combat_events() {
    let mut app = App::new();
    app.add_plugins(MinimalPlugins)
        .insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(0.05)))
        .init_resource::<CombatFxState>()
        .insert_resource(stub_art());
    add_fx_sprites(&mut app);

    let events = vec![
        FxEventKind::NemesisCrit { pos: Vec2::ZERO },
        FxEventKind::Beam { from: Vec2::ZERO, to: Vec2::new(192.0, 0.0), color: Color::WHITE },
        FxEventKind::Bolt { from: Vec2::ZERO, to: Vec2::new(80.0, 0.0), color: Color::WHITE },
        FxEventKind::Slash { center: Vec2::ZERO, dir: Vec2::X, color: Color::WHITE },
        FxEventKind::Slam { center: Vec2::ZERO, color: Color::WHITE },
        FxEventKind::HitSpark { pos: Vec2::ZERO },
        FxEventKind::BuildingExplosion { pos: Vec2::ZERO },
        FxEventKind::Dust { pos: Vec2::ZERO, scale: 1.0 },
    ];
    for kind in events {
        app.world_mut().resource_mut::<CombatFxState>().pending_sprites.push(FxEvent {
            kind,
            age: 0.0,
            duration: 0.3,
        });
    }

    app.update();
    // 1 nemesis + 3 beam segments (192 / 64) + 1 muzzle + 1 slash + 1 slam + 1 hit + 1 explosion + 1 dust = 10
    let count = app.world_mut().query::<&FxSprite>().iter(app.world()).count();
    assert_eq!(count, 10, "expected 10 spawned FX sprite entities, got {count}");

    // Advance well past every one-shot clip duration (longest is explosion: 8 / 14 = 0.57s).
    for _ in 0..20 {
        app.update();
    }
    let remaining = app.world_mut().query::<&FxSprite>().iter(app.world()).count();
    assert_eq!(remaining, 0, "expected all one-shot FX sprites to despawn, left {remaining}");
}

#[test]
fn damaged_and_critical_buildings_spawn_smoke_and_fire_and_clean_up() {
    let mut app = App::new();
    app.add_plugins(MinimalPlugins)
        .insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(0.05)))
        .init_resource::<CombatFxState>()
        .insert_resource(stub_art());
    add_fx_sprites(&mut app);

    let b = app
        .world_mut()
        .spawn((
            Building { def: 0 },
            Position(Vec2::new(40.0, 20.0)),
            Health { current: 500, max: 1000 },
        ))
        .id();
    app.update();
    let kinds = |app: &mut App| -> Vec<FxKind> {
        let mut v: Vec<FxKind> = app
            .world_mut()
            .query::<&BuildingHazardFx>()
            .iter(app.world())
            .map(|h| h.kind)
            .collect();
        v.sort();
        v
    };
    assert_eq!(kinds(&mut app), vec![FxKind::Smoke]);

    app.world_mut().get_mut::<Health>(b).unwrap().current = 200;
    app.update();
    assert_eq!(kinds(&mut app), vec![FxKind::Smoke, FxKind::Fire]);

    // Repair back to full: both hazard FX despawn.
    app.world_mut().get_mut::<Health>(b).unwrap().current = 1000;
    app.update();
    assert!(kinds(&mut app).is_empty());

    // Damage again, then destroy building: both despawn.
    app.world_mut().get_mut::<Health>(b).unwrap().current = 100;
    app.update();
    assert_eq!(kinds(&mut app), vec![FxKind::Smoke, FxKind::Fire]);
    app.world_mut().despawn(b);
    app.update();
    assert!(kinds(&mut app).is_empty());
}

#[test]
fn hit_flash_brightens_dressed_unit_and_restores_color_after_duration() {
    let content = Content::load_from_dir(&data_dir()).unwrap();
    let mut app = App::new();
    app.add_plugins(MinimalPlugins)
        .insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(0.05)))
        .insert_resource(content)
        .init_resource::<crate::sim::MatchState>()
        .init_resource::<Assets<bevy::gizmos::GizmoAsset>>()
        .init_gizmo_group::<DefaultGizmoConfigGroup>()
        .insert_resource(stub_art());
    add_battle_fx(&mut app);

    let team_col = Color::srgb(0.2, 0.7, 1.0);
    let mut anim = UnitAnim::new(
        0,
        0,
        Sight {
            pos: Vec2::ZERO,
            cooldown: 0,
            target: None,
            gathering: false,
        },
        0,
    );
    anim.team_color = Some(team_col);
    let mut team_child = Entity::PLACEHOLDER;
    let unit = app
        .world_mut()
        .spawn((anim, Sprite::default()))
        .with_children(|c| {
            team_child = c.spawn((TeamLayer, Sprite { color: team_col, ..default() })).id();
        })
        .id();

    app.world_mut().resource_mut::<HitFlashes>().trigger(unit, 0.08);
    app.update();
    let lin = app.world().get::<Sprite>(unit).unwrap().color.to_linear();
    assert!(lin.red > 1.5, "expected bright hit flash, got {lin:?}");
    let t_lin = app.world().get::<Sprite>(team_child).unwrap().color.to_linear();
    assert!(
        t_lin.blue > 1.5 && t_lin.red > team_col.to_linear().red * 2.0,
        "expected team child flash, got {t_lin:?}"
    );

    // Two more 0.05 s updates expire the 0.08 s flash and restore base/team colors.
    app.update();
    app.update();
    assert_eq!(app.world().get::<Sprite>(unit).unwrap().color, Color::WHITE);
    assert_eq!(app.world().get::<Sprite>(team_child).unwrap().color, team_col);
    assert!(app.world().resource::<HitFlashes>().timers.is_empty());
}

#[test]
fn general_and_hq_death_trigger_camera_shake_and_settle_cleanly() {
    let content = Content::load_from_dir(&data_dir()).unwrap();
    let hq_def = content.building_index("hq").unwrap();
    let gen_def = content.general_index("general_focus").unwrap();

    let mut app = App::new();
    app.add_plugins((MinimalPlugins, TransformPlugin))
        .insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(0.05)))
        .insert_resource(content)
        .init_resource::<ButtonInput<KeyCode>>()
        .init_resource::<ButtonInput<MouseButton>>()
        .init_resource::<crate::client::CursorWorld>()
        .add_message::<bevy::input::mouse::MouseWheel>()
        .init_resource::<crate::sim::MatchState>()
        .init_resource::<Assets<bevy::gizmos::GizmoAsset>>()
        .init_gizmo_group::<DefaultGizmoConfigGroup>()
        .insert_resource(stub_art())
        .add_systems(Update, crate::sim::victory::match_end);
    add_battle_camera(&mut app);
    add_battle_fx(&mut app);

    let start = Vec3::new(0.0, 0.0, 0.0);
    let cam = app
        .world_mut()
        .spawn((
            Camera2d,
            Transform::from_translation(start),
            Projection::Orthographic(OrthographicProjection::default_2d()),
        ))
        .id();
    let gen = app
        .world_mut()
        .spawn((General, UnitDefIdx(gen_def), Faction::B, Position(Vec2::ZERO), Health { current: 50, max: 50 }))
        .id();
    let hq = app
        .world_mut()
        .spawn((Building { def: hq_def }, Faction::B, Position(Vec2::new(100.0, 0.0)), Health { current: 500, max: 500 }))
        .id();

    app.update();
    app.world_mut().despawn(gen);
    app.update();
    assert!(app.world().resource::<CameraShake>().is_active(), "General death should trigger shake");

    for _ in 0..10 {
        app.update();
    }
    assert!(!app.world().resource::<CameraShake>().is_active());
    assert!(app.world().get::<Transform>(cam).unwrap().translation.distance(start) < 1e-4);

    app.world_mut().despawn(hq);
    app.update();
    assert!(app.world().resource::<CameraShake>().is_active(), "HQ death should trigger shake");
    assert!(
        app.world()
            .resource::<CombatFxState>()
            .events
            .iter()
            .any(|e| matches!(e.kind, FxEventKind::BuildingExplosion { .. }))
    );

    crate::battle_fx::clear(app.world_mut());
    assert!(!app.world().resource::<CameraShake>().is_active());
    assert!(app.world().get::<Transform>(cam).unwrap().translation.distance(start) < 1e-4);
}

#[test]
fn clear_and_release_all_free_every_fx_entity_and_sheet_handle() {
    let mut app = App::new();
    app.add_plugins(MinimalPlugins)
        .insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(0.05)))
        .init_resource::<CombatFxState>()
        .insert_resource(stub_art());
    add_fx_sprites(&mut app);

    app.world_mut().resource_mut::<CombatFxState>().pending_sprites.push(FxEvent {
        kind: FxEventKind::NemesisCrit { pos: Vec2::ZERO },
        age: 0.0,
        duration: 0.5,
    });
    app.world_mut().spawn((Building { def: 0 }, Position(Vec2::ZERO), Health { current: 100, max: 1000 }));
    app.update();
    assert!(app.world_mut().query::<&FxSprite>().iter(app.world()).count() >= 3);
    assert!(!app.world().resource::<FxArt>().sheets.is_empty());

    clear(app.world_mut());
    release_all(app.world_mut());
    assert_eq!(app.world_mut().query::<&FxSprite>().iter(app.world()).count(), 0);
    assert_eq!(app.world_mut().query::<&BuildingHazardFx>().iter(app.world()).count(), 0);
    assert!(app.world().resource::<FxArt>().sheets.is_empty());
}

#[test]
fn fx_sprites_hit_flash_and_shake_do_not_change_sim_hashes() {
    let content = Content::load_from_dir(&data_dir()).unwrap();
    let army = || Roster::default().unit("sentinel").unit("bulwark").unit("arclight");
    let battle = BattleSetup::default()
        .with_general(Faction::A, "general_focus")
        .with_general(Faction::B, "general_synthesis")
        .with_roster(Faction::A, army())
        .with_roster(Faction::B, army());
    let settings = MatchSettings::default().with_seed(17).with_battle(battle).with_hashing(true);

    let mut plain = headless::battle(content.clone(), &settings).unwrap();
    let mut juiced = headless::battle(content, &settings).unwrap();
    juiced
        .add_plugins(TransformPlugin)
        .insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(1.0 / 60.0)))
        .init_resource::<ButtonInput<KeyCode>>()
        .init_resource::<ButtonInput<MouseButton>>()
        .init_resource::<crate::client::CursorWorld>()
        .add_message::<bevy::input::mouse::MouseWheel>()
        .init_resource::<Assets<Image>>()
        .init_resource::<Assets<bevy::gizmos::GizmoAsset>>()
        .init_gizmo_group::<DefaultGizmoConfigGroup>()
        .insert_resource(stub_art())
        .add_systems(Update, (crate::ui::attach_visuals, crate::ui::sync_transform));
    add_battle_camera(&mut juiced);
    add_battle_fx(&mut juiced);
    add_fx_sprites(&mut juiced);
    juiced.world_mut().spawn((
        Camera2d,
        Transform::default(),
        Projection::Orthographic(OrthographicProjection::default_2d()),
    ));

    headless::tick(&mut plain, 1_500);
    headless::tick(&mut juiced, 1_500);
    let hashes = |app: &App| format!("{:?}", app.world().resource::<StateHashLog>());
    assert_eq!(hashes(&plain), hashes(&juiced));
}
