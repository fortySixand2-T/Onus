//! RTS battle camera: arrow-key panning, middle-mouse drag, scroll-wheel &
//! `+/-` zoom, `Home` recentering, and clamped battlefield bounds (G1).
//!
//! Client-only: never touches sim state.

use bevy::input::mouse::{MouseScrollUnit, MouseWheel};
use bevy::prelude::*;

use crate::client::{CursorWorld, PLAYER_FACTION};
use crate::sim::battle::General;
use crate::sim::economy::Building;
use crate::sim::{Faction, Position};

#[derive(Resource, Debug, Clone)]
pub struct BattleCamera {
    pub pan_speed: f32,
    pub min_scale: f32,
    pub max_scale: f32,
    pub bounds: Vec2,
    pub drag_anchor: Option<Vec2>,
    /// The player has moved or zoomed the camera, here or by a control group or
    /// the idle-worker key. Stays set until a mode that steers the camera itself
    /// (the showcase's follow) takes note and clears it, so it does not matter
    /// which of the systems runs first.
    pub user_moved: bool,
}

impl Default for BattleCamera {
    fn default() -> Self {
        Self {
            pan_speed: 680.0,
            min_scale: 0.30,
            max_scale: 2.20,
            bounds: Vec2::new(1500.0, 1050.0),
            drag_anchor: None,
            user_moved: false,
        }
    }
}

/// System set for battle camera controls so modes can gate it (e.g. off during
/// `PickPhase::Picking` where Arrow keys choose nations, or outside `Screen::Battle`).
#[derive(SystemSet, Debug, Clone, PartialEq, Eq, Hash)]
pub struct BattleCameraSet;

/// Register the battle camera resource and controls on `app`.
pub fn add_battle_camera(app: &mut App) {
    // After the cursor: a drag measured with last frame's cursor point, which
    // the camera has moved away from since, is applied twice (F-105).
    app.init_resource::<BattleCamera>().add_systems(
        Update,
        pan_and_zoom_camera
            .in_set(BattleCameraSet)
            .after(crate::input::update_cursor),
    );
}

#[allow(clippy::too_many_arguments)]
pub fn pan_and_zoom_camera(
    time: Res<Time<Real>>,
    keys: Res<ButtonInput<KeyCode>>,
    mouse: Res<ButtonInput<MouseButton>>,
    mut wheel: MessageReader<MouseWheel>,
    cursor: Res<CursorWorld>,
    mut cam_cfg: ResMut<BattleCamera>,
    home_targets: Query<(&Position, &Faction, Has<General>, Has<Building>)>,
    mut cameras: Query<(&mut Transform, &mut Projection), With<Camera2d>>,
) {
    // Real time, so the showcase's speed keys do not speed the camera up too;
    // capped as the virtual clock caps it, so a hitch does not fling the view.
    let dt = time.delta_secs().min(0.25);

    let mut pan_dir = Vec2::ZERO;
    if keys.pressed(KeyCode::ArrowLeft) {
        pan_dir.x -= 1.0;
    }
    if keys.pressed(KeyCode::ArrowRight) {
        pan_dir.x += 1.0;
    }
    if keys.pressed(KeyCode::ArrowUp) {
        pan_dir.y += 1.0;
    }
    if keys.pressed(KeyCode::ArrowDown) {
        pan_dir.y -= 1.0;
    }

    let mut zoom_delta = 0.0f32;
    for ev in wheel.read() {
        zoom_delta += match ev.unit {
            MouseScrollUnit::Line => ev.y * 0.10,
            MouseScrollUnit::Pixel => ev.y * 0.0025,
        };
    }
    if keys.pressed(KeyCode::Equal) || keys.pressed(KeyCode::NumpadAdd) {
        zoom_delta += 1.2 * dt;
    }
    if keys.pressed(KeyCode::Minus) || keys.pressed(KeyCode::NumpadSubtract) {
        zoom_delta -= 1.2 * dt;
    }

    let middle_drag = if mouse.just_pressed(MouseButton::Middle) {
        cam_cfg.drag_anchor = cursor.0;
        None
    } else if mouse.pressed(MouseButton::Middle) {
        if let (Some(anchor), Some(cur)) = (cam_cfg.drag_anchor, cursor.0) {
            let delta = anchor - cur;
            if delta.length_squared() > 1e-4 {
                Some(delta)
            } else {
                None
            }
        } else {
            None
        }
    } else {
        cam_cfg.drag_anchor = None;
        None
    };

    let go_home = keys.just_pressed(KeyCode::Home);

    let Ok((mut transform, mut projection)) = cameras.single_mut() else {
        return;
    };

    let mut scale = match projection.as_mut() {
        Projection::Orthographic(o) => o.scale,
        _ => 1.0,
    };

    if zoom_delta.abs() > 1e-5 {
        let factor = (1.0 - zoom_delta).clamp(0.65, 1.45);
        scale = (scale * factor).clamp(cam_cfg.min_scale, cam_cfg.max_scale);
        if let Projection::Orthographic(o) = projection.as_mut() {
            o.scale = scale;
        }
        cam_cfg.user_moved = true;
    }

    if pan_dir != Vec2::ZERO {
        let delta = pan_dir.normalize() * cam_cfg.pan_speed * scale * dt;
        transform.translation.x += delta.x;
        transform.translation.y += delta.y;
        cam_cfg.user_moved = true;
    }

    if let Some(delta) = middle_drag {
        transform.translation.x += delta.x;
        transform.translation.y += delta.y;
        cam_cfg.user_moved = true;
    }

    if go_home {
        let mut target = None;
        for (pos, faction, is_gen, is_bldg) in &home_targets {
            if *faction != PLAYER_FACTION {
                continue;
            }
            if is_gen {
                target = Some(pos.0);
                break;
            }
            if is_bldg && target.is_none() {
                target = Some(pos.0);
            }
        }
        let at = target.unwrap_or(Vec2::ZERO);
        transform.translation.x = at.x;
        transform.translation.y = at.y;
        cam_cfg.user_moved = true;
    }

    transform.translation.x = transform.translation.x.clamp(-cam_cfg.bounds.x, cam_cfg.bounds.x);
    transform.translation.y = transform.translation.y.clamp(-cam_cfg.bounds.y, cam_cfg.bounds.y);
}

