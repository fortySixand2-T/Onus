//! Second critic pass over the art and controls branch: the camera, driven
//! through the real battle view with a window and a cursor.

use std::path::PathBuf;
use std::time::Duration;

use bevy::camera::RenderTargetInfo;
use bevy::input::mouse::MouseWheel;
use bevy::math::DVec2;
use bevy::prelude::*;
use bevy::time::TimeUpdateStrategy;
use bevy::window::PrimaryWindow;

use onus::campaign_view::add_battle_view;
use onus::sim::*;

const W: u32 = 1280;
const H: u32 = 720;

/// The showcase's battle with the whole battle view on it, a window with a
/// cursor, and a camera that can turn that cursor into a world point.
fn battle_in_a_window() -> (App, Entity, Entity) {
    let dir = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("assets/data");
    let mut app = App::new();
    app.add_plugins((MinimalPlugins, TransformPlugin))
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
    onus::showcase::field_showcase(app.world_mut());

    let mut window = Window::default();
    window.resolution.set_physical_resolution(W, H);
    window.set_physical_cursor_position(Some(DVec2::new(640.0, 360.0)));
    let window = app.world_mut().spawn((window, PrimaryWindow)).id();

    let mut ortho = OrthographicProjection::default_2d();
    bevy::camera::CameraProjection::update(&mut ortho, W as f32, H as f32);
    let mut camera = Camera::default();
    camera.computed.clip_from_view = bevy::camera::CameraProjection::get_clip_from_view(&ortho);
    camera.computed.target_info =
        Some(RenderTargetInfo { physical_size: UVec2::new(W, H), scale_factor: 1.0 });
    let camera = app.world_mut().spawn((Camera2d, camera, Projection::Orthographic(ortho))).id();
    app.update();
    app.update();
    (app, window, camera)
}

/// A middle-mouse drag takes the ground along with the cursor and, once the
/// mouse is still, the camera is still too.
#[test]
fn a_middle_drag_settles_when_the_mouse_stops() {
    let (mut app, window, camera) = battle_in_a_window();
    let at = |app: &App| app.world().get::<Transform>(camera).unwrap().translation.truncate();
    let start = at(&app);
    app.world_mut().resource_mut::<ButtonInput<MouseButton>>().press(MouseButton::Middle);
    app.update();
    app.world_mut().resource_mut::<ButtonInput<MouseButton>>().clear();
    app.world_mut()
        .get_mut::<Window>(window)
        .unwrap()
        .set_physical_cursor_position(Some(DVec2::new(740.0, 360.0)));
    let mut seen = Vec::new();
    for _ in 0..12 {
        app.update();
        seen.push((at(&app) - start).x);
    }
    println!("camera x after a 100 px drag to the right, by frame: {seen:?}");
    for x in &seen[2..] {
        assert!((x + 100.0).abs() < 0.5, "the camera should rest at -100: {seen:?}");
    }
}
