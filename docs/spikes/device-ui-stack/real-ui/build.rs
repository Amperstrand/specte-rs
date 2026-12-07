//! Compiles the project's window the way rust/sim/build.rs does (`slint_build::compile`: no
//! style set, because app.slint uses only primitives), with one addition the no_std software
//! renderer needs: the default font is embedded as pre-rasterised glyph sets
//! (`EmbedForSoftwareRenderer`, the recipe of slint-1.15.1/mcu.md).
//!
//! Which ui file is compiled is decided by the cargo features (exactly one per build):
//!  - none          ui/app-nopath.slint  (app.slint minus its two Path elements; the full window
//!                                        as the no_std target can have it)
//!  - `as-is`       ui/app.slint          (the verbatim project file; expected NOT to compile
//!                                        without std: no `Path` item in i-slint-core 1.15.1)
//!  - `v1`/`v2`/`v3` reduced windows for the size attribution (tools/make_variants.py)
//!  - `sparse`      the full window, but only labels + buttons are filled in
//!  - `host-std`    ui/app.slint with slint's `std` feature (host only; the way rust/sim builds it)
fn main() {
    println!("cargo:rerun-if-env-changed=SLINT_FONT_SIZES");

    const ALL: &[&str] = &["labels", "buttons", "switches", "areas", "keys", "qrs", "arcs", "mboxes"];
    let lb: &[&str] = &["labels", "buttons"];
    let (ui, kinds, has_path): (&str, &[&str], bool) = if std::env::var_os("CARGO_FEATURE_HOST_STD").is_some() {
        ("ui/app.slint", ALL, true)
    } else if std::env::var_os("CARGO_FEATURE_AS_IS").is_some() {
        ("ui/app.slint", ALL, true)
    } else if std::env::var_os("CARGO_FEATURE_V1").is_some() {
        ("ui/v1.slint", lb, false)
    } else if std::env::var_os("CARGO_FEATURE_V2").is_some() {
        ("ui/v2.slint", &["labels", "buttons", "areas", "keys"], false)
    } else if std::env::var_os("CARGO_FEATURE_V3").is_some() {
        ("ui/v3.slint", &["labels", "buttons", "areas", "keys", "qrs", "arcs", "mboxes"], false)
    } else {
        ("ui/app-nopath.slint", ALL, false)
    };
    let mut check = String::from("cargo:rustc-check-cfg=cfg(");
    for k in ALL {
        check.push_str(&format!("window_has_{k},"));
        if kinds.contains(&k) {
            println!("cargo:rustc-cfg=window_has_{k}");
        }
    }
    check.push_str("window_has_path,fill_sparse)");
    println!("{check}");
    if has_path {
        println!("cargo:rustc-cfg=window_has_path");
    }
    if std::env::var_os("CARGO_FEATURE_SPARSE").is_some() {
        println!("cargo:rustc-cfg=fill_sparse");
    }

    slint_build::compile_with_config(
        ui,
        slint_build::CompilerConfiguration::new()
            .embed_resources(slint_build::EmbedResourcesKind::EmbedForSoftwareRenderer),
    )
    .expect("Slint UI must compile");
}
