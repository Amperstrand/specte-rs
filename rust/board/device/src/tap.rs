//! Where a tap lands: the widget under one point of the screen.

use specte_model::{BtnVm, KeyVm, ScreenWidgets, SwVm};

/// The widget a tap lands on.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Tap<'a> {
    /// A button, one that can be pressed.
    Button(&'a BtnVm),
    /// An ON/OFF switch whose row has a toggle.
    Switch(&'a SwVm),
    /// A key of a keypad: a digit, or a key the harness knows by its symbol.
    Key(&'a KeyVm),
}

fn within(x: i64, y: i64, w: i64, h: i64, px: i64, py: i64) -> bool {
    px >= x && px < x + w && py >= y && py < y + h
}

/// The widget a tap at (`x`, `y`) lands on, in the order a screen is stacked: a button before
/// a switch or a key underneath it, and among those of a kind the one drawn last, which is
/// the one on top (the renderer draws a kind in the order the list has them, so a later one
/// lies over an earlier one where their boxes overlap).
///
/// Two things take no tap here: a blank cell of a keypad, and a switch whose row has no toggle
/// to send. A button that cannot be pressed is passed over — what is under it is reached — but
/// a key the screen shows inactive is found like any key: the device takes the tap and does
/// nothing with it, and nothing under the key is reached (`Session::tap`; #635). The box of a
/// widget runs from its corner up to, not including, the far edge.
pub fn hit<'a>(screen: &'a ScreenWidgets, x: i64, y: i64) -> Option<Tap<'a>> {
    screen
        .buttons
        .iter()
        .filter(|b| b.enabled)
        .rfind(|b| within(b.x, b.y, b.w, b.h, x, y))
        .map(Tap::Button)
        .or_else(|| {
            screen
                .switches
                .iter()
                .filter(|s| !s.action.is_empty())
                .rfind(|s| within(s.x, s.y, s.w, s.h, x, y))
                .map(Tap::Switch)
        })
        .or_else(|| {
            screen
                .keys
                .iter()
                .filter(|k| !k.key.is_empty())
                .rfind(|k| within(k.x, k.y, k.w, k.h, x, y))
                .map(Tap::Key)
        })
}

/// The button a tap at (`x`, `y`) lands on ([`hit`]), by its rank among the buttons of the
/// screen; `None` where it lands on no button.
pub fn button_at(screen: &ScreenWidgets, x: i64, y: i64) -> Option<usize> {
    let Tap::Button(under) = hit(screen, x, y)? else {
        return None;
    };
    screen.buttons.iter().position(|b| core::ptr::eq(b, under))
}

#[cfg(test)]
mod tests {
    use super::*;
    use specte_model::Lbl;
    use std::string::String;
    use std::vec;
    use std::vec::Vec;

    fn button(x: i64, y: i64, w: i64, h: i64, text: &str, enabled: bool) -> BtnVm {
        BtnVm {
            x,
            y,
            w,
            h,
            text: String::from(text),
            color: String::new(),
            text_color: String::new(),
            enabled,
        }
    }

    fn key(x: i64, y: i64, key: &str) -> KeyVm {
        KeyVm {
            x,
            y,
            w: 160,
            h: 120,
            key: String::from(key),
            text: String::new(),
            size: 28,
            color: String::new(),
            text_color: String::new(),
            enabled: true,
        }
    }

    fn switch(x: i64, y: i64, action: &str) -> SwVm {
        SwVm {
            x,
            y,
            w: 100,
            h: 40,
            on: false,
            track: String::new(),
            track_on: String::new(),
            knob: String::new(),
            action: String::from(action),
        }
    }

    fn screen(buttons: Vec<BtnVm>, switches: Vec<SwVm>, keys: Vec<KeyVm>) -> ScreenWidgets {
        ScreenWidgets {
            template: String::new(),
            labels: Vec::<Lbl>::new(),
            buttons,
            switches,
            areas: Vec::new(),
            keys,
            qrs: Vec::new(),
            arcs: Vec::new(),
            mboxes: Vec::new(),
            pages: Vec::new(),
            background: String::new(),
            topbar: String::new(),
            hold: None,
        }
    }

