//! The entry of a screen: what a row that enters a state makes the model do on the
//! way (a pop, the start of a pipeline, the alert of an error), what a screen shows
//! the moment it is entered (a masked entry starts empty, a shuffled keypad gets a
//! new order), the text area of its template and the variable it fills, the keys of
//! the keypad that belong to the entry, and the stages of a pipeline.

use super::*;

impl Model {
    pub(crate) fn enter(
        &mut self,
        target: &str,
        depth: usize,
        pipeline: &str,
        error: Option<&str>,
    ) -> Snapshot {
        let mut target = target.to_string();
        if target == "$pop" {
            let depth = depth.min(self.stack.len()).max(1);
            target = if self.stack.is_empty() {
                "menu.main".into()
            } else {
                self.stack[self.stack.len() - depth].clone()
            };
            for _ in 0..depth {
                self.stack.pop();
            }
            self.as_popup = false;
            if core::mem::take(&mut self.in_host_request) {
                self.request_over();
            }
        } else if target == "$pipeline" {
            self.start_pipeline(pipeline);
            return self.trace.last().unwrap().clone();
        } else if target == "$self" {
            target = self.state.clone();
        } else if target == "error" {
            // the alert of an error (`Specter.handle_exception`, src/specter.py:125-156): the name of
            // the error is its title and its text its message, and the row that enters carries both
            // in its `error`. The state is the spec's (`error`), with its button and its rows out.
            // A line titled `Unknown error` is what the legacy answers its host for an error it did
            // not expect (src/hosts/usb.py:174-177); on its panel that error is the alert `Error!`,
            // with "Something unexpected happened..." and, for its traceback, the reason
            let text = error.unwrap_or("Unknown error");
            let (title, message) = text.split_once(": ").unwrap_or((text, ""));
            let (title, message) = if title == "Unknown error" {
                (
                    String::from("Error!"),
                    format!("Something unexpected happened...\n\n{message}"),
                )
            } else {
                (title.to_string(), message.to_string())
            };
            self.set("error_title", Var::Str(title));
            self.set("error_message", Var::Str(message));
        }
        self.state = target;
        if self.state == "boot" {
            if let Some((left, max)) = self.crypto.card_pin_tries() {
                self.set("pin_set", Var::Bool(true));
                self.set("first_boot", Var::Bool(true));
                self.set("attempts_left", Var::Int(i64::from(left)));
                self.set("attempts_max", Var::Int(i64::from(max)));
            }
        }
        // automatic transitions (boot)
        for _ in 0..10 {
            let auto = self
                .spec
                .transitions
                .iter()
                .find(|t| {
                    t.from == self.state
                        && t.do_ == Some("auto".into())
                        && t.when
                            .as_ref()
                            .map(|w| eval(w, &self.vars, &BTreeMap::new()))
                            .unwrap_or(true)
                })
                .cloned();
            match auto {
                Some(t) => {
                    if let Some(p) = &t.push {
                        self.stack.push(p.clone());
                    }
                    self.state = t.to.clone().unwrap_or_default();
                }
                None => break,
            }
        }
        self.show_screen();
        self.emit()
    }

    /// The spec row that completes the text area of this state's template, when it has one
    /// (JSON's null otherwise).
    pub(crate) fn text_area(&self, state: &str) -> &J {
        &self.spec.theme["layout"]["text_areas"][self.template_of(state).unwrap_or("")]
    }

    /// The model variable of the text area that the keypad and the `digits` command fill of
    /// this state (the spec names it; numeric screens use "account_input"). Not the variable
    /// of an `input` screen, which its `text` row fills (`text_row_buffer`).
    pub(crate) fn input_buffer(&self, state: &str) -> String {
        self.text_area(state)["buffer"]
            .as_str()
            .unwrap_or("account_input")
            .to_string()
    }

    /// The variable the `text` row of a state fills: what the text area of an input screen
    /// holds, where the theme names no buffer for its template. `None` for a state without
    /// such a row. The compiled spec writes `{"var": "$text"}` as an operation of its own
    /// (`tools/compile_spec.py`): `{"op": "set_from", "from": "text", "key": "var"}`.
    pub(crate) fn text_row_buffer(&self, state: &str) -> Option<String> {
        self.spec
            .transitions
            .iter()
            .find(|t| t.from == state && t.do_.as_deref() == Some("text"))
            .and_then(|t| {
                t.set
                    .iter()
                    .find(|s| s["op"] == "set_from" && s["from"] == "text")
                    .and_then(|s| s["key"].as_str().map(str::to_string))
            })
    }

    /// The template of a state's screen, or nothing for a state without one.
    pub(crate) fn template_of(&self, state: &str) -> Option<&str> {
        self.spec
            .states
            .get(state)
            .and_then(|st| st.screen.as_deref())
    }

