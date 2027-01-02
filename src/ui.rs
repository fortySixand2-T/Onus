//! Presentation: sync transforms from sim, draw selection/drag gizmos, update
//! the options panel, and report tick/frame rates. All read the sim; none change it.

use bevy::prelude::*;

use crate::client::*;
use crate::sim::three::{EconomyMode, LeyWell};
use crate::sim::*;

/// Copy sim-space `Position` into the render `Transform` and Y-sort standing
/// entities so lower-on-screen units/buildings draw in front. One-way, every frame.
pub fn sync_transform(mut query: Query<(&Position, &mut Transform), Without<LeyWell>>) {
    for (pos, mut transform) in &mut query {
        transform.translation.x = pos.0.x;
        transform.translation.y = pos.0.y;
        transform.translation.z = crate::ground::depth(pos.0.y, crate::ground::STANDING_Z);
    }
}

/// Give sim-spawned entities (units produced by a building, buildings placed by
/// an order) their presentation: sprite, transform, and click hit-box. The sim
/// creates them render-free; this is the driver catching up in `Update`.
#[allow(clippy::type_complexity)] // a Bevy query filter reads worse as a type alias
pub fn attach_visuals(
    new_units: Query<(Entity, &Position, &UnitKind), (With<UnitDefIdx>, Without<Sprite>)>,
    new_buildings: Query<(Entity, &Position), (With<Building>, Without<Sprite>)>,
    mut commands: Commands,
) {
    for (e, pos, kind) in &new_units {
        let kind = *kind;
        commands.entity(e).insert((
            Selectable,
            Sprite::from_color(unit_color(kind), Vec2::splat(unit_size(kind))),
            Transform::from_translation(pos.0.extend(0.0)),
        ));
    }
    for (e, pos) in &new_buildings {
        commands.entity(e).insert((
            Selectable,
            Sprite::from_color(BUILDING_COLOR, Vec2::splat(BUILDING_SIZE)),
            Transform::from_translation(pos.0.extend(0.0)),
        ));
    }
}

/// Outline selected entities (white for friendly, crimson for inspected enemy),
/// and draw the box-drag rectangle while dragging.
#[allow(clippy::type_complexity)]
pub fn draw_selection(
    mut gizmos: Gizmos,
    art: Option<Res<crate::unit_sprites::UnitArt>>,
    selected: Query<
        (&Position, Option<&UnitKind>, Option<&UnitDefIdx>, Option<&Faction>, Has<Building>),
        With<Selected>,
    >,
    drag: Res<DragState>,
    cursor: Res<CursorWorld>,
    mouse: Res<ButtonInput<MouseButton>>,
) {
    for (pos, kind, def, faction, is_bldg) in &selected {
        let size = if is_bldg {
            BUILDING_SIZE + 8.0
        } else if let Some(k) = kind {
            let base = unit_size(*k);
            let scaled = art
                .as_deref()
                .zip(def)
                .and_then(|(a, d)| a.sprite_size(d.0))
                .map_or(base, |sz| (sz * 0.68).max(base));
            scaled + 6.0
        } else {
            RESOURCE_SIZE + 6.0
        };
        let color = if faction.is_some_and(|f| *f != PLAYER_FACTION) {
            Color::srgb(0.95, 0.25, 0.22)
        } else {
            SELECT_COLOR
        };
        gizmos.rect_2d(
            Isometry2d::from_translation(pos.0),
            Vec2::splat(size),
            color,
        );
    }

    if mouse.pressed(MouseButton::Left) {
        if let (Some(start), Some(cur)) = (drag.start, cursor.0) {
            let extent = (cur - start).abs();
            if extent.length() > DRAG_THRESHOLD {
                gizmos.rect_2d(
                    Isometry2d::from_translation((start + cur) * 0.5),
                    extent,
                    DRAG_COLOR,
                );
            }
        }
    }
}

