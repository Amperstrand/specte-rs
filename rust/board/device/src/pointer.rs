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

/// How far a finger travels, in pixels, before it counts as a move: what the loop of the
/// firmware takes (`MOVE_THRESHOLD_PX`, `rust/board/firmware/src/main.rs`), and with it the
/// fingers that are not on the panel, the slide of a console ([`drag`]).
pub const MOVE_PX: i32 = 8;

/// A slide of the finger over the screen, counted in rows of the page under it.
///
/// The page follows the finger: a finger going up brings what is below up, one row down the
/// page for every row of the page (`per_row` pixels) the finger goes up; a finger going
/// down, one row up. Only the way up and down counts. What is not a whole row is kept for
/// what the finger does next, and forgotten when the finger comes down or leaves, and when
/// the page is at an end ([`Slide::stopped`]): the way back starts at once.
#[derive(Debug)]
pub struct Slide {
    /// The way since the last whole row, up positive.
    way: i64,
    /// Where the finger was at its last event.
    last: i32,
}

/// The page that is up, as [`Slide::follow`] takes it: its first row on the screen, how many
/// rows the screen holds, how many rows it has, and the height of a row in pixels
/// (`PageVm::line_h`).
pub type PageUp = (usize, usize, usize, i64);

impl Slide {
    /// A slide that knows of no finger.
    pub const fn new() -> Self {
        Self { way: 0, last: 0 }
    }

    /// What a pointer event scrolls the page by, whose rows are `per_row` pixels tall (a row
    /// of a page is as tall as `PageVm::line_h`): the rows down the page, negative up it.
    /// Zero for a finger that comes down or leaves, and for a move that is not a whole row.
    pub fn event(&mut self, ev: PointerEvent, per_row: i32) -> i64 {
        let per_row = per_row.max(1) as i64;
        match ev.phase {
            Phase::Down => {
                self.way = 0;
                self.last = ev.y;
            }
            Phase::Move => {
                self.way = self
                    .way
                    .saturating_add((self.last as i64).saturating_sub(ev.y as i64));
                self.last = ev.y;
            }
            Phase::Up => self.way = 0,
        }
        let rows = self.way / per_row;
        self.way -= rows * per_row;
        rows
    }

    /// The page did not move, it is at an end: what is left of the way is forgotten.
    pub fn stopped(&mut self) {
        self.way = 0;
    }

    /// The way since the last whole row, up positive: where the finger is going when it
    /// moved less than a row.
    pub fn way(&self) -> i64 {
        self.way
    }

    /// The page under the finger follows it, the way a device takes a pointer event. `page`
    /// is the page that is up ([`PageUp`]); `scroll` moves its window by rows down the page
    /// and says whether it moved. A row of the page for a row of the way ([`Slide::event`]).
    /// What is not a whole row is kept for what the finger does next, and forgotten when the
    /// page is at an end the finger pushes towards ([`Slide::stopped`]), so that the way
    /// back starts at once.
    pub fn follow(
        &mut self,
        event: PointerEvent,
        page: Option<PageUp>,
        scroll: impl FnOnce(i64) -> bool,
    ) {
        let (first, shown, total, line_h) = page.unwrap_or((0, 0, 0, 1));
        let rows = self.event(event, line_h.max(1) as i32);
        let way = self.way();
        let at_an_end =
            total <= shown || (way > 0 && first + shown >= total) || (way < 0 && first == 0);
        if rows != 0 {
            if !scroll(rows) {
                self.stopped();
            }
        } else if at_an_end {
            // a push past an end that is less than a row moves nothing: it is forgotten too,
            // so that the way back starts at once and not a way and a half later
            self.stopped();
        }
    }
}

impl Default for Slide {
    fn default() -> Self {
        Self::new()
    }
}

