//! The screen: one function for the whole view model.

use embedded_graphics::geometry::{Angle, Dimensions, Point, Size};
use embedded_graphics::pixelcolor::{Rgb888, RgbColor};
use embedded_graphics::prelude::{DrawTarget, Drawable, Primitive};
use embedded_graphics::primitives::{
    Arc, Circle, CornerRadii, PrimitiveStyle, Rectangle, RoundedRectangle,
};
use specte_model::{
    ArcVm, BtnVm, HoldVm, KeyVm, Lbl, MboxVm, PageVm, QrVm, ScreenWidgets, SwVm, TaVm, HELD,
};

use crate::canvas::{Canvas, TrueColor};
use crate::text::{draw_text, Align, TextStyle, VAlign, Wrap};

/// The bar in the colour of the network at the top of the screen, in pixels.
pub const TOP_BAR: u32 = 5;
/// The corner radius of a button, in pixels.
const BUTTON_RADIUS: i32 = 10;
/// The font size of the text of a button.
const BUTTON_TEXT: i32 = 22;
/// The space between the edge of a message box and its text, in pixels.
const MESSAGE_MARGIN: i32 = 20;
/// The side the spinner is laid out on before it is scaled into its box, and on that side the
/// radius of its ring and the sweep of its segment.
const SPINNER_BOX: i32 = 200;
const SPINNER_RADIUS: i32 = 90;
const SPINNER_SWEEP: i32 = 30;
/// The width of the thumb of a page, its least height, and its distance from the lines.
const THUMB: i32 = 6;
const THUMB_LEAST: i32 = 40;
const THUMB_GAP: i32 = 8;
/// The bar of a hold on a button: how tall, how far above the bottom of the button, and how
/// far in from its sides, clear of the rounded corners.
const HOLD_BAR: i32 = 6;
const HOLD_GAP: i32 = 6;
const HOLD_INSET: i32 = BUTTON_RADIUS;

/// The colour of a `#RRGGBB` of the theme; black when the text is not one.
pub fn parse_color(hex: &str) -> Rgb888 {
    let digits =
        |at: usize| u32::from_str_radix(hex.get(at..at + 2).unwrap_or(""), 16).unwrap_or(0) as u8;
    match hex.as_bytes() {
        [b'#', r1, r2, g1, g2, b1, b2]
            if [r1, r2, g1, g2, b1, b2]
                .iter()
                .all(|d| d.is_ascii_hexdigit()) =>
        {
            Rgb888::new(digits(1), digits(3), digits(5))
        }
        _ => Rgb888::BLACK,
    }
}

/// An opacity in percent of the spec, as 0..=255.
fn percent(pct: i64) -> u8 {
    (pct.clamp(0, 100) * 255 / 100) as u8
}

fn rect(x: i64, y: i64, w: i64, h: i64) -> Rectangle {
    Rectangle::new(
        Point::new(x as i32, y as i32),
        Size::new(w.max(0) as u32, h.max(0) as u32),
    )
}

/// A panel with rounded corners: the canvas for a solid one, a tint for a translucent one.
fn panel<D: DrawTarget>(target: &mut D, rect: Rectangle, radius: i32, color: Rgb888)
where
    D::Color: TrueColor,
{
    let radius = (radius.max(0) as u32).min(rect.size.width.min(rect.size.height) / 2);
    let _ = RoundedRectangle::new(rect, CornerRadii::new(Size::new(radius, radius)))
        .into_styled(PrimitiveStyle::with_fill(color.into()))
        .draw(target);
}

/// Draw the screen: what the view model holds, in the order the simulator's window holds it.
/// A hold on a button ([`ScreenWidgets::hold`]) is drawn with its button: the words of a short
/// tap in place of its text, and the bar of the hold along its bottom.
pub fn draw<C: TrueColor>(canvas: &mut Canvas<'_, C>, vm: &ScreenWidgets) {
    canvas.clear(parse_color(&vm.background).into());
    canvas.fill(
        Rectangle::new(Point::zero(), Size::new(canvas.size().width, TOP_BAR)),
        parse_color(&vm.topbar).into(),
    );
    for l in &vm.labels {
        label(canvas, l);
    }
    for p in &vm.pages {
        page(canvas, p);
    }
    for q in &vm.qrs {
        code(canvas, q);
    }
    for s in &vm.switches {
        switch(canvas, s);
    }
    for a in &vm.areas {
        area(canvas, a);
    }
    for k in &vm.keys {
        key(canvas, k);
    }
    for a in &vm.arcs {
        spinner(canvas, a);
    }
    for m in &vm.mboxes {
        message_box(canvas, m);
    }
    for (at, b) in vm.buttons.iter().enumerate() {
        button(canvas, b, vm.hold.filter(|h| h.button == at));
    }
}

