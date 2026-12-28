//! Text as the model shows it or says it: what the legacy's LVGL drew with private-use
//! glyphs and colour markup, made plain ([`plain`], [`plain_lines`]); and a string, or a
//! list of strings, as `json.dumps` of Python writes it ([`json_string`],
//! [`json_string_list`]), the line a host command answers.

use alloc::format;
use alloc::string::String;
use alloc::vec::Vec;

use crate::is_symbol;

/// Display text: private-use glyphs (LVGL symbols) have no font outside LVGL.
pub fn plain(text: &str) -> String {
    spaced(&without_markup(text), " ")
}

/// [`plain`] with the line breaks kept: a label of the legacy shows them (lv.label breaks
/// its line at a newline), so a title or a line of a page that says several things says
/// them one under the other.
pub fn plain_lines(text: &str) -> String {
    without_markup(text)
        .split('\n')
        .map(|line| spaced(line, " "))
        .collect::<Vec<_>>()
        .join("\n")
}

/// The text with its runs of whitespace as one `separator`.
fn spaced(text: &str, separator: &str) -> String {
    text.split_whitespace().collect::<Vec<_>>().join(separator)
}

/// The text without what is not text, every space as written: a line of a page as the
/// legacy registers its label, the padding of an address included ([`plain`] and
/// [`plain_lines`] fold the spaces, for a title or a row that is drawn).
pub fn without_markup(text: &str) -> String {
    // LVGL recolor markup ("#708092 \u{F040}#") is a colour directive around a glyph,
    // not text: drop the colour token, the closing mark and the private-use glyphs
    let stripped: String = text.chars().filter(|c| !is_symbol(*c)).collect();
    let mut out = String::new();
    let mut rest = stripped.as_str();
    // whether a colour directive is open: its closing mark is dropped with its opening one
    let mut open = false;
    while let Some(pos) = rest.find('#') {
        let (head, tail) = rest.split_at(pos);
        out.push_str(head);
        let hex = tail[1..].chars().take(6).collect::<String>();
        if !open && hex.len() == 6 && hex.chars().all(|c| c.is_ascii_hexdigit()) {
            rest = &tail[7..];
            open = true;
        } else if open {
            rest = &tail[1..];
            open = false;
        } else {
            // a '#' that opens no colour is a character (the number of an address:
            // `Default change #5`)
            out.push('#');
            rest = &tail[1..];
        }
    }
    out.push_str(rest);
    out
}

/// A text as `json.dumps` of Python writes it between quotes: a quote or a backslash
/// is escaped, and so is every character outside the printable ASCII, as `\u` (so that
/// the answer of a host command is the line the legacy answers).
pub fn json_string(text: &str) -> String {
    let mut out = String::from("\"");
    for c in text.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\u{08}' => out.push_str("\\b"),
            '\t' => out.push_str("\\t"),
            '\n' => out.push_str("\\n"),
            '\u{0c}' => out.push_str("\\f"),
            '\r' => out.push_str("\\r"),
            c if (c as u32) < 0x20 || (c as u32) > 0x7e => {
                let code = c as u32;
                if code > 0xffff {
                    // outside the plane a character is a pair of surrogates
                    let code = code - 0x10000;
                    out.push_str(&format!(
                        "\\u{:04x}\\u{:04x}",
                        0xd800 + (code >> 10),
                        0xdc00 + (code & 0x3ff)
                    ));
                } else {
                    out.push_str(&format!("\\u{code:04x}"));
                }
            }
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

/// A list of strings as `json.dumps` of Python writes it: `[` and `]` around the strings
/// as [`json_string`] gives them, joined by `, ` (the answer of `listwallets`).
pub fn json_string_list(items: &[String]) -> String {
    format!(
        "[{}]",
        items
            .iter()
            .map(|item| json_string(item))
            .collect::<Vec<_>>()
            .join(", ")
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A list as `json.dumps` of Python writes it, the line `listwallets` answers in
    /// both hosts (the model and the wallet): nothing, one name, and names with what
    /// JSON escapes.
    #[test]
    fn a_list_is_written_as_json_dumps_writes_it() {
        assert_eq!(json_string_list(&[]), "[]");
        let one = [String::from("Default")];
        assert_eq!(json_string_list(&one), "[\"Default\"]");
        let names = [
            String::from("Default"),
            String::from("My \"Wallet\""),
            String::from("Back\\slash"),
            String::from("\u{c9}coin"),
        ];
        assert_eq!(
            json_string_list(&names),
            "[\"Default\", \"My \\\"Wallet\\\"\", \"Back\\\\slash\", \"\\u00c9coin\"]"
        );
    }
}
