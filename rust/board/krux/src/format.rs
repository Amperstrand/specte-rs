//! The texts of the screens as the upstream lays them out: its wrapping of a text into
//! lines (`Display.to_lines`, src/krux/display.py:266-345), the shortening of a line
//! that does not fit (`Page.fit_to_line`, src/krux/pages/__init__.py:530-548), and the
//! address with its thin spaces (`format_address`, src/krux/format.py:76-78).

use alloc::format;
use alloc::string::{String, ToString};
use alloc::vec;
use alloc::vec::Vec;

use crate::theme as t;
use crate::ui::text;

/// `ascii_chars_per_line`: the characters of the font that fit in the usable width.
pub fn columns() -> usize {
    ((t::WIDTH - 2 * t::DEFAULT_PADDING) / t::FONT_WIDTH) as usize
}

/// `to_lines(text, max_lines)`: the text broken at its newlines and at the last space
/// before a line is full; a word longer than a line is cut where the line ends.
pub fn to_lines(text: &str, max_lines: usize) -> Vec<String> {
    let columns = columns();
    if text.chars().count() <= columns && !text.contains('\n') {
        return vec![text.to_string()];
    }
    let chars: Vec<char> = text.chars().collect();
    let mut lines = Vec::new();
    let mut start = 0;
    let mut end = 0;
    let mut last_space: Option<usize> = None;
    let mut line_pixels = 0usize;
    while end < chars.len() && lines.len() < max_lines {
        let c = chars[end];
        if c == '\n' {
            lines.push(chars[start..end].iter().collect());
            end += 1;
            start = end;
            last_space = None;
            line_pixels = 0;
            continue;
        }
        if c == ' ' {
            last_space = Some(end);
        }
        line_pixels += t::FONT_WIDTH as usize;
        if line_pixels <= (t::WIDTH - 2 * t::DEFAULT_PADDING) as usize {
            end += 1;
            continue;
        }
        match last_space {
            Some(space) => {
                lines.push(chars[start..space].iter().collect());
                end = space + 1;
                last_space = None;
            }
            None => lines.push(chars[start..end].iter().collect()),
        }
        start = end;
        line_pixels = 0;
    }
    if end > start {
        lines.push(chars[start..].iter().collect());
    }
    lines
}

/// The lines of a text on the whole panel.
pub fn lines_of(text: &str) -> Vec<String> {
    to_lines(text, t::TOTAL_LINES as usize)
}

/// How many lines a text takes on the whole panel.
pub fn count_lines(text: &str) -> usize {
    lines_of(text).len()
}

/// `Page.fit_to_line(text, prefix, fixed_chars)`: a text with its prefix that fits on a
/// line, else shortened in the middle with an ellipsis, the ends kept (`crop_middle`).
pub fn fit_to_line(text: &str, prefix: &str, fixed_chars: usize) -> String {
    let usable = columns();
    if prefix.chars().count() + text.chars().count() <= usable {
        return format!("{prefix}{text}");
    }
    if prefix.chars().count() >= usable - 4 {
        if prefix.chars().count() <= usable {
            return prefix.to_string();
        }
        return fit_to_line(prefix, "", 0);
    }
    let usable = usable.saturating_sub(prefix.chars().count() + fixed_chars + 1);
    let half = usable / 2;
    let chars: Vec<char> = text.chars().collect();
    let head: String = chars[..(half + fixed_chars).min(chars.len())].iter().collect();
    let tail: String = chars[chars.len().saturating_sub(half)..].iter().collect();
    format!("{prefix}{head}…{tail}")
}

/// `format_address(address, length=4)`: a space after each four characters.
pub fn format_address(address: &str) -> String {
    let chars: Vec<char> = address.chars().collect();
    let parts: Vec<String> = (0..chars.len())
        .step_by(4)
        .map(|i| chars[i..(i + 4).min(chars.len())].iter().collect())
        .collect();
    parts.join(" ")
}

/// `Disclaimer._pages(warning)`: the pages the disclaimer takes on this panel, where the
/// two paragraphs fit on one; `with_warning` says the warning goes on the last page (the
/// About page, which does not ask for an acknowledgment).
pub fn disclaimer_pages(with_warning: bool) -> Vec<String> {
    let page = format!("{}\n\n{}", text::DISCLAIMER_1, text::DISCLAIMER_2);
    let mut pages = vec![page];
    let available = ((t::HEIGHT - t::DEFAULT_PADDING) / t::FONT_HEIGHT) as usize;
    let needed = if with_warning { available - count_lines(text::OWN_RISK) - 1 } else { available };
    if count_lines(&pages[0]) > needed {
        pages = vec![text::DISCLAIMER_1.to_string(), text::DISCLAIMER_2.to_string()];
    }
    if with_warning {
        let last = pages.last_mut().expect("a page");
        last.push_str("\n\n");
        last.push_str(text::OWN_RISK);
    }
    pages
}

/// The text of the About page: the disclaimer and its warning (`Disclaimer.show`, not
/// acknowledging): one page on this panel.
pub fn about_text() -> String {
    disclaimer_pages(true).join("\n\n")
}

#[cfg(test)]
mod tests {
    use super::*;
    use alloc::vec;

    #[test]
    fn a_text_breaks_at_its_last_space() {
        let lines = to_lines("Krux is a research and development project, made by nerds building tools for their own interests, open to the world.", 20);
        assert_eq!(lines[0], "Krux is a research and");
        // the space after "made" is the last one before the line is full: the line is
        // 25 columns, and the next one starts at "by"
        assert_eq!(lines[1], "development project, made");
        assert!(lines[2].starts_with("by "));
        assert!(lines.iter().all(|l| l.chars().count() <= columns()));
    }

    #[test]
    fn a_newline_ends_a_line() {
        assert_eq!(to_lines("Hardware: amigo\nVersion: 26.11.0", 20), vec!["Hardware: amigo".to_string(), "Version: 26.11.0".to_string()]);
        assert_eq!(to_lines("Short", 20), vec!["Short".to_string()]);
    }

    #[test]
    fn an_address_is_shortened_in_its_middle() {
        let addr = "bc1qxy2kgdygjrsqtzqj2t8j8wf7w4nz7yy4q5h4d6u5opqrx6phz7szv3hcq";
        let line = fit_to_line(addr, "0.\u{2009}", 3);
        assert!(line.starts_with("0.\u{2009}bc1qxy2"));
        assert!(line.ends_with("v3hcq"));
        assert!(line.contains('…'));
        assert!(line.chars().count() <= columns() + 1);
    }

    #[test]
    fn an_address_is_spaced_by_four() {
        assert_eq!(format_address("bc1qxy2kgdygjrsqtzqj2"), "bc1q xy2k gdyg jrsq tzqj 2");
        assert_eq!(format_address("abcd"), "abcd");
    }

    #[test]
    fn the_disclaimer_is_one_page_on_the_amigo() {
        assert_eq!(disclaimer_pages(false).len(), 1);
        let about = about_text();
        assert_eq!(lines_of(&about).len(), count_lines(&text::DISCLAIMER_1) + 1 + count_lines(&text::DISCLAIMER_2) + 1 + 1);
    }
}

/// A fingerprint as the upstream writes it beside a name (`Key.format_fingerprint`,
/// pretty): the symbol of a fingerprint, a thin space, the eight digits; nothing where
/// there is none.
pub fn pretty_fingerprint(hex: &str) -> String {
    if hex.is_empty() {
        String::new()
    } else {
        format!("\u{229A}\u{2009}{hex}")
    }
}