#[cfg(test)]
mod tests {
    use super::*;
    use bevy::input::mouse::MouseWheel;
    use bevy::time::TimeUpdateStrategy;
    use std::time::Duration;

    #[test]
    fn camera_pans_with_arrows_clamps_bounds_and_zooms_smoothly() {
        let mut app = App::new();
        app.add_plugins(MinimalPlugins)
            .insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(0.1)))
            .init_resource::<ButtonInput<KeyCode>>()
            .init_resource::<ButtonInput<MouseButton>>()
            .init_resource::<CursorWorld>()
            .add_message::<MouseWheel>();
        add_battle_camera(&mut app);

        let cam = app
            .world_mut()
            .spawn((
                Camera2d,
                Transform::default(),
                Projection::Orthographic(OrthographicProjection::default_2d()),
            ))
            .id();

        // Prime Bevy's Time clock (delta is 0 on the very first update).
        app.update();

        app.world_mut().resource_mut::<ButtonInput<KeyCode>>().press(KeyCode::ArrowRight);
        app.update();
        let x_after = app.world().get::<Transform>(cam).unwrap().translation.x;
        assert!(x_after > 50.0, "expected camera to pan right, got {x_after}");
        assert!(app.world().resource::<BattleCamera>().user_moved);

        // Clamp bounds check.
        app.world_mut().get_mut::<Transform>(cam).unwrap().translation.x = 5000.0;
        app.update();
        let x_clamped = app.world().get::<Transform>(cam).unwrap().translation.x;
        assert_eq!(x_clamped, BattleCamera::default().bounds.x);

        // Scroll-wheel zoom in & clamp check.
        app.world_mut().resource_mut::<ButtonInput<KeyCode>>().clear();
        let window = app.world_mut().spawn_empty().id();
        app.world_mut().write_message(MouseWheel {
            unit: MouseScrollUnit::Line,
            x: 0.0,
            y: 3.0,
            window,
            phase: bevy::input::touch::TouchPhase::Moved,
        });
        app.update();
        let scale = match app.world().get::<Projection>(cam).unwrap() {
            Projection::Orthographic(o) => o.scale,
            _ => panic!("expected orthographic projection"),
        };
        assert!(scale < 1.0 && scale >= BattleCamera::default().min_scale, "got scale {scale}");
    }
}
