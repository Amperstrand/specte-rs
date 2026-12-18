//! The driver on its wire, as `tools/differential/orchestrator.py` reads it: a JSON case a
//! line in, its answer a line out under the number of the case. Cargo builds the binary for
//! this test (`CARGO_BIN_EXE_specte-fuzz-driver`), so the `cargo test` of the workspace, the
//! step of the gate, leaves the driver where the differential tool reads it (`DRIVER`).

use std::io::{BufRead, BufReader, Write};
use std::process::{Command, Stdio};

fn ask(stdin: &mut impl Write, answers: &mut impl BufRead, case: &str) -> serde_json::Value {
    writeln!(stdin, "{case}").expect("the pipe to the driver takes the case");
    stdin
        .flush()
        .expect("the pipe to the driver takes the case");
    let line = answers
        .lines()
        .next()
        .expect("the driver answers")
        .expect("the answer is a line");
    serde_json::from_str(&line).expect("the answer is JSON")
}

#[test]
fn the_driver_answers_on_its_wire_and_ends_when_no_case_is_left() {
    let mut child = Command::new(env!("CARGO_BIN_EXE_specte-fuzz-driver"))
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .expect("the driver starts");
    let mut answers = BufReader::new(child.stdout.take().expect("the driver writes its answers"));
    let stdin = child.stdin.as_mut().expect("the driver reads its cases");

    let hello = ask(stdin, &mut answers, r#"{"id": 0, "cmd": "hello"}"#);
    assert_eq!(hello["id"], 0);
    let commands = hello["answer"]["commands"]
        .as_array()
        .expect("`hello` answers the commands");
    for command in [
        "path_parse",
        "host_addwallet",
        "host_showaddr",
        "host_verify_address",
    ] {
        assert!(
            commands.contains(&serde_json::json!(command)),
            "`{command}` is a command the tool asks"
        );
    }

    let parsed = ask(
        stdin,
        &mut answers,
        r#"{"id": 7, "cmd": "path_parse", "path": "m/0"}"#,
    );
    assert_eq!(parsed["id"], 7);
    assert!(parsed["answer"].get("unreachable").is_none(), "{parsed}");

    let unknown = ask(
        stdin,
        &mut answers,
        r#"{"id": 8, "cmd": "no-such-command"}"#,
    );
    assert_eq!(unknown["id"], 8);
    let said = unknown["answer"]["unreachable"]
        .as_str()
        .unwrap_or_default();
    assert!(said.starts_with("unknown command"), "{unknown}");

    drop(child.stdin.take());
    let status = child.wait().expect("the driver ends");
    assert!(status.success(), "{status}");
}