/// The bar of a hold on a button, as [`draw`] draws it on the `at`-th button of the screen:
/// drawn again alone, and the part of the canvas it lies in, for a device to hand to the
/// panel ([`present_part`]) when the hold moved on and nothing else on the screen did. The
/// bar lies inside the button, clear of its text, so the pixels around it are as a whole
/// draw leaves them. `None` where the screen holds no hold on that button, or the button
/// cannot be pressed: translucent as it is, the bar would not be what `draw` draws.
pub fn bar<C: TrueColor>(
    canvas: &mut Canvas<'_, C>,
    vm: &ScreenWidgets,
    at: usize,
) -> Option<Rectangle> {
    let hold = vm.hold.filter(|h| h.button == at)?;
    let b = vm.buttons.get(at).filter(|b| b.enabled)?;
    hold_bar(canvas, b, hold.done);
    canvas.part(hold_track(b))
}

/// Hand a part of a finished picture to the panel: the pixels of the canvas inside `rect`,
/// row by row from the top, in the order the target takes them.
pub fn present_part<C: TrueColor, D>(
    canvas: &Canvas<'_, C>,
    rect: Rectangle,
    target: &mut D,
) -> Result<(), D::Error>
where
    D: DrawTarget<Color = C>,
{
    let Some(part) = canvas.part(rect) else {
        return Ok(());
    };
    let width = canvas.size().width as usize;
    let (x0, y0) = (part.top_left.x as usize, part.top_left.y as usize);
    let (x1, y1) = (
        x0 + part.size.width as usize,
        y0 + part.size.height as usize,
    );
    let pixels = canvas.as_pixels();
    target.fill_contiguous(
        &part,
        (y0..y1).flat_map(move |y| pixels[y * width + x0..y * width + x1].iter().copied()),
    )
}

/// A label: from the top of its box, wrapped in its width or cut with dots.
fn label<C: TrueColor>(canvas: &mut Canvas<'_, C>, l: &Lbl) {
    let wrap = if !l.wrap {
        Wrap::None
    } else if l.char_wrap {
        Wrap::Char
    } else {
        Wrap::Word
    };
    draw_text(
        canvas,
        rect(l.x, l.y, l.w, l.h),
        TextStyle {
            text: &l.text,
            size: l.size as i32,
            color: parse_color(&l.color),
            align: if l.center { Align::Center } else { Align::Left },
            valign: VAlign::Top,
            wrap,
            spacing: 0,
            alpha: percent(l.opacity),
        },
    );
}

/// A page: the rows in its window from the top of its box, one line of the font each, each
/// row whole (the model cut the lines to the width of the page); and where the page has rows
/// outside the window, a thumb at the right of the box for the part of the page that is on
/// the screen.
fn page<C: TrueColor>(canvas: &mut Canvas<'_, C>, p: &PageVm) {
    for (i, row) in p.visible().iter().enumerate() {
        draw_text(
            canvas,
            rect(p.x, p.y + i as i64 * p.line_h, p.w, p.line_h),
            TextStyle {
                text: &row.text,
                size: p.size as i32,
                color: parse_color(if row.warning { &p.warned } else { &p.color }),
                align: Align::Left,
                valign: VAlign::Top,
                wrap: Wrap::None,
                spacing: 0,
                alpha: u8::MAX,
            },
        );
    }
    let total = p.rows.len();
    if total <= p.shown || p.h <= 0 {
        return;
    }
    let height = p.h as i32;
    let thumb = (height as u64 * p.shown as u64 / total as u64) as i32;
    let thumb = thumb.max(THUMB_LEAST).min(height);
    let room = (height - thumb) as i64;
    let y = p.y + room * p.first as i64 / (total - p.shown) as i64;
    canvas.fill(
        Rectangle::new(
            Point::new((p.x + p.w + THUMB_GAP as i64) as i32, y as i32),
            Size::new(THUMB as u32, thumb.max(0) as u32),
        ),
        parse_color(&p.thumb).into(),
    );
}

