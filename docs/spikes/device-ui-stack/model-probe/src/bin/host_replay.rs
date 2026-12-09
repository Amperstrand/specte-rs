//! The model crate built without `std`, exercised on the host: it parses the embedded spec and
//! replays every committed story, checking each step's screen, title and buttons.
//!
//! `specte-model` is a dependency of this package without default features and nothing else in
//! the build turns its `std` feature on (`cargo tree -e features -p model-probe` shows it).

extern crate alloc;

#[path = "../replay.rs"]
mod replay;

fn main() {
    let tally = replay::replay(None);
    println!("{} stories, {} steps, {} failures", tally.stories, tally.steps, tally.failures.len());
    for f in tally.failures.iter().take(20) {
        eprintln!("  - {f}");
    }
    std::process::exit(if tally.failures.is_empty() && tally.stories > 0 { 0 } else { 1 });
}
