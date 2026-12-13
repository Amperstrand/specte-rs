//! The order of a shuffled keypad: from the clock, from the source of random bytes, and what a source that fails leaves.

use super::*;

#[test]
fn shuffle_keys_keeps_the_keys_and_follows_the_seed() {
    let keys: Vec<String> = ('0'..='9').map(|d| d.to_string()).collect();
    let a = shuffle_keys(&keys, 1);
    let b = shuffle_keys(&keys, 2);
    let mut sorted = a.clone();
    sorted.sort();
    assert_eq!(sorted, keys);
    assert_eq!(shuffle_keys(&keys, 1), a);
    assert_ne!(a, b);
    assert_ne!(a, keys);
}

#[test]
fn the_keypad_order_comes_from_the_clock_of_the_model() {
    // two models with the same clock show the keypad in the same order; another clock
    // value gives another order; and every key is still on the screen
    let order = |clock: u64| {
        let mut model = Model::with_clock(
            Spec::load(),
            "pin.setup.choose",
            BTreeMap::new(),
            Box::new(FixedClock(clock)),
        );
        model
            .act(&Action::Key("\u{F00D}".into()))
            .expect("clear key of the PIN keypad");
        model.pad.clone()
    };
    let (a, b, c) = (order(7), order(7), order(8));
    assert_eq!(a, b);
    assert_ne!(a, c);
    let mut sorted = a.clone();
    sorted.sort();
    assert_eq!(
        sorted,
        ["", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "\u{F00D}"]
    );
}

/// A deterministic byte source for tests: yields bytes from `bytes` in order, records how many
/// bytes were requested, and returns `false` once exhausted.
struct FixedRandom {
    bytes: Vec<u8>,
    pos: usize,
    asked: std::sync::Arc<std::sync::atomic::AtomicUsize>,
}

impl FixedRandom {
    fn new(bytes: &[u8]) -> (Self, std::sync::Arc<std::sync::atomic::AtomicUsize>) {
        let asked = std::sync::Arc::new(std::sync::atomic::AtomicUsize::new(0));
        (
            Self {
                bytes: bytes.to_vec(),
                pos: 0,
                asked: std::sync::Arc::clone(&asked),
            },
            asked,
        )
    }
}

impl RandomBytes for FixedRandom {
    fn fill(&mut self, out: &mut [u8]) -> bool {
        self.asked
            .fetch_add(out.len(), std::sync::atomic::Ordering::Relaxed);
        if self.pos + out.len() > self.bytes.len() {
            return false;
        }
        out.copy_from_slice(&self.bytes[self.pos..self.pos + out.len()]);
        self.pos += out.len();
        true
    }
}

/// A random source that always returns `false`.
struct FailingRandom;

impl RandomBytes for FailingRandom {
    fn fill(&mut self, _out: &mut [u8]) -> bool {
        false
    }
}

/// A random source that always returns `0xff` (rejected on `n = 10`, where `limit = 250`).
struct StuckRandom;

impl RandomBytes for StuckRandom {
    fn fill(&mut self, out: &mut [u8]) -> bool {
        out.fill(0xff);
        true
    }
}

fn model_with_random(
    start: &str,
    vars: BTreeMap<String, Var>,
    clock: u64,
    random: Box<dyn RandomBytes>,
) -> Model {
    let spec = Spec::load();
    let crypto = Box::new(VectorCrypto::new(&spec));
    Model::with_random_bytes(
        spec,
        start,
        vars,
        Box::new(FixedClock(clock)),
        crypto,
        Box::new(MemoryCard::new()),
        random,
    )
}

#[test]
fn shuffle_keys_from_bytes_matches_hand_computed_order_and_rejects_tail_bytes() {
    let digits: Vec<String> = ["3", "7", "1", "9", "0", "5", "2", "8", "6", "4"]
        .iter()
        .map(|s| (*s).to_string())
        .collect();
    // Hand-computed from ["0".."9"] (and checked against the legacy simulator on input.py:229-236):
    //   13 % 10 = 3 -> "3"
    //   27 %  9 = 0 -> "0"
    //   41 %  8 = 1 -> "2"
    //   55 %  7 = 6 -> "9"
    //   69 %  6 = 3 -> "6"
    //   83 %  5 = 3 -> "7"
    //   97 %  4 = 1 -> "4"
    //  111 %  3 = 0 -> "1"
    //  125 %  2 = 1 -> "8"
    //  remaining    -> "5"
    let (mut in_range, asked) = FixedRandom::new(&[13, 27, 41, 55, 69, 83, 97, 111, 125]);
    let rolled = shuffle_keys_from_bytes(&digits, &mut in_range).expect("in-range bytes");
    assert_eq!(rolled, ["3", "0", "2", "9", "6", "7", "4", "1", "8", "5"]);
    assert_eq!(asked.load(std::sync::atomic::Ordering::Relaxed), 9);

    // Tail bytes at or above `256 - (256 % n)` are rejected:
    //   250 rejected for n = 10 (limit 250) -> takes 13
    //   252 rejected for n =  9 (limit 252) -> takes 27
    //   255 rejected for n =  7 (limit 252) -> takes 55
    let (mut with_tail, asked_tail) =
        FixedRandom::new(&[250, 13, 252, 27, 41, 255, 55, 69, 83, 97, 111, 125]);
    let rolled_tail =
        shuffle_keys_from_bytes(&digits, &mut with_tail).expect("tail bytes rejected");
    assert_eq!(
        rolled_tail,
        ["3", "0", "2", "9", "6", "7", "4", "1", "8", "5"]
    );
    assert_eq!(asked_tail.load(std::sync::atomic::Ordering::Relaxed), 12);

    // A stuck source terminates cleanly instead of looping forever.
    let mut stuck = StuckRandom;
    assert_eq!(shuffle_keys_from_bytes(&digits, &mut stuck), None);
}