/// A QR code: its card, then the dark modules, whole pixels each. Where the screen sets a
/// space around the modules ("Toggle transcribe", src/gui/screens/qralert.py:28-29: the
/// border of the code of the legacy grows to 3 px, and every module stands apart in a grid),
/// a module is drawn that much smaller on every side, at least one pixel.
fn code<C: TrueColor>(canvas: &mut Canvas<'_, C>, q: &QrVm) {
    panel(
        canvas,
        rect(q.x, q.y, q.w, q.h),
        q.radius as i32,
        parse_color(&q.card),
    );
    let dark: C = parse_color(&q.module).into();
    let zoom = q.zoom.max(0) as i32;
    let inset = q.spacing.min(i64::from(zoom / 2)) as i32;
    let drawn = (zoom - 2 * inset).max(1) as u32;
    for row in 0..q.n {
        for column in 0..q.n {
            if q.modules[row * q.n + column] {
                let x = q.mx as i32 + (column as i32 + q.quiet as i32) * zoom + inset;
                let y = q.my as i32 + (row as i32 + q.quiet as i32) * zoom + inset;
                canvas.fill(
                    Rectangle::new(Point::new(x, y), Size::new(drawn, drawn)),
                    dark,
                );
            }
        }
    }
}

/// An ON/OFF switch: its track, and the knob at the end the state puts it.
fn switch<C: TrueColor>(canvas: &mut Canvas<'_, C>, s: &SwVm) {
    let (w, h) = (s.w.max(0) as u32, s.h.max(0) as u32);
    let (x, y) = (s.x as i32, s.y as i32);
    let track = parse_color(if s.on { &s.track_on } else { &s.track });
    panel(
        canvas,
        Rectangle::new(Point::new(x, y), Size::new(w, h)),
        h as i32 / 2,
        track,
    );
    let knob_x = if s.on {
        x + w as i32 - h as i32 / 2
    } else {
        x + h as i32 / 2
    };
    // a circle as tall as the box would stand one row over its bottom edge (a circle of an
    // even diameter around a whole centre is one row taller than its diameter): the knob
    // keeps a row free at the top and at the bottom, and the switch draws in its box
    let _ = Circle::with_center(Point::new(knob_x, y + h as i32 / 2), h.saturating_sub(1))
        .into_styled(PrimitiveStyle::with_fill(parse_color(&s.knob).into()))
        .draw(canvas);
}

/// A text area: what was typed, one line in the middle of its box.
fn area<C: TrueColor>(canvas: &mut Canvas<'_, C>, t: &TaVm) {
    draw_text(
        canvas,
        rect(t.x, t.y, t.w, t.h),
        TextStyle {
            text: &t.text,
            size: t.size as i32,
            color: parse_color(&t.color),
            align: Align::Center,
            valign: VAlign::Middle,
            wrap: Wrap::None,
            spacing: t.spacing as i32,
            alpha: u8::MAX,
        },
    );
}

/// A key of a keypad: its box, and what it sends drawn in the middle.
fn key<C: TrueColor>(canvas: &mut Canvas<'_, C>, k: &KeyVm) {
    canvas.fill(rect(k.x, k.y, k.w, k.h), parse_color(&k.color).into());
    draw_text(
        canvas,
        rect(k.x, k.y, k.w, k.h),
        TextStyle {
            text: &k.text,
            size: k.size as i32,
            color: parse_color(&k.text_color),
            align: Align::Center,
            valign: VAlign::Middle,
            wrap: Wrap::None,
            spacing: 0,
            alpha: u8::MAX,
        },
    );
}

/// A spinner: a ring with a short segment, the 30 degrees above three o'clock.
fn spinner<C: TrueColor>(canvas: &mut Canvas<'_, C>, a: &ArcVm) {
    let (w, h) = (a.w.max(0) as i32, a.h.max(0) as i32);
    if w == 0 || h == 0 {
        return;
    }
    let scale = |v: i32| v * w.min(h) / SPINNER_BOX;
    let stroke = scale(a.width as i32).max(1);
    // A stroke lies centred on the outline of the circle.
    let radius = scale(SPINNER_RADIUS);
    let center = Point::new(a.x as i32 + w / 2, a.y as i32 + h / 2);
    let diameter = (radius * 2) as u32;
    let _ = Circle::with_center(center, diameter)
        .into_styled(PrimitiveStyle::with_stroke(
            parse_color(&a.track).into(),
            stroke as u32,
        ))
        .draw(canvas);
    // Angles grow clockwise on the screen, from three o'clock: the sweep ends at three o'clock.
    let _ = Arc::new(
        center - Point::new(radius, radius),
        diameter,
        Angle::from_degrees(-(SPINNER_SWEEP as f32)),
        Angle::from_degrees(SPINNER_SWEEP as f32),
    )
    .into_styled(PrimitiveStyle::with_stroke(
        parse_color(&a.color).into(),
        stroke as u32,
    ))
    .draw(canvas);
}

