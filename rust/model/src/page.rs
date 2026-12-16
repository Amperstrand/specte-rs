//! A page of the screen: more lines than its box holds, the lines beyond the first screen
//! reached by scrolling (the `lv.page` of the legacy).
//!
//! The rows of a page are made here, not in a renderer, so that the device, which scrolls
//! the page, and every renderer, which draws it, agree on what is on the screen: a line of
//! the wallet is cut into rows of the width of the page, a row is one line of the font, and
//! the window of rows shown moves by whole rows. The width is counted in characters of the
//! font the board draws a page with ([`char_px`]); a renderer whose font is wider shows
//! what it can of each row, never less rows.

use alloc::string::String;
use alloc::vec::Vec;

use crate::crypto::WARNED;
use crate::plain_lines;

/// One line of a page: cut from a line of the wallet, at its last space that fits.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct PageRow {
    pub text: String,
    /// The line stands under a warning: it is drawn in the colour of one.
    pub warning: bool,
}

/// A page as a renderer draws it: its box, every row of it, and the rows on the screen.
#[derive(Clone, Debug, PartialEq)]
pub struct PageVm {
    pub x: i64,
    pub y: i64,
    pub w: i64,
    pub h: i64,
    /// Every row of the page, from its first line.
    pub rows: Vec<PageRow>,
    /// The first row on the screen, and how many rows the box holds.
    pub first: usize,
    pub shown: usize,
    pub size: i64,
    /// From the top of one row to the top of the next.
    pub line_h: i64,
    pub color: String,
    pub warned: String,
    /// The thumb that says, where the page has rows outside the window, which part of it
    /// is on the screen.
    pub thumb: String,
}

/// The width of a character of a page on the board, in px: the bitmap font the renderer of
/// the board draws a size of the theme with is as wide as this a character
/// (`font_for`, `rust/board/render/src/text.rs`).
pub fn char_px(size: i64) -> i64 {
    match size {
        7 => 5,
        8 => 5,
        9 => 6,
        10 => 6,
        11..=12 => 6,
        13..=14 => 7,
        15..=19 => 9,
        20.. => 10,
        _ => 4,
    }
}

impl PageVm {
    /// The rows on the screen.
    pub fn visible(&self) -> &[PageRow] {
        &self.rows[self.first.min(self.rows.len())..(self.first + self.shown).min(self.rows.len())]
    }

    /// The last position the window can be moved to.
    pub fn last(&self) -> usize {
        self.rows.len().saturating_sub(self.shown)
    }
}

/// The first row shown for a scroll position: `scroll` rows down from the top of the page,
/// never past its last row.
pub fn window(total: usize, shown: usize, scroll: i64) -> usize {
    (scroll.max(0) as usize).min(total.saturating_sub(shown))
}

/// The lines of a wallet as the rows of a page `budget` characters wide: a line that fits
/// is a row; a line that does not is cut after its last space that fits, and anywhere
/// where no space does (an address). A line marked with the warning symbol ([`WARNED`])
/// gives warning rows, without the mark.
pub fn page_rows(lines: &[String], budget: usize) -> Vec<PageRow> {
    let budget = budget.max(1);
    let mut rows = Vec::new();
    for line in lines {
        let warning = line.starts_with(WARNED);
        let text = plain_lines(line);
        // a line break in a line of the wallet starts a row, as it does in a label
        for paragraph in text.split('\n') {
            cut(paragraph, budget, warning, &mut rows);
        }
    }
    rows
}

