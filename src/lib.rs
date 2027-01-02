//! Onus — RTS in Bevy 0.19.
//!
//! Library root. Layers, innermost first:
//! - [`sim`]  — render-free simulation core; the unit the harness judges.
//! - [`campaign`] — the render-free campaign layer over the map (C4): rounds,
//!   armies, conquest; its battles go to [`headless`] matches.
//! - [`headless`] — the shared headless-match constructor (render-free driver:
//!   `MinimalPlugins` + the shipped sim chain), used by the bench, the balance
//!   runner and the tests.
//! - [`batch`] — the balance batch loop over [`headless`] matches (B2), wrapped
//!   by `src/bin/balance.rs`.
//! - [`campaign_client`] / [`campaign_view`] — the campaign client (C6): its
//!   screens, keys and session (logic, headless-testable), and its view.
//! - [`client`] — client-side state & presentation constants (selection, colors).
//! - [`input`] / [`ui`] / [`setup`] — the Bevy driver: turn input into orders,
//!   render sim state, and spawn the world. May use render types; `sim` may not.
//!
//! Architecture (see BUILD_PLAN.md): the sim owns truth and runs in `FixedUpdate`
//! at 60 Hz; presentation is written from it in `Update`. Input emits
//! [`sim::Order`]s onto a queue applied only in the sim.

use std::path::Path;

use bevy::ecs::schedule::ScheduleLabel;
use bevy::prelude::*;

pub mod base_sprites;
pub mod batch;
pub mod battle_fx;
pub mod camera;
pub mod campaign;
pub mod campaign_client;
pub mod campaign_view;
pub mod client;
pub mod fx_sprites;
pub mod gate;
pub mod ground;
pub mod headless;
pub mod input;
pub mod metrics;
pub mod net;
pub mod pentagon;
pub mod replay_io;
pub mod report;
pub mod setup;
pub mod showcase;
pub mod sim;
pub mod ui;
pub mod unit_sprites;

use crate::client::*;
use crate::sim::*;

/// Build the full game app: window, renderer, resources, and the shipped
/// systems. `main` just calls `.run()` on this. The sim half of the schedule is
/// [`add_sim_systems`] — the *single* definition of the sim chain, shared with
/// the headless tests so the two can never drift.
pub fn build_app() -> App {
    // Content is data: costs/stats/starting Alloy come from assets/data/*.ron,
    // never from constants. Loaded render-free (plain file IO) before startup so
    // the driver and the sim see the same definitions.
    let content = Content::load_default().expect("assets/data/*.ron load");
    let starting_alloy = content.economy.starting_alloy;

    let mut app = App::new();
    app.add_plugins(DefaultPlugins);
    // **After the plugins, on purpose.** `DefaultPlugins` is what installs the
    // `tracing` subscriber (`LogPlugin`), and `tracing` does not buffer events
    // emitted before one exists — it evaluates them and drops them. Anything
    // reported earlier is reported into the void, which for a *diagnostic about
    // a misconfiguration* is the same as not reporting it: the operator sees a
    // feature that looks broken instead of one that says it is misconfigured.
    //
    // So every diagnostic this function can emit is emitted from here down.
    // Replay logging is a feature, not the game: a malformed `replay.ron`
    // disables it and says so, where a malformed `units.ron` is fatal (content
    // is load-bearing; where a log file goes is not worth refusing to start
    // over). `Content`'s own failure is a panic, which reaches stderr with or
    // without a subscriber.
    let replay_config = replay_io::load_config_or_report(Path::new(sim::content::DATA_DIR));
    app
        .insert_resource(Time::<Fixed>::from_hz(60.0))
        .insert_resource(content)
        .init_resource::<CursorWorld>()
        .init_resource::<DragState>()
        .init_resource::<ClickTracker>()
        .init_resource::<CommandMode>()
        .init_resource::<ControlGroups>()
        .init_resource::<IdleWorkerCycle>()
        .init_resource::<CommandQueue>()
        .init_resource::<RateReport>()
        .insert_resource(Stockpiles::starting(starting_alloy))
        .add_systems(Startup, setup::setup)
        .add_systems(
            Update,
            (
                input::update_cursor,
                input::selection.after(input::update_cursor),
                // Input stops when the match does. Not a sim rule — the sim
                // would refuse to apply these anyway, since the chain is gated
                // off — but an order pushed onto a queue nothing will ever
                // drain accumulates for the rest of the session.
                input::emit_commands
                    .after(input::update_cursor)
                    .run_if(sim::victory::match_running)
                    .run_if(client::match_started),
                input::emit_build_commands
                    .after(input::update_cursor)
                    .before(input::control_groups_and_idle)
                    .run_if(sim::victory::match_running)
                    .run_if(client::match_started),
                input::control_groups_and_idle
                    .after(input::selection)
                    .run_if(sim::victory::match_running)
                    .run_if(client::match_started),
                ui::attach_visuals,
                ui::sync_transform,
                ui::draw_selection,
                ui::update_options_panel,
                ui::report_rates,
                ui::show_wells,
                ui::draw_well_rings,
            ),
        );
    ground::add_ground(&mut app);
    unit_sprites::add_unit_sprites(&mut app);
    base_sprites::add_base_sprites(&mut app);
    camera::add_battle_camera(&mut app);
    app.configure_sets(Update, camera::BattleCameraSet.run_if(client::match_started));
    battle_fx::add_battle_fx(&mut app);
    app.configure_sets(Update, battle_fx::BattleFx.run_if(client::match_started));
    fx_sprites::add_fx_sprites(&mut app);
    app.configure_sets(Update, fx_sprites::FxSprites.run_if(client::match_started));
    add_nation_pick(&mut app);
    add_sim_systems(&mut app, FixedUpdate);
    add_replay_writer(&mut app, replay_config);
    app
}