    /// Takes a key of this screen's keypad ahead of the rows of the flow tables, as the
    /// screens of the legacy act on theirs (`DerivationScreen.cb`, src/gui/screens/input.py:
    /// 363-391, its keys `PATH_CHARSET` :316-337; `NumericScreen.cb`, :448-465, its keys
    /// `NUMERIC_CHARSET` :395-412): a digit goes into the entry; on a derivation screen `h`
    /// adds `h/` after a digit and `/` after a digit or an `h`, and the close key
    /// (LVGL SYMBOL.CLOSE) empties the entry; the left arrow (SYMBOL.LEFT) takes the last
    /// character on both. A key of the screen that changes nothing (`h` or `/` where the
    /// legacy adds nothing, the left arrow on an empty entry) is taken all the same: the
    /// screen stays and nothing is refused. Whether the key was this screen's to take;
    /// otherwise the rows decide.
    pub(crate) fn key_taken(&mut self, key: &str) -> bool {
        let template = self.template_of(&self.state);
        let derivation = template == Some("derivation_input");
        if !derivation && template != Some("numeric_input") {
            return false;
        }
        let buf = self.input_buffer(&self.state);
        let mut held = self.str_var(&buf);
        let last = held.chars().next_back();
        if key.len() == 1 && key.as_bytes()[0].is_ascii_digit() {
            held.push_str(key);
        } else if key == "\u{F053}" {
            held.pop();
        } else if derivation && key == "h" {
            if last.is_some_and(|c| c.is_ascii_digit()) {
                held.push_str("h/");
            }
        } else if derivation && key == "/" {
            if last.is_some_and(|c| c.is_ascii_digit() || c == 'h') {
                held.push('/');
            }
        } else if derivation && key == "\u{F00D}" {
            held.clear();
        } else {
            return false;
        }
        self.set(&buf, Var::Str(held));
        true
    }

    /// What a screen shows the moment it is entered: a masked entry (the PIN) starts empty, and a
    /// shuffled keypad gets a new order. Where the model has a [`RandomBytes`] source and it
    /// fills, the digits are drawn from its bytes with unbiased rejection sampling (the clear key
    /// and the blank keep their cells, and the tenth digit goes behind the clear key, as in
    /// `src/gui/screens/input.py:227-236`); where there is no source or it refuses, the order
    /// falls back to [`shuffle_keys`] seeded from [`Clock`] and `pad_seq`.
    fn show_screen(&mut self) {
        let ta = self.text_area(&self.state);
        if ta["mask"].is_string() {
            let buf = ta["buffer"].as_str().unwrap_or("account_input").to_string();
            self.set(&buf, Var::Str(String::new()));
        }
        self.pad = vec![];
        let kb = &self.spec.theme["layout"]["keypads"][self.template_of(&self.state).unwrap_or("")];
        let mut keys: Vec<String> = kb["keys"]
            .as_array()
            .map(|a| {
                a.iter()
                    .filter_map(|k| k.as_str().map(str::to_string))
                    .collect()
            })
            .unwrap_or_default();
        if kb["shuffle"].as_bool() == Some(true) && !keys.is_empty() {
            self.pad_seq += 1;
            // the digits change cells, the clear key and the blank keep theirs
            let digits: Vec<usize> = (0..keys.len())
                .filter(|&i| !keys[i].is_empty() && keys[i].chars().all(|c| c.is_ascii_digit()))
                .collect();
            let spec_digits: Vec<String> = digits.iter().map(|&i| keys[i].clone()).collect();
            let from_random = self
                .random
                .as_deref_mut()
                .and_then(|source| shuffle_keys_from_bytes(&spec_digits, source));
            let rolled = match from_random {
                Some(rolled) => rolled,
                None => {
                    let clock = self.now_ns();
                    shuffle_keys(
                        &spec_digits,
                        clock ^ self.pad_seq.wrapping_mul(0x9E3779B97F4A7C15),
                    )
                }
            };
            for (i, &cell) in digits.iter().enumerate() {
                keys[cell] = rolled[i].clone();
            }
            self.pad = keys;
        }
    }

    pub(crate) fn start_pipeline(&mut self, name: &str) {
        let flags = self.host_flags.clone();
        let stages: Vec<String> = self.spec.pipelines[name]["stages"]
            .as_array()
            .map(|a| {
                a.iter()
                    .filter(|s| {
                        s.get("when")
                            .map(|w| eval(w, &self.vars, &flags))
                            .unwrap_or(true)
                    })
                    .filter_map(|s| s["state"].as_str().map(str::to_string))
                    .collect()
            })
            .unwrap_or_default();
        let mut stages = stages;
        self.state = if stages.is_empty() {
            "tx.confirm".into()
        } else {
            stages.remove(0)
        };
        self.pipeline_stages = stages;
        self.emit();
    }

    pub(crate) fn next_stage(&mut self) -> Snapshot {
        if !self.pipeline_stages.is_empty() {
            self.state = self.pipeline_stages.remove(0);
            self.emit()
        } else {
            self.state = self
                .pipeline_after
                .take()
                .unwrap_or_else(|| "alert.tx_signed".into());
            self.emit()
        }
    }
}
