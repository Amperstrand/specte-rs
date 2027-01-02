//! The buttons a wallet frontend is driven with, beside the touch: the directions of a
//! joystick, its click, the buttons beside it, and a long press of three of them. What a
//! press of each does is the frontend's (the SeedSigner frontend moves a focus with them,
//! `specte-seedsigner`; the Krux frontend pages its menus and reads a long press of them,
//! `specte-krux`); what they are called is the device's, so that a console line, a key of a
//! computer keyboard and a tap on the panel say the same thing to the same frontend.
//!
//! The names are those the SeedSigner hardware reads (`HardwareButtonsConstants`,
//! src/seedsigner/hardware/buttons.py:169-205): a frontend that has fewer buttons takes
//! the ones it knows and refuses the rest.


/// A press of one button of the device.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Key {
    Up,
    Down,
    Left,
    Right,
    /// The joystick pressed down (a click).
    Press,
    /// The first button beside the joystick.
    Key1,
    /// The second button beside the joystick.
    Key2,
    /// The third button beside the joystick.
    Key3,
    /// A button of the device held down, as the Krux frontend reads a long press of its
    /// three buttons (krux/input.py, `_detect_press_type`: a second on the clock). The
    /// long press of `Press` is `PressLong`, of `Key1` is `Key1Long`, of `Key2` is
    /// `Key2Long`; the SeedSigner frontend has no long press, and the Specter frontend
    /// takes no button of the device at all.
    PressLong,
    Key1Long,
    Key2Long,
}

impl Key {
    /// The eight buttons, in the order the hardware numbers them: the short presses, what
    /// a device reads when a button goes down. The long presses are [`Key::LONG`].
    pub const ALL: [Key; 8] = [
        Key::Up,
        Key::Down,
        Key::Left,
        Key::Right,
        Key::Press,
        Key::Key1,
        Key::Key2,
        Key::Key3,
    ];

    /// The three long presses of the device, beside [`Key::ALL`]: a button of the Krux
    /// frontend held for a second.
    pub const LONG: [Key; 3] = [Key::PressLong, Key::Key1Long, Key::Key2Long];

    /// The name of the button as a line of the console says it (`{"cmd":"button",..}`),
    /// without regard to its case: `UP`, `Down`, `press`, `key1`...
    pub fn name(&self) -> &'static str {
        match self {
            Key::Up => "UP",
            Key::Down => "DOWN",
            Key::Left => "LEFT",
            Key::Right => "RIGHT",
            Key::Press => "PRESS",
            Key::Key1 => "KEY1",
            Key::Key2 => "KEY2",
            Key::Key3 => "KEY3",
            Key::PressLong => "PRESS_LONG",
            Key::Key1Long => "KEY1_LONG",
            Key::Key2Long => "KEY2_LONG",
        }
    }

    /// The button a name says, read without regard to its case and to the space around it;
    /// `None` where the name is no button.
    pub fn from_name(name: &str) -> Option<Key> {
        let lower = name.trim().to_ascii_lowercase();
        Key::ALL
            .into_iter()
            .chain(Key::LONG)
            .find(|k| k.name().to_ascii_lowercase() == lower)
    }

    /// Whether this is a long press of a button ([`Key::LONG`]).
    pub fn is_long(self) -> bool {
        Key::LONG.contains(&self)
    }

    /// The short press of the button a long press is the long press of (`PRESS_LONG` is
    /// `PRESS`); `self` for a press that is not long.
    pub fn short(self) -> Key {
        match self {
            Key::PressLong => Key::Press,
            Key::Key1Long => Key::Key1,
            Key::Key2Long => Key::Key2,
            other => other,
        }
    }

    /// The button a key of a computer keyboard says, as the web simulator maps them
    /// (the arrow keys, `Enter` or a space for the click, `1`, `2` and `3` for the buttons
    /// beside the joystick).
    pub fn from_code(code: &str) -> Option<Key> {
        match code {
            "ArrowUp" => Some(Key::Up),
            "ArrowDown" => Some(Key::Down),
            "ArrowLeft" => Some(Key::Left),
            "ArrowRight" => Some(Key::Right),
            "Enter" | "Space" | "NumpadEnter" => Some(Key::Press),
            "Digit1" | "Numpad1" => Some(Key::Key1),
            "Digit2" | "Numpad2" => Some(Key::Key2),
            "Digit3" | "Numpad3" => Some(Key::Key3),
            _ => None,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_name_round_trips() {
        for k in Key::ALL {
            assert_eq!(Key::from_name(k.name()), Some(k));
        }
        assert_eq!(Key::from_name(" down "), Some(Key::Down));
        assert_eq!(Key::from_name("press"), Some(Key::Press));
        assert_eq!(Key::from_name("key3"), Some(Key::Key3));
        for k in Key::LONG {
            assert_eq!(Key::from_name(k.name()), Some(k));
            assert!(k.is_long());
            assert!(!k.short().is_long());
        }
        assert_eq!(Key::from_name("PRESS_LONG"), Some(Key::PressLong));
        assert_eq!(Key::from_name("key2_long"), Some(Key::Key2Long));
        assert_eq!(Key::PressLong.short(), Key::Press);
    }

    #[test]
    fn what_is_no_button_is_no_button() {
        assert_eq!(Key::from_name("KEY4"), None);
        assert_eq!(Key::from_name(""), None);
        assert_eq!(Key::from_name("a"), None);
    }

    #[test]
    fn the_keys_of_a_computer_map_to_the_buttons() {
        assert_eq!(Key::from_code("ArrowLeft"), Some(Key::Left));
        assert_eq!(Key::from_code("Enter"), Some(Key::Press));
        assert_eq!(Key::from_code("Space"), Some(Key::Press));
        assert_eq!(Key::from_code("Digit2"), Some(Key::Key2));
        assert_eq!(Key::from_code("KeyA"), None);
    }
}
