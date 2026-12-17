//! Writes, for a build without an operating system (the firmware), the part of the spec the
//! device reads at boot, where [`specte_model::SPEC_JSON`] embeds it. A build with an operating
//! system (the simulator, the tests) embeds `spec.json` whole and this script writes nothing.
//! `src/device_spec.rs` says which part stays.

use std::env;
use std::fs;
use std::path::Path;

#[path = "src/device_spec.rs"]
mod device_spec;

fn main() {
    println!("cargo:rerun-if-changed=spec.json");
    println!("cargo:rerun-if-changed=src/device_spec.rs");
    if env::var("CARGO_CFG_TARGET_OS").as_deref() != Ok("none") {
        return;
    }
    let full =
        fs::read_to_string("spec.json").expect("rust/model/spec.json (run tools/compile_spec.py)");
    let part =
        device_spec::device_spec_json(&full).expect("rust/model/spec.json is what the model reads");
    let out =
        Path::new(&env::var_os("OUT_DIR").expect("cargo sets OUT_DIR")).join("spec.device.json");
    fs::write(out, part).expect("the part of the spec the device reads");
}
