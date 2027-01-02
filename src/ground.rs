//! Battlefield ground, grounded placeholder shadows, side-colour rings, and
//! unified Y-sorting (ART step 2, client only).
//!
//! Presentation. It reads the sim and changes none of it: the tiled Ashland
//! texture sits well below units and wells, every standing unit/building gets a
//! soft oval shadow (removed once sprite sheets take over), side rings use
//! `SIDE_COLORS` so even mirror matches read clearly, and `depth(y, base)`
//! orders lower-on-screen entities in front.

use bevy::prelude::*;

use crate::client::{unit_size, BUILDING_SIZE, SIDE_COLORS};
use crate::sim::battle::General;
use crate::sim::{Building, Faction, Position, UnitKind};
use crate::unit_sprites::{shadow_image, UnitAnim};

/// Seamless 512×512 top-down Ashland tile baked by
/// `assets/art/ground/generate_ashland.py`.
pub const GROUND_TILE_PATH: &str = "sprites/ground/ashland.png";
/// World extent covered by the tiled ground plane (wide enough for campaign
/// battlefields at `BATTLE_SCALE = 1.4` and normal skirmish panning).
pub const GROUND_WORLD_SIZE: Vec2 = Vec2::new(4096.0, 3072.0);
/// Stretch value for `SpriteImageMode::Tiled` (`0.5` keeps 512 px crisp on 2×
/// Retina without noisy repetition).
pub const GROUND_STRETCH: f32 = 0.5;

// ---- unified Z-layer stack -------------------------------------------------

pub const GROUND_Z: f32 = -10.0;
pub const WELL_Z: f32 = -0.5;
pub const LYING_Z: f32 = 0.30;
pub const FX_GROUND_Z: f32 = 0.45;
pub const STANDING_Z: f32 = 0.75;
pub const FX_Z: f32 = 1.20;
const SHADOW_OFFSET_Z: f32 = -1e-5;

/// Lower on the screen is nearer, so it is drawn in front.
pub fn depth(y: f32, base: f32) -> f32 {
    base - (y * 1e-4).clamp(-0.2, 0.2)
}

/// Side-ring colour from `SIDE_COLORS` (not nation colour), so mirror matches
/// remain immediately distinguishable.
pub fn side_ring_color(faction: Faction) -> Color {
    SIDE_COLORS[if faction == Faction::A { 0 } else { 1 }]
}

/// 55°-foreshortened elliptical ground ring half-extents.
pub fn side_ring_radii(kind: UnitKind, is_general: bool) -> Vec2 {
    if is_general {
        Vec2::new(28.0, 15.0)
    } else {
        let s = unit_size(kind);
        Vec2::new(s * 0.72, s * 0.39)
    }
}

// ---- components & resources ------------------------------------------------

/// Marker for the tiled battlefield ground plane.
#[derive(Component)]
pub struct BattleGround;

/// Child oval shadow spawned under unsprited units and buildings.
#[derive(Component)]
struct PlaceholderShadow;

/// Marker on an unsprited entity that currently carries a [`PlaceholderShadow`].
#[derive(Component)]
struct HasPlaceholderShadow;

#[derive(Resource)]
struct GroundShadowTexture(Handle<Image>);

/// Everything [`add_ground`] registers in `Update`, for callers that gate
/// battle presentation (e.g. `campaign_view::BattleView`).
#[derive(SystemSet, Debug, Clone, PartialEq, Eq, Hash)]
pub struct GroundLayer;

/// Register ground, placeholder shadows, and side-colour rings on `app`.
/// **The one definition**, shared by skirmish, campaign battles, showcase, and
/// headless tests (F-004).
pub fn add_ground(app: &mut App) {
    app.add_systems(Startup, spawn_ground).add_systems(
        Update,
        (
            attach_placeholder_shadows,
            remove_placeholder_shadows_on_dressed,
            draw_side_rings,
        )
            .chain()
            .in_set(GroundLayer),
    );
}

fn spawn_ground(
    server: Option<Res<AssetServer>>,
    images: Option<ResMut<Assets<Image>>>,
    mut commands: Commands,
) {
    if let Some(mut images) = images {
        commands.insert_resource(GroundShadowTexture(images.add(shadow_image())));
    }
    let Some(server) = server else { return };
    commands.spawn((
        BattleGround,
        Sprite {
            image: server.load(GROUND_TILE_PATH),
            custom_size: Some(GROUND_WORLD_SIZE),
            image_mode: SpriteImageMode::Tiled {
                tile_x: true,
                tile_y: true,
                stretch_value: GROUND_STRETCH,
            },
            ..default()
        },
        Transform::from_xyz(0.0, 0.0, GROUND_Z),
    ));
}