/// Register the pre-match nation pick (C2) on `app`: the keys, applying the
/// choice to the match, and the labels and colours that show it. **The one
/// definition**, shared by the shipped app and the headless client tests
/// (F-004). Needs the `NationPick` that [`setup::setup`] inserts.
pub fn add_nation_pick(app: &mut App) {
    app.add_systems(
        Update,
        (
            input::pick_nations.run_if(resource_exists::<NationPick>),
            setup::start_match
                .after(input::pick_nations)
                .run_if(client::nations_chosen),
            ui::update_nation_labels
                .after(setup::start_match)
                .run_if(resource_exists::<NationPick>),
            ui::tint_buildings
                .after(setup::start_match)
                .run_if(resource_exists::<NationPick>),
        ),
    );
}

/// Register the replay writer on `app`. **The one definition of when a match's
/// log reaches disk**, shared by the shipped app and the headless tests for the
/// same reason [`add_sim_systems`] is (F-004): a writer that only exists in a
/// test harness is a writer the game does not have.
///
/// Both systems run in `Last`, after the tick they are reacting to: the sim
/// decides the match in `FixedUpdate`, and this sees the decision in the same
/// frame. Neither is in the sim chain — the writer reads sim state and reads a
/// clock, and the sim may do neither with it.
pub fn add_replay_writer(app: &mut App, config: replay_io::ReplayConfig) {
    app.insert_resource(replay_io::ReplayWriter::new(config));
    app.add_systems(
        Last,
        (
            replay_io::write_on_decision,
            replay_io::write_on_exit.after(replay_io::write_on_decision),
        ),
    );
}

