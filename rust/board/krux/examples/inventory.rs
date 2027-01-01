//! Prints the inventory of the frontend as JSON, for `tools/krux/inventory.py`: every menu
//! the frontend reaches (`specte_krux::menus::ALL`), by the name the console gives it and
//! the line of the upstream that builds it, its items in their order and, for each, what
//! choosing it does: a way the frontend has, a screen that says it is not built, or nothing
//! (disabled where the device has no hardware for it).
//!
//! ```sh
//! cd rust/board && cargo run -q -p specte-krux --example inventory --target x86_64-unknown-linux-gnu > /tmp/krux-menus.json
//! ```
//!
//! The screens are not listed here: they are read from the recordings of the stories, where
//! the console names the screen of every step. The example runs on the host and is `std`, as
//! the crate's tests are.

use serde::Serialize;

#[derive(Serialize)]
struct Menu {
    /// `menu.<name>`: the id of the menu, the name the console gives it
    id: &'static str,
    /// The class or method of the upstream that builds the menu
    source: &'static str,
    items: Vec<Item>,
}

#[derive(Serialize)]
struct Item {
    /// `<menu id>.<n>`: the id of the item, by its place in the menu
    id: String,
    label: String,
    /// built: the way, by the name the engine knows it; not_built: the screen says so and
    /// waits; disabled: a tap does nothing
    status: &'static str,
    #[serde(skip_serializing_if = "Option::is_none")]
    way: Option<&'static str>,
}

fn main() {
    let menus: Vec<Menu> = specte_krux::menus::ALL
        .iter()
        .map(|menu| {
            Menu {
                id: menu.state(),
                source: menu.source(),
                items: menu
                    .items(false)
                    .into_iter()
                    .enumerate()
                    .map(|(at, item)| {
                        let (status, way) = match item.act {
                            specte_krux::menus::Act::Flow(name) => ("built", Some(name)),
                            specte_krux::menus::Act::NotBuilt => ("not_built", None),
                            specte_krux::menus::Act::Disabled => ("disabled", None),
                        };
                        Item { id: format!("{}.{}", menu.state(), at), label: item.label, status, way }
                    })
                    .collect(),
            }
        })
        .collect();
    let out = serde_json::json!({ "frontend": "krux", "menus": menus });
    println!("{}", serde_json::to_string_pretty(&out).unwrap());
}