/// Show context options: resource details when a node is selected, otherwise a
/// unit-count line. This is the minimal M1 stand-in for a real command card.
#[allow(clippy::too_many_arguments)] // one system, one writer of the panel
pub fn update_options_panel(
    selected_res: Query<&ResourceNode, With<Selected>>,
    selected_units: Query<&UnitKind, With<Selected>>,
    selected_buildings: Query<(&Building, &ProductionQueue), With<Selected>>,
    content: Res<Content>,
    rules: Option<Res<crate::sim::nation::NationRules>>,
    stock: Res<Stockpiles>,
    three: Option<Res<crate::sim::three::ThreeEconomy>>,
    state: Res<MatchState>,
    fixed: Res<Time<Fixed>>,
    mut text_q: Query<&mut Text, With<OptionsPanel>>,
) {
    let Ok(mut text) = text_q.single_mut() else {
        return;
    };

    // **The result first, and instead of everything else.** Once the match is
    // decided the sim's play chain is off and input is gated, so a panel still
    // offering "right-click: move" would be describing a game that has stopped
    // listening — which is precisely how a finished match read from the
    // player's chair: correct, silent, and indistinguishable from a hang.
    //
    // It is a branch of this system rather than a second system for a reason:
    // the panel has exactly one writer, and two systems writing one `Text`
    // would make what the player sees depend on system order.
    //
    // `Time<Fixed>` is read for its **timestep**, the configured constant, not
    // for a delta — reading `delta_secs()` outside `FixedUpdate` is what F-003
    // was about, and this is the other thing.
    if let Some(outcome) = state.outcome() {
        text.0 = match_result_text(outcome, fixed.timestep().as_secs_f32());
        return;
    }

    // The banks: Alloy alone, or all three (C3).
    let alloy = banks_text(&stock, PLAYER_FACTION, three.is_some());
    let economy = if three.is_some() { EconomyMode::ThreeResource } else { EconomyMode::Alloy };
    let defs = crate::sim::nation::Defs::new(&content, rules.as_deref()).in_economy(economy);

    // A selected building shows what it can train and its queue.
    if let Some((building, queue)) = selected_buildings.iter().next() {
        if let Some(def) = content.buildings.get(building.def) {
            let trainable: Vec<String> = def
                .produces
                .iter()
                .enumerate()
                .filter_map(|(i, id)| {
                    // What the player's nation pays (C2), not the base price.
                    // ...and in which bank (C3).
                    let k = content.unit_index(id)?;
                    let u = defs.roster_unit(PLAYER_FACTION, k)?;
                    let (bank, price) = defs.unit_price(PLAYER_FACTION, k)?;
                    let price = price_text(bank, price, three.is_some());
                    Some(format!("[{}] {} ({price})", i + 1, u.name))
                })
                .collect();
            text.0 = format!(
                "{alloy}\n{} selected — {} in production\n{}",
                def.name,
                queue.items.len(),
                trainable.join("   ")
            );
            return;
        }
    }

    if let Some(node) = selected_res.iter().next() {
        text.0 = format!(
            "{alloy}\nResource node selected — {} left\n[G] Gather   [Q] Queue gather",
            node.amount
        );
        return;
    }

    // Summarize the selection by unit type, e.g. "2 Worker, 1 Soldier".
    let (mut workers, mut soldiers, mut scouts) = (0u32, 0u32, 0u32);
    for kind in &selected_units {
        match kind {
            UnitKind::Worker => workers += 1,
            UnitKind::Soldier => soldiers += 1,
            UnitKind::Scout => scouts += 1,
        }
    }
    let total = workers + soldiers + scouts;
    if total == 0 {
        text.0 = String::new();
        return;
    }
    let parts: Vec<String> = [
        (UnitKind::Worker, workers),
        (UnitKind::Soldier, soldiers),
        (UnitKind::Scout, scouts),
    ]
    .into_iter()
    .filter(|(_, n)| *n > 0)
    .map(|(k, n)| format!("{n} {}", k.label()))
    .collect();
    text.0 = format!(
        "{}  selected  —  right-click: move/focus/gather   [A] attack-move   [S] stop   [Ctrl+1..9] group",
        parts.join(", ")
    );
}

/// Once per wall-clock second, log sim ticks vs. frames drawn.
pub fn report_rates(time: Res<Time>, mut report: ResMut<RateReport>) {
    report.frames += 1;
    report.elapsed += time.delta_secs();
    if report.elapsed >= 1.0 {
        info!(
            "sim ticks: {} | frames: {}",
            report.sim_ticks, report.frames
        );
        report.sim_ticks = 0;
        report.frames = 0;
        report.elapsed = 0.0;
    }
}

