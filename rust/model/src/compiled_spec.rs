//! The compiled spec as the model reads it: the types that `tools/compile_spec.py`
//! writes into `spec.json` (states, menus, transitions, stories, and the `Spec` that
//! holds them), the variables a screen is shown with (`Var`, `Val`) and the guard
//! evaluation that reads them, and the words made of the spec's labels and of what the
//! user types.

use super::*;

#[derive(Deserialize, Clone, Debug, PartialEq)]
pub struct State {
    pub screen: Option<String>,
    #[serde(default)]
    pub title: Option<String>,
    #[serde(default)]
    pub note: Option<String>,
    #[serde(default)]
    pub message: Option<String>,
    #[serde(default)]
    pub modal: bool,
    #[serde(default)]
    pub menu: Option<String>,
    #[serde(default)]
    pub buttons: Vec<String>,
    #[serde(default)]
    pub with_cancel: bool,
    /// The controls of a screen of settings (`HostSettings(controls)`,
    /// src/gui/screens/settings.py:6-22): each a `label` and a `hint`, and one switch.
    #[serde(default)]
    pub controls: Vec<J>,
}

#[derive(Deserialize, Clone, Debug, PartialEq)]
pub struct MenuItem {
    #[serde(default)]
    pub repeat: Option<String>,
    /// The line the legacy shows where the repeated entry has nothing to repeat over
    /// (`load_files`, src/keystore/flash.py:281).
    #[serde(default)]
    pub empty_section: Option<String>,
    #[serde(default)]
    pub section: Option<String>,
    #[serde(default)]
    pub label: Option<String>,
    #[serde(default)]
    pub value: Option<J>,
    #[serde(default)]
    pub color: Option<String>,
    #[serde(default)]
    pub when: Option<J>,
    #[serde(default)]
    pub enabled_when: Option<J>,
}

#[derive(Deserialize, Clone, Debug, PartialEq)]
pub struct Menu {
    #[serde(default)]
    pub title: Option<String>,
    #[serde(default)]
    pub note: Option<String>,
    #[serde(default)]
    pub items: Vec<MenuItem>,
    #[serde(default)]
    pub back: Option<J>,
}

pub(crate) enum MenuRow {
    Section(String),
    Button(Button),
    Spacer,
}

#[derive(Deserialize, Clone, Debug, PartialEq)]
pub struct Transition {
    pub from: String,
    #[serde(rename = "do", default)]
    pub do_: Option<String>,
    #[serde(default)]
    pub arg: Option<String>,
    #[serde(default)]
    pub to: Option<String>,
    #[serde(default = "default_depth")]
    pub depth: J,
    #[serde(default)]
    pub push: Option<String>,
    #[serde(default)]
    pub when: Option<J>,
    #[serde(default)]
    pub set: Vec<J>,
    #[serde(default)]
    pub host_result: Option<String>,
    #[serde(default)]
    pub pipeline: Option<String>,
    #[serde(default)]
    pub error: Option<String>,
}

fn default_depth() -> J {
    J::from(1)
}

#[derive(Deserialize, Clone, Debug)]
pub struct Story {
    pub id: String,
    pub title: String,
    #[serde(default)]
    pub tags: Vec<String>,
    #[serde(default)]
    pub setup: J,
    #[serde(default)]
    pub steps: Vec<J>,
}

#[derive(Deserialize)]
pub struct Spec {
    pub legacy_commit: String,
    pub template_to_legacy_class: BTreeMap<String, String>,
    pub network_names: BTreeMap<String, String>,
    #[serde(default)]
    pub network_short_names: BTreeMap<String, String>,
    pub default_variables: BTreeMap<String, J>,
    pub states: BTreeMap<String, State>,
    pub menus: BTreeMap<String, Menu>,
    pub transitions: Vec<Transition>,
    pub pipelines: BTreeMap<String, J>,
    pub commands: BTreeMap<String, J>,
    pub symbol_aliases: BTreeMap<String, String>,
    #[serde(default)]
    pub theme: J,
    #[serde(default)]
    pub templates: BTreeMap<String, J>,
    /// The user stories, which the tests replay. A firmware embeds none of them.
    #[serde(default)]
    pub stories: Vec<Story>,
    /// What the spec records of its test mnemonic (`test_mnemonic` of the stories: the phrase,
    /// the fingerprint, the one xpub it holds, and what its screens of a master public key
    /// show, by network and derivation).
    pub test_mnemonic: BTreeMap<String, J>,
}