/// The readings of a finger that slides `rows` rows of a page whose rows are `line_h` pixels
/// tall, for the fingers that are not on the panel: it comes down at (`x`, `y`), goes straight
/// up (`rows` above zero: what stands below the screen comes up) or down by whole rows, and
/// leaves. Read one after the other through a [`Pointer`] and a [`Slide`], as the loop of the
/// firmware reads the touch controller, it is the slide of a finger that went that far.
pub fn drag(x: i32, y: i32, rows: i64, line_h: i64) -> [Option<Sample>; 3] {
    let to = |way: i64| (i64::from(y) - way).clamp(i64::from(i32::MIN), i64::from(i32::MAX)) as i32;
    [
        Some(Sample { x, y }),
        Some(Sample {
            x,
            y: to(rows.saturating_mul(line_h.max(1))),
        }),
        None,
    ]
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::vec::Vec;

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

    /// A finger at (`x`, `y`) after the slide before it, read by a pointer that takes every
    /// move: what it scrolls the page by.
    fn goes(p: &mut Pointer, slide: &mut Slide, x: i32, y: i32) -> i64 {
        let event = p.sample(at(x, y)).expect("one event for a reading");
        slide.event(event, 24)
    }

    #[test]
    fn a_slide_counts_its_way_in_rows() {
        let (mut p, mut s) = (Pointer::new(1), Slide::new());
        assert_eq!(goes(&mut p, &mut s, 240, 400), 0, "the finger comes down");
        assert_eq!(
            goes(&mut p, &mut s, 240, 380),
            0,
            "20 px up: not a row of 24"
        );
        assert_eq!(goes(&mut p, &mut s, 240, 352), 2, "48 px up in all");
        assert_eq!(goes(&mut p, &mut s, 240, 340), 0, "60 px: no row more");
        assert_eq!(goes(&mut p, &mut s, 240, 328), 1, "72 px");
    }

    #[test]
    fn the_way_back_is_counted_from_where_the_finger_turns() {
        let (mut p, mut s) = (Pointer::new(1), Slide::new());
        goes(&mut p, &mut s, 240, 400);
        assert_eq!(
            goes(&mut p, &mut s, 240, 370),
            1,
            "30 px up: one row, 6 px on the way"
        );
        assert_eq!(
            goes(&mut p, &mut s, 240, 400),
            -1,
            "30 px down: one row back"
        );
        assert_eq!(goes(&mut p, &mut s, 240, 430), -1);
    }

    #[test]
    fn a_finger_going_sideways_scrolls_nothing() {
        let (mut p, mut s) = (Pointer::new(1), Slide::new());
        goes(&mut p, &mut s, 100, 400);
        assert_eq!(goes(&mut p, &mut s, 300, 400), 0);
        assert_eq!(goes(&mut p, &mut s, 100, 400), 0);
    }

    #[test]
    fn a_finger_that_leaves_or_comes_down_scrolls_nothing_and_takes_its_way_with_it() {
        let (mut p, mut s) = (Pointer::new(1), Slide::new());
        goes(&mut p, &mut s, 240, 400);
        assert_eq!(goes(&mut p, &mut s, 240, 384), 0, "16 px up: not a row");
        assert_eq!(s.event(p.sample(None).unwrap(), 24), 0, "the finger leaves");
        assert_eq!(
            goes(&mut p, &mut s, 240, 384),
            0,
            "and comes down where it was"
        );
        assert_eq!(
            goes(&mut p, &mut s, 240, 408),
            -1,
            "24 px down is one row back at once: the 16 px before left with the finger"
        );
        assert_eq!(goes(&mut p, &mut s, 240, 392), 0, "16 px up: not a row");
    }

    #[test]
    fn what_is_left_of_a_way_is_forgotten_at_an_end_of_the_page() {
        let (mut p, mut s) = (Pointer::new(1), Slide::new());
        goes(&mut p, &mut s, 240, 400);
        assert_eq!(goes(&mut p, &mut s, 240, 380), 0, "20 px up");
        s.stopped();
        assert_eq!(
            goes(&mut p, &mut s, 240, 410),
            -1,
            "30 px down is a row back at once"
        );
    }

    /// Readings of a finger over a page, through a pointer that takes every move and a slide
    /// that follows: what the slide asked the page to move by, an entry for each whole row or
    /// more. `moves` is what the page answers.
    fn follows(page: PageUp, readings: &[(i32, i32)], moves: bool) -> Vec<i64> {
        let (mut p, mut s) = (Pointer::new(1), Slide::new());
        let mut said = Vec::new();
        for &(x, y) in readings {
            let event = p
                .sample(Some(Sample { x, y }))
                .expect("a pointer that takes every move");
            s.follow(event, Some(page), |rows| {
                said.push(rows);
                moves
            });
        }
        said
    }

    #[test]
    fn the_page_follows_the_finger_a_row_for_a_row() {
        // a page of 40 rows of 24 px, 24 on the screen; the finger goes 20 px (no row), then
        // 24 px, then 24 px more
        assert_eq!(
            follows(
                (0, 24, 40, 24),
                &[(240, 400), (240, 380), (240, 356), (240, 332)],
                true
            ),
            [1, 1]
        );
    }

    #[test]
    fn what_is_left_of_a_way_is_forgotten_where_the_page_does_not_move() {
        // a push down at the top of the page moves nothing: the 16 px of it are forgotten, so
        // 24 px up is a row at once and not after 8 px more
        assert_eq!(
            follows(
                (0, 24, 40, 24),
                &[(240, 400), (240, 440), (240, 416)],
                false
            ),
            [-1, 1]
        );
        // a push of 12 px past the last row is forgotten the same way: 30 px down is a row back
        assert_eq!(
            follows(
                (16, 24, 40, 24),
                &[(240, 400), (240, 388), (240, 418)],
                true
            ),
            [-1]
        );
    }

    #[test]
    fn the_finger_of_a_console_trembles_as_little_as_the_finger_of_the_panel() {
        // the two constants are one: a change to the firmware's fails here
        let firmware = include_str!("../../firmware/src/main.rs");
        assert!(
            firmware.contains(&std::format!("const MOVE_THRESHOLD_PX: i32 = {MOVE_PX};")),
            "MOVE_PX is the MOVE_THRESHOLD_PX of the firmware"
        );
    }

    #[test]
    fn a_finger_that_is_not_on_the_panel_comes_down_goes_whole_rows_and_leaves() {
        let [down, gone, up] = drag(240, 400, 3, 24);
        assert_eq!(down, Some(Sample { x: 240, y: 400 }));
        assert_eq!(
            gone,
            Some(Sample { x: 240, y: 328 }),
            "three rows of 24 px up"
        );
        assert_eq!(up, None, "the finger leaves");
        let [_, gone, _] = drag(240, 400, -2, 24);
        assert_eq!(
            gone,
            Some(Sample { x: 240, y: 448 }),
            "two rows down: the way back"
        );
        let [_, gone, _] = drag(240, 400, i64::MAX, 24);
        assert!(
            gone.unwrap().y < 400,
            "a way past any page is still a way up"
        );
    }
}