#[test]
fn the_keypad_order_comes_from_the_random_source_and_not_the_clock() {
    fn requires_send<T: Send>(_: &T) {}
    let seq = [13, 27, 41, 55, 69, 83, 97, 111, 125];
    let expected = [
        "3", "0", "2", "9", "6", "7", "4", "1", "8", "\u{F00D}", "5", "",
    ];

    let (src_a, _) = FixedRandom::new(&seq);
    let model_a = model_with_random("pin.setup.choose", BTreeMap::new(), 7, Box::new(src_a));
    requires_send(&model_a);

    let (src_b, _) = FixedRandom::new(&seq);
    let model_b = model_with_random(
        "pin.setup.choose",
        BTreeMap::new(),
        999_999,
        Box::new(src_b),
    );

    assert_eq!(model_a.pad, expected);
    assert_eq!(model_b.pad, expected);
    // Clear key and blank stay in cells 9 and 11; the tenth digit sits behind clear at cell 10.
    assert_eq!(model_a.pad[9], "\u{F00D}");
    assert_eq!(model_a.pad[10], "5");
    assert_eq!(model_a.pad[11], "");
    // Every digit 0..=9 appears once, including the tenth digit behind the clear key.
    let mut digits: Vec<&str> = model_a
        .pad
        .iter()
        .map(String::as_str)
        .filter(|k| !k.is_empty() && k.chars().all(|c| c.is_ascii_digit()))
        .collect();
    digits.sort();
    assert_eq!(digits, ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9"]);
    // The view model renders the exact same key order.
    let vm = snapshot_widgets(&model_a.spec, &model_a, &model_a.snapshot());
    let vm_keys: Vec<&str> = vm.keys.iter().map(|k| k.key.as_str()).collect();
    assert_eq!(vm_keys, expected);
}

#[test]
fn a_failing_random_source_falls_back_to_the_clock_order() {
    let mut no_source = Model::with_clock(
        Spec::load(),
        "pin.setup.choose",
        BTreeMap::new(),
        Box::new(FixedClock(7)),
    );
    let mut failing = model_with_random(
        "pin.setup.choose",
        BTreeMap::new(),
        7,
        Box::new(FailingRandom),
    );
    let (partial_src, _) = FixedRandom::new(&[13, 27, 41, 55]);
    let partial = model_with_random(
        "pin.setup.choose",
        BTreeMap::new(),
        7,
        Box::new(partial_src),
    );
    let stuck = model_with_random(
        "pin.setup.choose",
        BTreeMap::new(),
        7,
        Box::new(StuckRandom),
    );

    assert_eq!(failing.pad, no_source.pad);
    assert_eq!(partial.pad, no_source.pad);
    assert_eq!(stuck.pad, no_source.pad);

    // On a second showing of the PIN keypad, a failing source still matches the clock order.
    no_source
        .act(&Action::Pin("1234".into()))
        .expect("pin row on no_source");
    failing
        .act(&Action::Pin("1234".into()))
        .expect("pin row on failing");
    assert_eq!(failing.state, "pin.setup.confirm");
    assert_eq!(failing.pad, no_source.pad);
}

#[test]
fn the_random_source_is_asked_again_at_every_showing_of_the_pad() {
    let bytes = [
        13, 27, 41, 55, 69, 83, 97, 111, 125, // first showing (boot -> pin.setup.choose)
        0, 0, 0, 0, 0, 0, 0, 0, 0, // second showing (pin.setup.confirm)
    ];
    let (src, asked) = FixedRandom::new(&bytes);
    let mut vars = BTreeMap::new();
    vars.insert("pin_set".to_string(), Var::Bool(false));
    vars.insert("first_boot".to_string(), Var::Bool(true));
    let mut model = model_with_random("boot", vars, 42, Box::new(src));

    assert_eq!(model.state, "pin.setup.choose");
    let first_expected = [
        "3", "0", "2", "9", "6", "7", "4", "1", "8", "\u{F00D}", "5", "",
    ];
    assert_eq!(model.pad, first_expected);
    assert_eq!(asked.load(std::sync::atomic::Ordering::Relaxed), 9);

    // Clearing the entry stays on the same showing and does not re-ask the source.
    model
        .act(&Action::Key("\u{F00D}".into()))
        .expect("clear key");
    assert_eq!(model.pad, first_expected);
    assert_eq!(asked.load(std::sync::atomic::Ordering::Relaxed), 9);

    // Moving to the confirmation screen shows the pad again and draws fresh bytes.
    model
        .act(&Action::Pin("1234".into()))
        .expect("advance to pin.setup.confirm");
    assert_eq!(model.state, "pin.setup.confirm");
    let second_expected = [
        "0", "1", "2", "3", "4", "5", "6", "7", "8", "\u{F00D}", "9", "",
    ];
    assert_eq!(model.pad, second_expected);
    assert_ne!(first_expected, second_expected);
    assert_eq!(asked.load(std::sync::atomic::Ordering::Relaxed), 18);
}
