//! The buttons a wallet frontend is driven with, beside the touch: the directions of a
//! joystick, its click, and the buttons beside it. What a press of each does is the
//! frontend's (the SeedSigner frontend moves a focus with them, `specte-seedsigner`); what
//! they are called is the device's, so that a console line, a key of a computer keyboard and
//! a tap on the panel say the same thing to the same frontend.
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
}

impl Key {
    /// The eight buttons, in the order the hardware numbers them.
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
        }
    }

    /// The button a name says, read without regard to its case and to the space around it;
    /// `None` where the name is no button.
    pub fn from_name(name: &str) -> Option<Key> {
        let lower = name.trim().to_ascii_lowercase();
        Key::ALL.into_iter().find(|k| k.name().to_ascii_lowercase() == lower)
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