    fn which(screen: &ScreenWidgets, x: i64, y: i64) -> Option<&str> {
        hit(screen, x, y).map(|t| match t {
            Tap::Button(b) => b.text.as_str(),
            Tap::Switch(s) => s.action.as_str(),
            Tap::Key(k) => k.key.as_str(),
        })
    }

    #[test]
    fn a_tap_lands_inside_the_box_of_a_widget_and_on_its_edges() {
        let s = screen(vec![button(20, 700, 440, 70, "Next", true)], vec![], vec![]);
        assert_eq!(which(&s, 20, 700), Some("Next"), "the corner is inside");
        assert_eq!(
            which(&s, 459, 769),
            Some("Next"),
            "the last pixel is inside"
        );
        for (x, y) in [(19, 700), (460, 700), (20, 699), (240, 770), (460, 769)] {
            assert_eq!(which(&s, x, y), None, "({x}, {y}) is outside");
        }
    }

    #[test]
    fn a_button_that_cannot_be_pressed_takes_no_tap() {
        let s = screen(
            vec![button(20, 700, 440, 70, "Next", false)],
            vec![],
            vec![],
        );
        assert_eq!(which(&s, 240, 735), None);
    }

    #[test]
    fn a_button_takes_the_tap_before_what_lies_under_it() {
        let s = screen(
            vec![button(0, 0, 480, 800, "Yes", true)],
            vec![switch(300, 100, "qr")],
            vec![key(160, 220, "5")],
        );
        assert_eq!(which(&s, 350, 120), Some("Yes"));
        assert_eq!(which(&s, 200, 280), Some("Yes"));
    }

    #[test]
    fn of_two_buttons_under_one_tap_the_one_drawn_last_takes_it() {
        // a full-width button under two half-width ones that were put on the screen after it
        let s = screen(
            vec![
                button(0, 700, 480, 70, "Cancel", true),
                button(20, 700, 215, 70, "Yes", true),
                button(245, 700, 215, 70, "No", true),
            ],
            vec![],
            vec![],
        );
        assert_eq!(
            which(&s, 120, 735),
            Some("Yes"),
            "not the Cancel under the box"
        );
        assert_eq!(which(&s, 350, 735), Some("No"));
        assert_eq!(which(&s, 10, 735), Some("Cancel"), "where only it lies");
        // a button that cannot be pressed is not in the way of one that can
        let s = screen(
            vec![
                button(0, 700, 480, 70, "Cancel", true),
                button(20, 700, 215, 70, "Yes", false),
            ],
            vec![],
            vec![],
        );
        assert_eq!(which(&s, 120, 735), Some("Cancel"));
    }

    #[test]
    fn a_button_is_named_by_its_rank_and_it_is_the_one_under_the_tap() {
        let s = screen(
            vec![
                button(0, 700, 480, 70, "Cancel", true),
                button(20, 700, 215, 70, "Yes", true),
                button(245, 700, 215, 70, "No", true),
            ],
            vec![switch(0, 0, "qr")],
            vec![],
        );
        assert_eq!(button_at(&s, 350, 735), Some(2), "the No over the Cancel");
        assert_eq!(
            button_at(&s, 10, 735),
            Some(0),
            "the Cancel where only it lies"
        );
        assert_eq!(
            button_at(&s, 240, 735),
            Some(0),
            "between Yes and No: the Cancel under them"
        );
        assert_eq!(button_at(&s, 50, 20), None, "the switch is no button");
    }

    #[test]
    fn a_switch_is_found_under_a_tap_and_only_when_its_row_toggles() {
        let s = screen(
            vec![],
            vec![switch(300, 100, "qr"), switch(300, 300, "")],
            vec![],
        );
        assert_eq!(which(&s, 340, 119), Some("qr"));
        assert_eq!(which(&s, 340, 319), None, "a switch with nothing to send");
        assert_eq!(which(&s, 299, 100), None);
    }

    #[test]
    fn a_key_is_found_under_a_tap_and_a_blank_cell_is_not_a_key() {
        let s = screen(vec![], vec![], vec![key(0, 220, "7"), key(320, 580, "")]);
        assert_eq!(which(&s, 159, 339), Some("7"));
        assert_eq!(which(&s, 400, 640), None, "the blank cell");
        assert_eq!(which(&s, 160, 220), None, "the next cell over");
    }
}
