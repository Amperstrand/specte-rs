//! The codec against the oracle: `tests/wire_vectors.json` is what the legacy simulator wrote
//! for each list of writes, recorded by `rust/board/tools/usb_wire.py record` from the tree the
//! stories were made on. Every case is given to the codec write by write, and what the codec
//! makes of it must be what the oracle made: a command ready after the write the oracle
//! acknowledged after, and none before; then the acknowledgement and the answer, byte for byte.
//!
//! The answer's text is the oracle's own (given to the codec as the model gives it): what is
//! judged here is the framing. The text itself, from the port, is `test_usb_wire.py` of the tools.

use std::collections::HashSet;

use serde_json::Value as J;
use specte_device::wire::{take, Command, Receiver, Sender, Taken, Written, ACK, EOL};

const VECTORS: &str = include_str!("wire_vectors.json");
const CASES: usize = 34;

#[test]
fn the_codec_makes_of_every_case_what_the_oracle_made() {
    let vectors: J = serde_json::from_str(VECTORS).expect("the vectors are JSON");
    let cases = vectors["cases"].as_array().expect("the cases");
    assert_eq!(
        cases.len(),
        CASES,
        "a case of the vectors was added or lost"
    );
    let names: HashSet<&str> = cases
        .iter()
        .map(|case| case["name"].as_str().expect("named"))
        .collect();
    assert_eq!(names.len(), cases.len(), "every case has a name of its own");
    for case in cases {
        let name = case["name"].as_str().expect("named");
        if let Err(why) = replay(case) {
            panic!("{name}: {why}");
        }
    }
}

#[test]
fn the_vectors_say_which_oracle_made_them() {
    let vectors: J = serde_json::from_str(VECTORS).expect("the vectors are JSON");
    assert_eq!(
        vectors["oracle"]["application"]["commit"],
        "fa39eb7f9787c59a2a7f47e7970b2f281be606cd"
    );
    assert_eq!(vectors["oracle"]["code"], "frozen");
    assert!(vectors["oracle"]["binary"]["sha256"]
        .as_str()
        .is_some_and(|s| s.len() == 64));
}

/// One case through the codec. `Err` says what differed.
fn replay(case: &J) -> Result<(), String> {
    let writes = case["writes"].as_array().expect("the writes");
    let exchanges = case["exchanges"].as_array().expect("the exchanges");
    // the recordings of the oracle are replayed as the legacy took them: with no limit
    let mut receiver = Receiver::new();
    let mut written = Written::default();
    let mut made = 0;
    for (write, data) in writes.iter().enumerate() {
        let Taken::Command(command) = receiver.push(&bytes_of(data.as_str().expect("a write")))
        else {
            continue;
        };
        let exchange = exchanges.get(made).ok_or_else(|| {
            format!(
                "a command was ready after write {}, the oracle had none left",
                write + 1
            )
        })?;
        let after = exchange["after"]
            .as_u64()
            .expect("after which write the ACK came");
        if after != write as u64 + 1 {
            return Err(format!(
                "the command was ready after write {}, the oracle acknowledged after {after}",
                write + 1
            ));
        }
        // the command the legacy's own rule gives for these writes: the recorder's near-verbatim
        // transcription of `read_to_file` (usb.py:103-149) in rust/board/tools/usb_wire.py,
        // which is not this codec's reading of the same lines
        let command_of_the_legacy = bytes_of(exchange["command"].as_str().expect("the command"));
        if command != command_of_the_legacy {
            return Err(format!(
                "the codec took {command:?}, the legacy's rule gives {command_of_the_legacy:?}"
            ));
        }
        let reply = bytes_of(exchange["reply"].as_str().expect("the reply"));
        let before = written.bytes().len();
        {
            let mut sender = Sender::new(&mut written);
            sender.ack();
            if take(&command) == Command::Empty {
                // the empty command is answered before the manager is asked (usb.py:70-73)
                sender.respond(b"");
            } else {
                sender.answer(answer_of(&reply));
            }
        }
        let now = &written.bytes()[before..];
        if now != reply {
            return Err(format!("the codec wrote {now:?}, the oracle {reply:?}"));
        }
        made += 1;
    }
    if made != exchanges.len() {
        return Err(format!(
            "{made} exchanges, the oracle made {}",
            exchanges.len()
        ));
    }
    Ok(())
}

/// The answer the oracle gave, without its acknowledgement and its end of a line: what the
/// device came to, in the form the model gives it.
fn answer_of(reply: &[u8]) -> &str {
    let body = reply
        .strip_prefix(ACK)
        .and_then(|body| body.strip_suffix(EOL))
        .expect("the reply is the ACK, the answer, the end of a line");
    std::str::from_utf8(body).expect("the answers of the vectors are ASCII")
}

/// A string of the vectors as the bytes it keeps: one character for one byte.
fn bytes_of(text: &str) -> Vec<u8> {
    text.chars()
        .map(|c| u8::try_from(c as u32).expect("one character for one byte"))
        .collect()
}