impl Spec {
    pub fn load() -> Spec {
        serde_json::from_str(SPEC_JSON)
            .expect("rust/model/spec.json must parse (run tools/compile_spec.py)")
    }

    /// A text the spec records of its test mnemonic under `key`.
    pub fn test_vector(&self, key: &str) -> Option<&str> {
        self.test_mnemonic.get(key).and_then(|v| v.as_str())
    }
}

// ---------------------------------------------------------------- variables
#[derive(Clone, Debug, PartialEq)]
pub enum Var {
    Null,
    Bool(bool),
    Int(i64),
    Str(String),
    List(Vec<String>),
}

/// The text of a variable is wiped where it is before the variable is let go of: a
/// variable may hold a secret for a time (the PIN, a passphrase, the words of a key), and
/// the block of it would keep it otherwise until the allocator hands it out again.
impl Drop for Var {
    fn drop(&mut self) {
        match self {
            Var::Str(s) => s.zeroize(),
            Var::List(items) => {
                for item in items.iter_mut() {
                    item.zeroize();
                }
            }
            Var::Null | Var::Bool(_) | Var::Int(_) => {}
        }
    }
}

impl Var {
    pub fn from_json(v: &J) -> Var {
        match v {
            J::Null => Var::Null,
            J::Bool(b) => Var::Bool(*b),
            J::Number(n) => Var::Int(n.as_i64().unwrap_or(0)),
            J::String(s) => Var::Str(s.clone()),
            J::Array(a) => Var::List(
                a.iter()
                    .filter_map(|x| x.as_str().map(str::to_string))
                    .collect(),
            ),
            J::Object(_) => Var::Null,
        }
    }
    pub(crate) fn as_str(&self) -> String {
        match self {
            Var::Str(s) => s.clone(),
            Var::Int(i) => i.to_string(),
            Var::Bool(b) => b.to_string(),
            _ => String::new(),
        }
    }
}

#[derive(Clone, Debug, PartialEq)]
pub enum Val {
    Null,
    Bool(bool),
    Int(i64),
    Str(String),
}

/// The text a row was given for an action (`$pin`, `$text`) is wiped with the flag, as the
/// text of a [`Var`] is.
impl Drop for Val {
    fn drop(&mut self) {
        if let Val::Str(s) = self {
            s.zeroize();
        }
    }
}

impl Val {
    fn from_var(v: &Var) -> Val {
        match v {
            Var::Null => Val::Null,
            Var::Bool(b) => Val::Bool(*b),
            Var::Int(i) => Val::Int(*i),
            Var::Str(s) => Val::Str(s.clone()),
            Var::List(_) => Val::Null,
        }
    }
    pub(crate) fn from_json(v: &J) -> Val {
        match v {
            J::Null => Val::Null,
            J::Bool(b) => Val::Bool(*b),
            J::Number(n) => Val::Int(n.as_i64().unwrap_or(0)),
            J::String(s) => Val::Str(s.clone()),
            _ => Val::Null,
        }
    }
    pub(crate) fn cmp(&self, other: &Val, op: &str) -> bool {
        use Val::*;
        match (self, other) {
            (Int(a), Int(b)) => match op {
                "==" => a == b,
                "!=" => a != b,
                ">" => a > b,
                "<" => a < b,
                ">=" => a >= b,
                "<=" => a <= b,
                _ => false,
            },
            (Str(a), Str(b)) => match op {
                "==" => a == b,
                "!=" => a != b,
                _ => false,
            },
            (Bool(a), Bool(b)) => match op {
                "==" => a == b,
                "!=" => a != b,
                _ => false,
            },
            (Null, Null) => op == "==",
            _ => op == "!=",
        }
    }
}

