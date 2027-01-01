//! Onus — RTS in Bevy 0.19. Binary entry point; all logic lives in the `onus`
//! library so tests and benches can drive it. See `src/lib.rs`.
//!
//! `cargo run` plays the 1v1 skirmish; `cargo run -- campaign [seed]` opens
//! the campaign client (C6); `cargo run -- showcase` opens a battle that shows
//! the units with sprite sheets.

fn main() {
    if std::env::args().nth(1).as_deref() == Some("showcase") {
        onus::showcase::build_showcase_app().run();
        return;
    }
    match onus::campaign_client::campaign_args(std::env::args()) {
        Some(seed) => onus::campaign_client::build_campaign_app(seed).run(),
        None => onus::build_app().run(),
    };
}