/// A message box: the screen darkened behind it, its panel, and its text.
fn message_box<C: TrueColor>(canvas: &mut Canvas<'_, C>, m: &MboxVm) {
    let whole = Rectangle::new(Point::zero(), canvas.size());
    canvas.blend(whole, Rgb888::BLACK, percent(m.overlay));
    panel(
        canvas,
        rect(m.x, m.y, m.w, m.h),
        m.radius as i32,
        parse_color(&m.panel),
    );
    draw_text(
        canvas,
        rect(
            m.x + MESSAGE_MARGIN as i64,
            m.y + MESSAGE_MARGIN as i64,
            m.w - 2 * MESSAGE_MARGIN as i64,
            m.h - 2 * MESSAGE_MARGIN as i64,
        ),
        TextStyle {
            text: &m.text,
            size: m.size as i32,
            color: parse_color(&m.color),
            align: Align::Left,
            valign: VAlign::Top,
            wrap: Wrap::Word,
            spacing: 0,
            alpha: u8::MAX,
        },
    );
}

/// A button: solid when it can be pressed, half transparent when it cannot. Under a hold
/// the words of a short tap stand in place of its text, and the bar of the hold lies along
/// its bottom.
fn button<C: TrueColor>(canvas: &mut Canvas<'_, C>, b: &BtnVm, hold: Option<HoldVm>) {
    let rect = rect(b.x, b.y, b.w, b.h);
    let color = parse_color(&b.color);
    if b.enabled {
        panel(canvas, rect, BUTTON_RADIUS, color);
    } else {
        panel(&mut canvas.tinted(color, 127), rect, BUTTON_RADIUS, color);
    }
    draw_text(
        canvas,
        rect,
        TextStyle {
            text: hold.and_then(|h| h.words).unwrap_or(&b.text),
            size: BUTTON_TEXT,
            color: parse_color(&b.text_color),
            align: Align::Center,
            valign: VAlign::Middle,
            wrap: Wrap::None,
            spacing: 0,
            alpha: if b.enabled { u8::MAX } else { 127 },
        },
    );
    if let Some(h) = hold {
        hold_bar(canvas, b, h.done);
    }
}

/// The box the bar of a hold on a button lies in: along the bottom of the button, clear of
/// its rounded corners and of its text.
fn hold_track(b: &BtnVm) -> Rectangle {
    rect(
        b.x + i64::from(HOLD_INSET),
        b.y + b.h - i64::from(HOLD_GAP + HOLD_BAR),
        b.w - 2 * i64::from(HOLD_INSET),
        i64::from(HOLD_BAR),
    )
}

/// The bar of a hold `done` of [`HELD`] on a button: its track in the colour of the button,
/// and the bar in the colour of the button's text, filling from the left.
fn hold_bar<C: TrueColor>(canvas: &mut Canvas<'_, C>, b: &BtnVm, done: u32) {
    let track = hold_track(b);
    canvas.fill(track, parse_color(&b.color).into());
    let filled = track.size.width * done.min(HELD) / HELD;
    canvas.fill(
        Rectangle::new(track.top_left, Size::new(filled, track.size.height)),
        parse_color(&b.text_color).into(),
    );
}