/// One line of text as rows: [`page_rows`].
fn cut(text: &str, budget: usize, warning: bool, rows: &mut Vec<PageRow>) {
    let mut rest = text;
    loop {
        if rest.chars().count() <= budget {
            rows.push(PageRow {
                text: String::from(rest),
                warning,
            });
            break;
        } // the last space among the first characters that fit, and where the first that
          // does not begins
        let mut cut = rest.len();
        let mut space = None;
        for (at, (i, c)) in rest.char_indices().enumerate() {
            if c == ' ' && at <= budget {
                space = Some(i);
            }
            if at == budget {
                cut = i;
                break;
            }
        }
        let (row, tail) = match space {
            Some(0) => (None, &rest[1..]),
            Some(i) => (Some(&rest[..i]), rest[i + 1..].trim_start_matches(' ')),
            None => (Some(&rest[..cut]), &rest[cut..]),
        };
        if let Some(row) = row.filter(|row| !row.is_empty()) {
            rows.push(PageRow {
                text: String::from(row),
                warning,
            });
        }
        if tail.is_empty() {
            break;
        }
        rest = tail;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn rows(lines: &[&str], budget: usize) -> Vec<String> {
        page_rows(
            &lines.iter().map(|l| l.to_string()).collect::<Vec<_>>(),
            budget,
        )
        .iter()
        .map(|r| r.text.clone())
        .collect()
    }

    #[test]
    fn a_line_that_fits_is_one_row_and_the_rest_follow_its_last_space() {
        assert_eq!(
            rows(&["Fee: 1000 satoshi (1.00%)"], 44),
            ["Fee: 1000 satoshi (1.00%)"]
        );
        // 52 characters, 19 of them before the space that is cut at
        assert_eq!(
            rows(
                &["Multiple unknown inputs may be from different wallets!"],
                44
            ),
            ["Multiple unknown inputs may be from", "different wallets!"]
        );
        assert_eq!(rows(&["one two three"], 5), ["one", "two", "three"]);
        // a word wider than the row is cut anywhere: the row is never stuck
        assert_eq!(rows(&["one two three"], 3), ["one", "two", "thr", "ee"]);
    }

    #[test]
    fn a_number_sign_that_opens_no_colour_is_a_character() {
        // the number of an address, as the legacy writes it
        assert_eq!(crate::plain("Default change #5"), "Default change #5");
        assert_eq!(plain_lines("branch 1 #3)\n#4"), "branch 1 #3)\n#4");
        // a colour directive around a glyph is not text, neither its opening nor its
        // closing mark
        assert_eq!(
            crate::plain("#708092 12-word mnemonic #"),
            "12-word mnemonic"
        );
        assert_eq!(
            crate::plain_lines("#7f8fa4 KEY INFO: #\nCard has data"),
            "KEY INFO:\nCard has data"
        );
        // and once the directive is closed, a number sign is a character again
        assert_eq!(crate::plain("#708092 change # and #5"), "change and #5");
    }

    #[test]
    fn a_line_break_in_a_line_starts_a_row_and_each_row_keeps_the_line_s_warning() {
        let lines = vec![format!("{WARNED}WARNING! one\ntwo"), "three".to_string()];
        let rows = page_rows(&lines, 44);
        assert_eq!(
            rows.iter()
                .map(|r| (r.text.as_str(), r.warning))
                .collect::<Vec<_>>(),
            [("WARNING! one", true), ("two", true), ("three", false)]
        );
    }

    #[test]
    fn a_line_without_a_space_is_cut_anywhere_and_spaces_leave_no_empty_row() {
        assert_eq!(
            rows(&["abcdefghijklmnop"], 5),
            ["abcde", "fghij", "klmno", "p"]
        );
        // a text with two spaces and one at its end: no row of spaces, no row after it
        assert_eq!(rows(&["abcd  efgh  "], 4), ["abcd", "efgh"]);
        assert_eq!(rows(&["  abcd"], 44), ["abcd"]);
        assert_eq!(rows(&[""], 44), [""]);
    }

    #[test]
    fn the_mark_of_a_warning_stays_out_of_the_row_and_colours_it() {
        let lines = vec![
            format!("{WARNED}WARNING!"),
            "0.00100000 tBTC to".to_string(),
        ];
        let rows = page_rows(&lines, 44);
        assert_eq!(
            rows.iter()
                .map(|r| (r.text.as_str(), r.warning))
                .collect::<Vec<_>>(),
            [("WARNING!", true), ("0.00100000 tBTC to", false)]
        );
    }

    #[test]
    fn the_window_never_passes_the_last_row() {
        assert_eq!(
            (window(40, 24, 0), window(40, 24, 16), window(40, 24, 99)),
            (0, 16, 16)
        );
        assert_eq!(
            (window(10, 24, 0), window(10, 24, 7), window(0, 24, 3)),
            (0, 0, 0)
        );
        assert_eq!(window(40, 24, -3), 0);
    }
}
