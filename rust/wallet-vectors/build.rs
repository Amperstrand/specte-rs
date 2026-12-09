//! One plain test function per vector, named after the vector id. The list is read from
//! `vectors/` when the crate builds, so a new vector file shows up in `cargo test`
//! without any other change.

use std::{collections::BTreeMap, env, fs, path::PathBuf};

use serde_json::Value;

fn collect(dir: &PathBuf, paths: &mut Vec<PathBuf>) {
    let entries = fs::read_dir(dir).unwrap_or_else(|error| panic!("{}: {error}", dir.display()));
    for entry in entries {
        let path = entry.expect("directory entry").path();
        if path.is_dir() {
            collect(&path, paths);
        } else if path
            .extension()
            .is_some_and(|extension| extension == "json")
        {
            paths.push(path);
        }
    }
}

/// The vector id as the name of a test function: `bip32.derive/bip32-1-03` becomes
/// `v_bip32_derive_bip32_1_03`.
fn test_name(id: &str) -> String {
    let mut name = String::from("v_");
    name.extend(id.chars().map(|char| {
        if char.is_ascii_alphanumeric() {
            char
        } else {
            '_'
        }
    }));
    name
}

fn main() {
    let root = PathBuf::from(env::var("CARGO_MANIFEST_DIR").unwrap()).join("../../vectors");
    println!("cargo:rerun-if-changed={}", root.display());
    println!("cargo:rerun-if-changed=build.rs");
    let mut paths = Vec::new();
    if root.is_dir() {
        collect(&root, &mut paths);
    }
    paths.sort();
    let mut cases = String::new();
    let mut ids: Vec<String> = Vec::new();
    let mut outside: BTreeMap<String, usize> = BTreeMap::new();
    for path in &paths {
        let text =
            fs::read_to_string(path).unwrap_or_else(|error| panic!("{}: {error}", path.display()));
        let value: Value = serde_json::from_str(&text)
            .unwrap_or_else(|error| panic!("{}: {error}", path.display()));
        for vector in value["vectors"].as_array().into_iter().flatten() {
            let id = vector["id"]
                .as_str()
                .unwrap_or_else(|| panic!("{}: vector without id", path.display()));
            assert!(
                !ids.iter().any(|known| known == id),
                "duplicate vector id {id}"
            );
            ids.push(id.to_string());
            let name = test_name(id);
            let slice = vector["tags"]
                .as_array()
                .into_iter()
                .flatten()
                .filter_map(|tag| tag.as_str())
                .find_map(|tag| tag.strip_prefix("out of slice: "));
            match slice {
                // outside the first slice: not replayed, only counted
                Some(reason) => {
                    *outside.entry(reason.to_owned()).or_default() += 1;
                    cases.push_str(&format!(
                        "#[test]\nfn o_{name}() {{ common::outside_slice(\"{id}\") }}\n"
                    ));
                }
                None => cases.push_str(&format!(
                    "#[test]\nfn {name}() {{ common::run(\"{id}\") }}\n"
                )),
            }
        }
    }
    let summary = outside
        .iter()
        .map(|(reason, count)| format!("(\"{reason}\", {count}usize), "))
        .collect::<String>();
    cases.push_str(&format!(
        "#[test]\nfn out_of_slice() {{ common::out_of_slice(&[{summary}]) }}\n"
    ));
    let out = PathBuf::from(env::var("OUT_DIR").unwrap()).join("cases.rs");
    fs::write(out, cases).unwrap();
}