#[allow(clippy::type_complexity)]
fn attach_placeholder_shadows(
    tex: Option<Res<GroundShadowTexture>>,
    targets: Query<
        (Entity, Option<&UnitKind>, Has<Building>),
        (
            With<Sprite>,
            Without<UnitAnim>,
            Without<crate::base_sprites::BuildingAnim>,
            Without<HasPlaceholderShadow>,
            Or<(With<UnitKind>, With<Building>)>,
        ),
    >,
    mut commands: Commands,
) {
    let Some(tex) = tex else { return };
    for (e, kind, is_building) in &targets {
        let size = if is_building {
            BUILDING_SIZE
        } else {
            kind.map_or(20.0, |k| unit_size(*k))
        };
        let shadow_size = Vec2::new(size * 1.15, size * 0.56);
        let offset_y = -size * 0.42;
        commands
            .entity(e)
            .insert(HasPlaceholderShadow)
            .with_children(|c| {
                c.spawn((
                    PlaceholderShadow,
                    Sprite {
                        image: tex.0.clone(),
                        custom_size: Some(shadow_size),
                        ..default()
                    },
                    Transform::from_xyz(0.0, offset_y, SHADOW_OFFSET_Z),
                ));
            });
    }
}

#[allow(clippy::type_complexity)] // Bevy query filter matches repo convention (see ui.rs, unit_sprites.rs)
fn remove_placeholder_shadows_on_dressed(
    dressed: Query<
        (Entity, Option<&Children>),
        (
            Or<(With<UnitAnim>, With<crate::base_sprites::BuildingAnim>)>,
            With<HasPlaceholderShadow>,
        ),
    >,
    shadows: Query<(), With<PlaceholderShadow>>,
    mut commands: Commands,
) {
    for (e, children) in &dressed {
        for child in children.into_iter().flatten() {
            if shadows.get(*child).is_ok() {
                commands.entity(*child).despawn();
            }
        }
        commands.entity(e).remove::<HasPlaceholderShadow>();
    }
}

/// Foreshortened `SIDE_COLORS` ring under every unit so both sides stay
/// distinguishable on dark ash and in mirror matches.
fn draw_side_rings(
    mut gizmos: Gizmos,
    units: Query<(&Position, &Faction, &UnitKind, Has<General>)>,
) {
    for (pos, faction, kind, is_general) in &units {
        gizmos.ellipse_2d(
            Isometry2d::from_translation(pos.0),
            side_ring_radii(*kind, is_general),
            side_ring_color(*faction),
        );
    }
}

// ---- tests -----------------------------------------------------------------

#[cfg(test)]
mod tests {
    use super::*;
    use crate::headless::{self, MatchSettings};
    use crate::sim::battle::{BattleSetup, Roster};
    use crate::sim::content::Content;
    use crate::sim::replay::StateHashLog;
    use bevy::time::TimeUpdateStrategy;
    use std::time::Duration;

