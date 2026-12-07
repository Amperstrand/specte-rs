//! A touch controller reports coordinates; a user interface wants pointer events.

/// One reading of the touch controller: where the first finger is.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Sample {
    pub x: i32,
    pub y: i32,
}

/// What a finger just did.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Phase {
    Down,
    Move,
    Up,
}

/// One pointer event, as a user interface would receive it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PointerEvent {
    pub phase: Phase,
    pub x: i32,
    pub y: i32,
    /// Set on `Up` only: the finger went down and came up without a move in between, so
    /// this is a tap at (`x`, `y`).
    pub tap: bool,
}

/// Turns samples into pointer events.
///
/// A finger that trembles does not move: a sample counts as a move only once the finger
/// is at least `threshold` pixels away from where the last event put it.
#[derive(Debug)]
pub struct Pointer {
    threshold: i32,
    down: bool,
    x: i32,
    y: i32,
    moved: bool,
}

impl Pointer {
    /// `threshold` is in pixels; values below 1 count as 1.
    pub const fn new(threshold: i32) -> Self {
        Self {
            threshold: if threshold < 1 { 1 } else { threshold },
            down: false,
            x: 0,
            y: 0,
            moved: false,
        }
    }

    /// Feed one reading. `None` means: no finger on the panel.
    pub fn sample(&mut self, reading: Option<Sample>) -> Option<PointerEvent> {
        match reading {
            Some(s) if !self.down => {
                self.down = true;
                self.moved = false;
                self.x = s.x;
                self.y = s.y;
                Some(PointerEvent {
                    phase: Phase::Down,
                    x: s.x,
                    y: s.y,
                    tap: false,
                })
            }
            Some(s) => {
                if self.within_threshold(s.x, s.y) {
                    return None;
                }
                self.moved = true;
                self.x = s.x;
                self.y = s.y;
                Some(PointerEvent {
                    phase: Phase::Move,
                    x: s.x,
                    y: s.y,
                    tap: false,
                })
            }
            None if self.down => {
                self.down = false;
                Some(PointerEvent {
                    phase: Phase::Up,
                    x: self.x,
                    y: self.y,
                    tap: !self.moved,
                })
            }
            None => None,
        }
    }

    /// True between a `Down` and its `Up`.
    pub fn is_down(&self) -> bool {
        self.down
    }

    fn within_threshold(&self, x: i32, y: i32) -> bool {
        let dx = (x - self.x) as i64;
        let dy = (y - self.y) as i64;
        let limit = self.threshold as i64;
        dx * dx + dy * dy < limit * limit
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn at(x: i32, y: i32) -> Option<Sample> {
        Some(Sample { x, y })
    }

    fn phase(ev: Option<PointerEvent>) -> Option<Phase> {
        ev.map(|e| e.phase)
    }

    #[test]
    fn a_finger_coming_down_is_one_down_event() {
        let mut p = Pointer::new(8);
        assert_eq!(
            p.sample(at(10, 20)),
            Some(PointerEvent {
                phase: Phase::Down,
                x: 10,
                y: 20,
                tap: false
            })
        );
        assert!(p.is_down());
        assert_eq!(p.sample(at(10, 20)), None);
    }

    #[test]
    fn a_trembling_finger_does_not_move() {
        let mut p = Pointer::new(8);
        p.sample(at(100, 100));
        for (x, y) in [(104, 100), (100, 104), (105, 105), (97, 96)] {
            assert_eq!(
                p.sample(at(x, y)),
                None,
                "({x}, {y}) is within the threshold"
            );
        }
        assert!(p.is_down());
    }

    #[test]
    fn a_finger_far_enough_away_moves_and_takes_the_new_place() {
        let mut p = Pointer::new(8);
        p.sample(at(100, 100));
        assert_eq!(p.sample(at(107, 100)), None, "7 pixels: a tremble");
        assert_eq!(p.sample(at(106, 104)), None, "7.2 pixels: a tremble");
        let moved = p.sample(at(107, 104)).expect("8.06 pixels: a move");
        assert_eq!((moved.phase, moved.x, moved.y), (Phase::Move, 107, 104));
        assert_eq!(
            p.sample(at(113, 109)),
            None,
            "7.8 pixels from the new place: a tremble"
        );
        let back = p.sample(at(100, 100)).unwrap();
        assert_eq!((back.phase, back.x, back.y), (Phase::Move, 100, 100));
    }

    #[test]
    fn lifting_the_finger_is_one_up_event_at_the_last_place() {
        let mut p = Pointer::new(8);
        p.sample(at(10, 20));
        p.sample(at(30, 40));
        assert_eq!(
            p.sample(None),
            Some(PointerEvent {
                phase: Phase::Up,
                x: 30,
                y: 40,
                tap: false
            })
        );
        assert_eq!(p.sample(None), None);
        assert!(!p.is_down());
    }

    #[test]
    fn down_and_up_without_a_move_is_a_tap() {
        let mut p = Pointer::new(8);
        p.sample(at(200, 300));
        assert_eq!(p.sample(at(205, 300)), None);
        assert_eq!(
            p.sample(None),
            Some(PointerEvent {
                phase: Phase::Up,
                x: 200,
                y: 300,
                tap: true
            })
        );
    }

    #[test]
    fn a_move_cancels_the_tap() {
        let mut p = Pointer::new(8);
        p.sample(at(200, 300));
        assert_eq!(phase(p.sample(at(209, 300))), Some(Phase::Move));
        let up = p.sample(None).unwrap();
        assert_eq!((up.phase, up.tap, up.x), (Phase::Up, false, 209));
    }

    #[test]
    fn a_second_tap_is_a_new_down() {
        let mut p = Pointer::new(8);
        p.sample(at(1, 2));
        p.sample(None);
        assert_eq!(
            p.sample(at(3, 4)),
            Some(PointerEvent {
                phase: Phase::Down,
                x: 3,
                y: 4,
                tap: false
            })
        );
    }

    #[test]
    fn a_tremble_of_the_first_sample_does_not_count_as_a_move() {
        // The tremble before a second tap must not leak into it: every Down starts clean.
        let mut p = Pointer::new(8);
        p.sample(at(200, 300));
        p.sample(None);
        p.sample(at(210, 300));
        assert_eq!(
            p.sample(None),
            Some(PointerEvent {
                phase: Phase::Up,
                x: 210,
                y: 300,
                tap: true
            })
        );
    }

    #[test]
    fn no_finger_no_event() {
        let mut p = Pointer::new(8);
        assert_eq!(p.sample(None), None);
        assert_eq!(p.sample(None), None);
        assert!(!p.is_down());
    }

    #[test]
    fn a_threshold_below_one_still_debounces() {
        let mut p = Pointer::new(0);
        p.sample(at(50, 50));
        assert_eq!(p.sample(at(50, 50)), None);
        assert_eq!(phase(p.sample(at(51, 50))), Some(Phase::Move));
    }

    #[test]
    fn far_apart_coordinates_do_not_overflow() {
        let mut p = Pointer::new(8);
        p.sample(at(-32768, -32768));
        assert_eq!(phase(p.sample(at(32767, 32767))), Some(Phase::Move));
    }
}