// ---- nations (C2, P3) ---------------------------------------------------------

/// The nation of `faction` as the player should see it: the sim's own
/// [`NationRules`](crate::sim::nation::NationRules) once the match is playing,
/// the client's pick before that.
fn shown_nation(
    pick: &NationPick,
    rules: Option<&crate::sim::nation::NationRules>,
    faction: Faction,
) -> Option<usize> {
    if pick.phase == PickPhase::Playing {
        return rules.and_then(|r| r.nation_of(faction));
    }
    if faction == PLAYER_FACTION {
        pick.player
    } else {
        pick.opponent
    }
}

/// Write the two nation labels (name in the nation's colour) and the pick
/// screen, which empties once the match is playing.
pub fn update_nation_labels(
    content: Res<Content>,
    pick: Res<NationPick>,
    rules: Option<Res<crate::sim::nation::NationRules>>,
    mut labels: Query<(&NationLabel, &mut Text, &mut TextColor), Without<NationPicker>>,
    mut picker: Query<&mut Text, With<NationPicker>>,
) {
    for (label, mut text, mut colour) in &mut labels {
        let nation = shown_nation(&pick, rules.as_deref(), label.0);
        text.0 = nation_label_text(&content, label.0, nation);
        colour.0 = nation_color(&content, nation);
    }
    for mut text in &mut picker {
        text.0 = if pick.phase == PickPhase::Picking {
            picker_text(&content, &pick)
        } else {
            String::new()
        };
    }
}

/// Every building wears its side's nation colour (no nation: the neutral
/// building colour, as before C2).
#[allow(clippy::type_complexity)]
pub fn tint_buildings(
    content: Res<Content>,
    pick: Res<NationPick>,
    rules: Option<Res<crate::sim::nation::NationRules>>,
    mut buildings: Query<
        (&Faction, &mut Sprite),
        (With<Building>, Without<crate::base_sprites::BuildingAnim>),
    >,
) {
    for (faction, mut sprite) in &mut buildings {
        let colour = nation_color(&content, shown_nation(&pick, rules.as_deref(), *faction));
        if sprite.color != colour {
            sprite.color = colour;
        }
    }
}

// ---- ley-wells (C3) ----------------------------------------------------------------

/// Draw every ley-well in its holder's colour ([`well_color`]): the sim spawns
/// wells render-free, so the first sight of one gives it a sprite; after that
/// only the colour follows the sim's `WellState`. Reads the sim; changes none
/// of it.
#[allow(clippy::type_complexity)]
pub fn show_wells(
    mut commands: Commands,
    content: Res<Content>,
    rules: Option<Res<crate::sim::nation::NationRules>>,
    mut wells: Query<(Entity, &Position, &LeyWell, Option<&mut Sprite>, Has<crate::base_sprites::LeyWellAnim>)>,
) {
    for (e, pos, well, sprite, dressed) in &mut wells {
        let colour = well_color(&content, rules.as_deref(), well.state());
        match sprite {
            Some(mut s) => {
                if !dressed && s.color != colour {
                    s.color = colour;
                }
            }
            None => {
                commands.entity(e).insert((
                    Sprite::from_color(colour, Vec2::splat(WELL_SIZE)),
                    Transform::from_translation(pos.0.extend(crate::ground::WELL_Z)),
                ));
            }
        }
    }
}

/// The hold radius around each well, in the same colour, so the player can
/// see how close is close enough to hold it.
pub fn draw_well_rings(
    mut gizmos: Gizmos,
    content: Res<Content>,
    rules: Option<Res<crate::sim::nation::NationRules>>,
    wells: Query<(&Position, &LeyWell)>,
) {
    let Some(t) = &content.three_resource else {
        return;
    };
    for (pos, well) in &wells {
        gizmos.circle_2d(
            Isometry2d::from_translation(pos.0),
            t.wells.hold_radius,
            well_color(&content, rules.as_deref(), well.state()),
        );
    }
}