// --------------------------------------------------------------- guard eval
pub fn eval(expr: &J, vars: &BTreeMap<String, Var>, flags: &BTreeMap<String, Val>) -> bool {
    let arr = match expr.as_array() {
        Some(a) if !a.is_empty() => a,
        _ => return expr.as_bool().unwrap_or(true),
    };
    let head = arr[0].as_str().unwrap_or("");
    match head {
        "and" => arr[1..].iter().all(|e| eval(e, vars, flags)),
        "or" => arr[1..].iter().any(|e| eval(e, vars, flags)),
        "not" => !eval(&arr[1], vars, flags),
        "flag" | "lit" | "var" => value_of(expr, vars, flags).truthy(),
        _ => {
            // comparison
            let a = value_of(&arr[1], vars, flags);
            let b = value_of(&arr[2], vars, flags);
            a.cmp(&b, head)
        }
    }
}

impl Val {
    fn truthy(&self) -> bool {
        !matches!(self, Val::Null | Val::Bool(false) | Val::Int(0)) && self.as_str() != ""
    }
    fn as_str(&self) -> String {
        match self {
            Val::Str(s) => s.clone(),
            Val::Int(i) => i.to_string(),
            Val::Bool(b) => b.to_string(),
            Val::Null => String::new(),
        }
    }
}

fn value_of(node: &J, vars: &BTreeMap<String, Var>, flags: &BTreeMap<String, Val>) -> Val {
    let arr = match node.as_array() {
        Some(a) if !a.is_empty() => a,
        _ => return Val::from_json(node),
    };
    match arr[0].as_str().unwrap_or("") {
        "var" => {
            let name = arr[1].as_str().unwrap_or("");
            if let Some(v) = flags.get(name) {
                v.clone()
            } else if name == "pin" {
                // the PIN being typed shadows the stored one (see Python spec.py)
                flags
                    .get("$pin")
                    .cloned()
                    .unwrap_or_else(|| vars.get(name).map(Val::from_var).unwrap_or(Val::Null))
            } else {
                vars.get(name).map(Val::from_var).unwrap_or(Val::Null)
            }
        }
        "lit" => Val::from_json(&arr[1]),
        "flag" => flags
            .get(arr[1].as_str().unwrap_or(""))
            .cloned()
            .unwrap_or(Val::Bool(false)),
        _ => Val::Null,
    }
}

// ------------------------------------------------------------------ helpers
pub fn alias(label: &str, spec: &Spec) -> String {
    spec.symbol_aliases
        .get(label)
        .cloned()
        .unwrap_or_else(|| label.to_string())
}

pub fn is_symbol(c: char) -> bool {
    ('\u{F000}'..='\u{F0FF}').contains(&c)
}

/// The wallet type the legacy application recommends for a derivation (create_wallet of
/// src/apps/xpubs/xpubs.py): Nested Segwit (ypub) for a path that starts with 49h, Native Segwit
/// (zpub) for one that starts with 84h, else Taproot when the path holds /86h/, Legacy when it
/// holds /44h/; None for any other path (multisig). The same rule as recommended_type in the
/// Python spec model.
pub fn recommended_type(derivation: &str) -> Option<&'static str> {
    let path = derivation.trim_end_matches('/');
    let elements: Vec<&str> = if let Some(rest) = path.strip_prefix("m/") {
        rest.split('/').collect()
    } else {
        path.split('/').collect()
    };
    let first = elements.first().copied().unwrap_or("");
    let purpose = if first.ends_with(['h', 'H', '\'']) {
        &first[..first.len() - 1]
    } else {
        ""
    };
    if purpose == "49" {
        return Some("ypub");
    }
    if purpose == "84" {
        return Some("zpub");
    }
    if path.contains("/86h/") {
        return Some("taproot");
    }
    if path.contains("/44h/") {
        return Some("legacy");
    }
    None
}

/// The number typed on a numeric screen, as the legacy reads it (`int(text)`: a number as
/// large as was typed). Digits alone are a number; one too large for the model to hold is
/// the largest it holds: the legacy refuses an account number and an index of BIP-85 from
/// 2^31 on, and so the model does (`saves`), where a number read as zero was written as the
/// file of the account or the index 0, with a success shown. Anything else is `None`.
pub fn typed_number(text: &str) -> Option<i64> {
    if text.is_empty() || !text.bytes().all(|byte| byte.is_ascii_digit()) {
        return None;
    }
    Some(text.parse::<i64>().unwrap_or(i64::MAX))
}