/// Register the sim chain on `schedule`. **The one definition of what the sim
/// runs and in what order**: the shipped app installs it on `FixedUpdate`, and
/// the headless tests install it on `Update` (where they can hand the sim
/// exactly one fixed timestep per step). Nothing may hand-roll this list — that
/// is how a system like `production` ends up tested but never shipped.
///
/// Order matters: the gather-claim sweep runs first, so no reader downstream
/// can observe a split claim (F-008); then the scripted commanders decide (so an AI order is
/// applied on the tick it is taken, exactly like a click that lands before the
/// tick boundary), then orders are applied (and paid for), then production
/// advances queues, then gatherers decide where to go, then combat picks its
/// targets and fires, then everything moves — so a chase order issued this tick
/// is followed on this tick. The win check comes last, on the state the tick
/// actually ended in, and is the one system that keeps running after the match
/// is over (to keep saying it is over).
pub fn add_sim_systems(app: &mut App, schedule: impl ScheduleLabel) {
    // Sim-owned state that the chain *requires* is installed with the chain, for
    // the same reason the chain itself is defined once (F-004): a caller that
    // has to remember a resource is a caller that will eventually forget one.
    // (Content and the starting Stockpiles are match setup — the caller's.)
    app.init_resource::<Casualties>();
    // Its counterpart: what each side *built*. Same reason, same place — a
    // counter the chain writes is installed with the chain (F-004, F-022).
    app.init_resource::<sim::economy::Produced>();
    app.init_resource::<sim::AiCommanders>();
    app.init_resource::<sim::AiJournal>();
    app.init_resource::<sim::MatchState>();
    app.init_resource::<sim::replay::CommandLog>();
    app.init_resource::<sim::replay::SimIds>();
    app.init_resource::<sim::TickGate>();
    app.add_systems(
        schedule,
        (
            // Is this a contested match? Observed *before* the tick is played,
            // so an HQ lost on the first tick decides like any other (F-010).
            sim::victory::match_watch,
            // A campaign battle's own start-of-tick latch (C1). Only in a
            // battle: a skirmish has no `BattleState`, so this never runs.
            sim::battle::battle_watch
                .run_if(resource_exists::<sim::battle::BattleState>),
            // Playing the match — off the moment it is decided, so nothing keeps
            // running that could change the recorded outcome.
            (
                // **First, ahead of every reader of `GatherTarget`** (F-008):
                // the AI reads it to decide who is idle, the economy runs the
                // job, combat reads it as "the economy owns this one". A
                // half-claim swept here therefore reaches none of them. Any new
                // reader of the claim belongs after this system — see F-008.
                sim::economy::repair_gather_claims,
                // A replay's starting economy (C3), before `identify`: the
                // ley-wells it spawns must be numbered on tick 0, as they were
                // in the recorded world. Replay-only, a no-op after its first
                // tick, and after the sweep like every replay system (F-008).
                sim::replay::apply_log_economy
                    .run_if(resource_exists::<sim::replay::ReplaySource>),
                // Every thing in the world carries the sim's own stable id, so
                // the command log and the state hash address entities by
                // something that does not move when the app's configuration
                // does (F-011). What it *needs* is to run before everything
                // that addresses an entity by `SimId` — `apply_commands` logs
                // by it, `feed_replay` resolves by it. It is placed after the
                // sweep rather than before it because it reads no gather claim
                // and nothing between the two spawns: keeping the pre-sweep
                // stretch as short as it can be is what keeps the F-008 rule
                // above cheap to check per system. Runs here *and* at the
                // tail — see below.
                sim::replay::identify,
                // The scripted commanders — **unless this is a replay**, where
                // their decisions are already in the log as orders and letting
                // them think again would double every one of them.
                sim::ai::ai_commanders
                    .run_if(not(resource_exists::<sim::replay::ReplaySource>)),
                // A replay's starting world includes its nations (C2): applied
                // (or the log refused) before anything of it is fed.
                sim::replay::apply_log_nations
                    .run_if(resource_exists::<sim::replay::ReplaySource>),
                // A replay's only producer: this tick's logged commands, pushed
                // onto the same queue every other producer writes to.
                sim::replay::feed_replay
                    .run_if(resource_exists::<sim::replay::ReplaySource>),
                sim::apply_commands,
                // A campaign battle's retreats (C1), right after the orders, so
                // a retreat overrides whatever else its side was told to do.
                sim::battle::withdraw.run_if(resource_exists::<sim::battle::BattleState>),
                sim::economy::production,
                sim::economy::gather,
                // The three-resource economy (C3): Biomass grows. Only in a
                // three-resource match; an Alloy-only one has no
                // `ThreeEconomy`, so this never runs there.
                sim::three::grow.run_if(resource_exists::<sim::three::ThreeEconomy>),
                // ...and the held ley-wells channel Aether, from the positions
                // the tick's fighting starts at.
                sim::three::channel.run_if(resource_exists::<sim::three::ThreeEconomy>),
                // A campaign battle's auras (C1): this tick's bonuses, from the
                // positions the fighting starts at. Battle-only.
                sim::battle::auras.run_if(resource_exists::<sim::battle::AuraField>),
                sim::combat::combat,
                // A Regen aura heals the survivors of this tick's fighting.
                sim::battle::regen.run_if(resource_exists::<sim::battle::AuraField>),
                sim::movement,
            )
                .chain()
                .run_if(sim::victory::match_running),
            // Stamp the command log with the content this match is played with,
            // so a log can never be replayed against a different roster (and so
            // no caller has to remember to do it). **Ungated**, so a match
            // decided on its first tick still stamps the log it recorded, and
            // ordered after the sweep like everything else in `replay` (F-008's
            // pre-sweep stretch stays empty of anything but the win watch).
            sim::replay::stamp_content,
            // The commands the sim was still holding when the match ended: put
            // them in the log and let go of them, so a recording and its replay
            // end holding the same nothing. Ungated and self-latching — it fires
            // on the tick the outcome is written.
            sim::replay::record_unplayed,
            // A campaign battle's own causes of defeat (C1: a fallen General),
            // decided just ahead of the skirmish check. Battle-only.
            sim::battle::battle_end
                .run_if(resource_exists::<sim::battle::BattleState>),
            // Deciding it: always runs, and writes the outcome exactly once.
            sim::victory::match_end,
            // The tail identification pass: whatever this tick spawned (a
            // placed building, a trained unit) gets its id before the tick is
            // hashed, and before the next tick's orders can name it.
            sim::replay::identify,
            // The tick's state hash, on the state the tick ended in — including
            // the ticks after the match is over, so a frozen sim is visibly
            // frozen. Does nothing unless a `StateHashLog` was inserted.
            sim::replay::record_state_hash,
        )
            .chain()
            // **The whole chain, not part of it.** A stalled tick is not a tick:
            // nothing advances, nothing is decided, nothing is hashed. The gate
            // is open unless something (M6's lockstep link) closes it, so every
            // single-player app runs exactly as it did.
            .run_if(sim::may_tick),
    );
}