/// Hand a finished picture to the panel: every pixel, in the order the target takes them.
pub fn present<C: TrueColor, D>(canvas: &Canvas<'_, C>, target: &mut D) -> Result<(), D::Error>
where
    D: DrawTarget<Color = C>,
{
    target.fill_contiguous(&canvas.bounding_box(), canvas.as_pixels().iter().copied())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::string::String;
    use std::vec;
    use std::vec::Vec;

    #[test]
    fn a_colour_of_the_theme_is_read_and_nothing_else_is() {
        assert_eq!(parse_color("#192432"), Rgb888::new(0x19, 0x24, 0x32));
        assert_eq!(parse_color("#FFFFFF"), Rgb888::WHITE);
        for other in ["", "#19243", "#19G432", "192432", "#19243200", "# 19243"] {
            assert_eq!(parse_color(other), Rgb888::BLACK, "{other:?}");
        }
    }

    #[test]
    fn a_percent_is_an_alpha() {
        assert_eq!(
            (
                percent(0),
                percent(50),
                percent(100),
                percent(-1),
                percent(101)
            ),
            (0, 127, 255, 0, 255)
        );
    }

    #[test]
    fn an_arc_starts_at_three_o_clock_and_sweeps_clockwise() {
        // The convention the spinner relies on: embedded-graphics measures an angle from three
        // o'clock, growing clockwise as the screen shows it, downwards on the right.
        let mut pixels = vec![Rgb888::BLACK; 60 * 60];
        let mut canvas = Canvas::new(&mut pixels, Size::new(60, 60)).unwrap();
        let _ = Arc::new(
            Point::new(5, 5),
            50,
            Angle::from_degrees(0.0),
            Angle::from_degrees(30.0),
        )
        .into_styled(PrimitiveStyle::with_stroke(Rgb888::WHITE, 3))
        .draw(&mut canvas);
        let probe = |up: bool| Point::new(30 + 22, 30 + if up { -6 } else { 6 });
        assert_eq!(
            canvas.pixel(probe(false)),
            Some(Rgb888::WHITE),
            "15 degrees below three o'clock"
        );
        assert_eq!(
            canvas.pixel(probe(true)),
            Some(Rgb888::BLACK),
            "15 degrees above three o'clock"
        );
    }

    /// The Confirm button of the confirmation of a transaction, as the spec lays it out.
    fn confirm() -> BtnVm {
        BtnVm {
            x: 250,
            y: 700,
            w: 210,
            h: 70,
            text: String::from("Confirm"),
            color: String::from("#1F2530"),
            text_color: String::from("#FFFFFF"),
            enabled: true,
        }
    }

    /// A screen of a bare background with the Confirm button on it, under a hold `done` of
    /// [`HELD`] that says `words` or not.
    fn screen_with(hold: Option<(u32, Option<&'static str>)>) -> ScreenWidgets {
        ScreenWidgets {
            template: String::new(),
            labels: vec![],
            buttons: vec![confirm()],
            switches: vec![],
            areas: vec![],
            keys: vec![],
            qrs: vec![],
            arcs: vec![],
            mboxes: vec![],
            pages: vec![],
            background: String::from("#192432"),
            topbar: String::from("#197911"),
            hold: hold.map(|(done, words)| HoldVm {
                button: 0,
                done,
                words,
            }),
        }
    }

    fn size() -> Size {
        Size::new(480, 800)
    }

    fn pixels(vm: &ScreenWidgets) -> Vec<Rgb888> {
        let mut pixels = vec![Rgb888::MAGENTA; (480 * 800) as usize];
        draw(&mut Canvas::new(&mut pixels, size()).unwrap(), vm);
        pixels
    }

    /// The pixels that differ between two pictures, as `(x, y)`.
    fn changed(a: &[Rgb888], b: &[Rgb888]) -> Vec<(usize, usize)> {
        a.iter()
            .zip(b)
            .enumerate()
            .filter_map(|(i, (a, b))| (a != b).then_some((i % 480, i / 480)))
            .collect()
    }

    /// The track of the bar of a hold on the Confirm button: 190 px wide and 6 tall, 6 px
    /// above the bottom of the button.
    fn in_the_track(p: (usize, usize)) -> bool {
        (260..450).contains(&p.0) && (758..764).contains(&p.1)
    }

    #[test]
    fn a_hold_draws_a_bar_along_the_bottom_of_its_button_in_the_colour_of_its_text() {
        let plain = pixels(&screen_with(None));
        let half = pixels(&screen_with(Some((500, None))));
        // only the track of the bar changed: the text and all around it are as they were
        let differ = changed(&plain, &half);
        assert!(!differ.is_empty());
        assert!(differ.iter().all(|p| in_the_track(*p)));
        // half of it is filled from the left, in the colour of the text; the rest of the
        // track is the colour of the button
        let button = Rgb888::new(0x1F, 0x25, 0x30);
        assert_eq!(half[760 * 480 + 300], Rgb888::WHITE, "inside the bar");
        assert_eq!(
            half[760 * 480 + 354],
            Rgb888::WHITE,
            "the bar is 95 px wide"
        );
        assert_eq!(half[760 * 480 + 355], button);
        assert_eq!(half[760 * 480 + 440], button);
        // the whole hold fills the track, and an empty one draws nothing
        let whole = pixels(&screen_with(Some((HELD, None))));
        assert!(changed(&plain, &whole).iter().all(|p| in_the_track(*p)));
        assert_eq!(changed(&whole, &half).len(), 95 * 6);
        assert_eq!(
            changed(&plain, &pixels(&screen_with(Some((0, None))))),
            Vec::<(usize, usize)>::new()
        );
        // and the bar grows past nothing: more than the whole is the whole
        assert_eq!(
            changed(&whole, &pixels(&screen_with(Some((HELD + 7, None))))),
            Vec::<(usize, usize)>::new()
        );
    }

    #[test]
    fn the_bar_alone_is_what_the_whole_draw_makes_of_it_and_only_it_is_handed_over() {
        let whole = pixels(&screen_with(Some((500, None))));
        // the bar drawn again alone, on a picture drawn without it
        let mut pixels = pixels(&screen_with(None));
        let mut canvas = Canvas::new(&mut pixels, size()).unwrap();
        let part = bar(&mut canvas, &screen_with(Some((500, None))), 0).expect("the bar");
        assert_eq!(
            part,
            Rectangle::new(Point::new(260, 758), Size::new(190, 6))
        );
        assert_eq!(
            canvas.as_pixels(),
            whole,
            "the bar alone makes the picture whole"
        );
        // and only that part is handed to a panel
        let mut panel_pixels = vec![Rgb888::MAGENTA; (480 * 800) as usize];
        let mut panel = Canvas::new(&mut panel_pixels, size()).unwrap();
        present_part(&canvas, part, &mut panel).unwrap();
        let handed = changed(&panel_pixels, &whole);
        assert_eq!(handed.len(), (480 * 800 - 190 * 6) as usize);
        assert!(handed.iter().all(|p| !in_the_track(*p)));
        assert_eq!(panel_pixels[760 * 480 + 300], Rgb888::WHITE);
        assert_eq!(
            panel_pixels[10 * 480 + 10],
            Rgb888::MAGENTA,
            "outside the part"
        );
    }

    #[test]
    fn there_is_no_bar_to_hand_over_where_the_screen_holds_none() {
        let mut pixels = vec![Rgb888::BLACK; (480 * 800) as usize];
        let mut canvas = Canvas::new(&mut pixels, size()).unwrap();
        assert!(bar(&mut canvas, &screen_with(None), 0).is_none());
        // a hold on another button
        let other = ScreenWidgets {
            hold: Some(HoldVm {
                button: 1,
                done: 500,
                words: None,
            }),
            ..screen_with(None)
        };
        assert!(bar(&mut canvas, &other, 0).is_none());
        // a button that cannot be pressed
        let mut disabled = screen_with(Some((500, None)));
        disabled.buttons[0].enabled = false;
        assert!(bar(&mut canvas, &disabled, 0).is_none());
        // a part off the canvas hands nothing over
        let mut panel_pixels = vec![Rgb888::MAGENTA; 4];
        let mut panel = Canvas::new(&mut panel_pixels, Size::new(2, 2)).unwrap();
        present_part(
            &canvas,
            Rectangle::new(Point::new(600, 900), Size::new(3, 3)),
            &mut panel,
        )
        .unwrap();
        assert_eq!(panel_pixels, vec![Rgb888::MAGENTA; 4]);
    }

    #[test]
    fn the_words_of_a_short_tap_stand_in_place_of_the_text_of_the_button() {
        let plain = pixels(&screen_with(None));
        let words = pixels(&screen_with(Some((0, Some("hold to confirm")))));
        let differ = changed(&plain, &words);
        assert!(!differ.is_empty(), "the words are drawn");
        // within the button, and clear of the bar along its bottom
        assert!(differ
            .iter()
            .all(|&(x, y)| (250..460).contains(&x) && (700..758).contains(&y)));
        let xs = differ.iter().map(|&(x, _)| x).collect::<Vec<_>>();
        let (lo, hi) = (*xs.iter().min().unwrap(), *xs.iter().max().unwrap());
        assert!(
            lo >= 260 && hi <= 449,
            "the words stand clear of the sides of the button: {lo}..{hi}"
        );
    }
}