/// The derivation the custom derivation screen of the legacy application builds from the keys
/// typed on its keyboard (DerivationScreen.cb): a key is added, except that "h" after a digit
/// adds "h/", and "/" is added only after a digit or an "h". The same rule as typed_path in the
/// Python spec model.
pub fn typed_path(keys: &str) -> String {
    let mut text = String::new();
    for c in keys.chars() {
        let last = text.chars().last().unwrap_or('/');
        if c == 'h' {
            if last.is_ascii_digit() {
                text.push_str("h/");
            }
        } else if c == '/' {
            if last.is_ascii_digit() || last == 'h' {
                text.push('/');
            }
        } else {
            text.push(c);
        }
    }
    format!("m/{}", text)
}

/// Comparable form of a button label: symbols and whitespace removed; a label made only of symbols stays.
pub fn normalize_label(label: &str) -> String {
    let stripped: String = label
        .chars()
        .filter(|c| !is_symbol(*c) && !c.is_whitespace())
        .collect();
    if stripped.is_empty() {
        label.to_string()
    } else {
        stripped
    }
}

pub fn template(text: &str, vars: &BTreeMap<String, Var>, spec: &Spec) -> String {
    let mut out = String::new();
    let mut rest = text;
    while let Some(start) = rest.find("{{") {
        out.push_str(&rest[..start]);
        let after = &rest[start + 2..];
        match after.find("}}") {
            Some(end) => {
                let key = after[..end].trim();
                out.push_str(&lookup(key, vars, spec));
                rest = &after[end + 2..];
            }
            None => {
                out.push_str(&rest[start..]);
                rest = "";
            }
        }
    }
    out.push_str(rest);
    out
}

fn lookup(key: &str, vars: &BTreeMap<String, Var>, spec: &Spec) -> String {
    // network names come from the compiled spec (spec/menus.json), never from a table here
    let net = || vars.get("network").map(|v| v.as_str()).unwrap_or_default();
    match key {
        "network_name" => spec.network_names.get(&net()).cloned().unwrap_or_else(net),
        "network_short" => spec
            .network_short_names
            .get(&net())
            .cloned()
            .unwrap_or_else(net),
        "coin" => match net().as_str() {
            "test" | "regtest" | "signet" | "liquidtestnet" | "elementsregtest" => "1".to_string(),
            _ => "0".to_string(),
        },
        // the address of the screen of a wallet as the legacy writes it: in groups of six
        // letters, four to a line (`format_addr(addr, words=4)`, src/apps/wallets/screens.py:20)
        "address grouped by 6" => format_addr(
            &vars.get("address").map(|v| v.as_str()).unwrap_or_default(),
            6,
            4,
        ),
        _ => match vars.get(key) {
            Some(Var::Str(s)) => s.clone(),
            Some(v) if !v.as_str().is_empty() => v.as_str(),
            _ => format!("{{{{{}}}}}", key),
        },
    }
}

/// An address as the legacy writes it on the screen of a wallet: in groups of `letters`
/// characters, `words` groups to a line, the last group and the last line padded with spaces to
/// their length (`separate` and `format_addr`, src/gui/common.py:195-210). Nothing for no address.
/// A line of a page of the wallet is one such string, and the page breaks it where it carries
/// its line breaks ([`page_rows`]): what the device says of the screen is the label the legacy's
/// simulator lists.
pub fn format_addr(addr: &str, letters: usize, words: usize) -> String {
    fn separate(text: &str, letters: usize, separator: &str) -> String {
        let chars: Vec<char> = text.chars().collect();
        let mut out = chars
            .chunks(letters.max(1))
            .map(|group| group.iter().collect::<String>())
            .collect::<Vec<_>>()
            .join(separator);
        let rest = chars.len() % letters.max(1);
        if rest > 0 {
            out.push_str(&" ".repeat(letters.max(1) - rest));
        }
        out
    }
    if addr.is_empty() {
        return String::new();
    }
    separate(&separate(addr, letters, " "), words * (letters + 1), "\n")
}