    fn read_rgba_png(path: &std::path::Path) -> (u32, u32, Vec<u8>) {
        let data = std::fs::read(path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
        let img = bevy::image::Image::from_buffer(
            &data,
            bevy::image::ImageType::Extension("png"),
            bevy::image::CompressedImageFormats::NONE,
            true,
            bevy::image::ImageSampler::Default,
            bevy::asset::RenderAssetUsages::MAIN_WORLD,
        )
        .expect("valid PNG");
        (img.width(), img.height(), img.data.expect("decoded RGBA bytes"))
    }

    #[test]
    fn ashland_tile_exists_and_is_512_seamless() {
        let path = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("assets")
            .join(GROUND_TILE_PATH);
        let (w, h, px) = read_rgba_png(&path);
        assert_eq!((w, h), (512, 512), "ashland.png must be 512x512");
        let stride = (w * 4) as usize;
        let mut lr_sum = 0.0f32;
        for y in 0..h as usize {
            let l = y * stride;
            let r = l + (w as usize - 1) * 4;
            for c in 0..3 {
                lr_sum += (px[l + c] as f32 - px[r + c] as f32).abs();
            }
        }
        let lr_mean = lr_sum / (h as f32 * 3.0);
        let mut tb_sum = 0.0f32;
        for x in 0..w as usize {
            let t = x * 4;
            let b = (h as usize - 1) * stride + t;
            for c in 0..3 {
                tb_sum += (px[t + c] as f32 - px[b + c] as f32).abs();
            }
        }
        let tb_mean = tb_sum / (w as f32 * 3.0);
        assert!(lr_mean < 4.0, "left/right seam too high: {lr_mean:.2}");
        assert!(tb_mean < 4.0, "top/bottom seam too high: {tb_mean:.2}");

        // Check low-contrast muted neutral ash (never bright white or pitch black).
        let mut sum = 0.0f64;
        let mut sq = 0.0f64;
        let n = (w * h) as f64;
        for p in px.as_chunks::<4>().0 {
            let lum = (0.2126 * p[0] as f64 + 0.7152 * p[1] as f64 + 0.0722 * p[2] as f64) / 255.0;
            sum += lum;
            sq += lum * lum;
        }
        let mean = sum / n;
        let std = (sq / n - mean * mean).max(0.0).sqrt();
        assert!((0.12..=0.35).contains(&mean), "unexpected ashland mean luminance: {mean:.3}");
        assert!(std < 0.08, "ashland contrast too high for low-contrast ground: {std:.3}");
    }

    #[test]
    fn depth_orders_lower_y_in_front_above_wrecks_wells_and_ground() {
        const {
            assert!(GROUND_Z < WELL_Z);
            assert!(WELL_Z < LYING_Z);
            assert!(LYING_Z < FX_GROUND_Z);
            assert!(FX_GROUND_Z < STANDING_Z - 0.2);
            assert!(STANDING_Z + 0.2 < FX_Z);
        }
        assert!(depth(-100.0, STANDING_Z) > depth(100.0, STANDING_Z));
        assert!(depth(-50.0, STANDING_Z) > depth(0.0, LYING_Z));
    }

    #[test]
    fn side_ring_distinguishes_sides_even_in_mirror_match() {
        assert_ne!(side_ring_color(Faction::A), side_ring_color(Faction::B));
        assert_eq!(side_ring_color(Faction::A), SIDE_COLORS[0]);
        assert_eq!(side_ring_color(Faction::B), SIDE_COLORS[1]);
        let g = side_ring_radii(UnitKind::Soldier, true);
        let u = side_ring_radii(UnitKind::Soldier, false);
        assert!(g.x > u.x && g.y > u.y && g.x > g.y, "foreshortened general ring > unit ring");
    }

    #[test]
    fn placeholder_shadow_is_replaced_when_unit_sprites_dress() {
        let mut app = App::new();
        app.add_plugins(MinimalPlugins)
            .init_resource::<Assets<Image>>()
            .init_resource::<GizmoConfigStore>();
        // Minimal shadow texture + ground systems (no AssetServer needed).
        let tex = app.world_mut().resource_mut::<Assets<Image>>().add(shadow_image());
        app.insert_resource(GroundShadowTexture(tex)).add_systems(
            Update,
            (attach_placeholder_shadows, remove_placeholder_shadows_on_dressed).chain(),
        );
        let unit = app
            .world_mut()
            .spawn((
                UnitKind::Soldier,
                Sprite::from_color(Color::WHITE, Vec2::splat(26.0)),
                Transform::default(),
            ))
            .id();
        app.update();
        assert!(app.world().get::<HasPlaceholderShadow>(unit).is_some());
        let before = app.world_mut().query::<&PlaceholderShadow>().iter(app.world()).count();
        assert_eq!(before, 1);

        // Once UnitAnim attaches, the placeholder shadow must vanish (no double shadow).
        app.world_mut().entity_mut(unit).insert(UnitAnim::new(
            0,
            0,
            crate::unit_sprites::Sight {
                pos: Vec2::ZERO,
                cooldown: 0,
                target: None,
                gathering: false,
            },
            0,
        ));
        app.update();
        assert!(app.world().get::<HasPlaceholderShadow>(unit).is_none());
        let after = app.world_mut().query::<&PlaceholderShadow>().iter(app.world()).count();
        assert_eq!(after, 0);
    }

    #[test]
    fn ground_and_y_sorting_do_not_change_sim_hashes() {
        let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("assets/data");
        let content = Content::load_from_dir(&dir).unwrap();
        let army = || Roster::default().unit("sentinel").unit("bulwark");
        let battle = BattleSetup::default()
            .with_general(Faction::A, "general_focus")
            .with_general(Faction::B, "general_synthesis")
            .with_roster(Faction::A, army())
            .with_roster(Faction::B, army());
        let settings = MatchSettings::default().with_seed(11).with_battle(battle).with_hashing(true);

        let mut plain = headless::battle(content.clone(), &settings).unwrap();
        let mut grounded = headless::battle(content, &settings).unwrap();
        grounded
            .insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(1.0 / 60.0)))
            .init_resource::<Assets<Image>>()
            .init_resource::<Assets<bevy::gizmos::GizmoAsset>>()
            .init_gizmo_group::<DefaultGizmoConfigGroup>()
            .add_systems(Update, (crate::ui::attach_visuals, crate::ui::sync_transform));
        add_ground(&mut grounded);

        headless::tick(&mut plain, 1_500);
        headless::tick(&mut grounded, 1_500);
        let hashes = |app: &App| format!("{:?}", app.world().resource::<StateHashLog>());
        assert_eq!(hashes(&plain), hashes(&grounded));
    }
}
