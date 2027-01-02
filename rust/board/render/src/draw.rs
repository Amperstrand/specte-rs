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
/// The blocks of a hold on a button: how many, how wide, how tall, and the gap between two.
/// They lie across the top of the screen, under the bar of the network ([`TOP_BAR`]), where no
/// finger on the button hides them: the pad of a finger is about as wide as the button is tall
/// (70 px on a panel of 0.13 mm a pixel), so anything drawn inside the button is under the
/// finger for as long as it holds. Ten blocks that light one by one, bright on the background
/// and at least 12 px on a side, are what the camera of the bench can count: it is tilted and
/// soft, the face of a button comes out half way to white in its photos, and the wrap over the
/// panel throws highlights, so it loses a thin line and a shade on a shade.
pub const HOLD_BLOCKS: u32 = 10;
pub const HOLD_BLOCK: u32 = 40;
pub const HOLD_LINE: u32 = 12;
const HOLD_GAP: u32 = 8;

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
/// A hold on a button ([`ScreenWidgets::hold`]) is drawn in two places: the words of a short
/// tap in place of its button's text, and the blocks of the hold across the top of the
/// screen.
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
    if let Some(h) = vm.hold {
        if let Some(b) = vm.buttons.get(h.button).filter(|b| b.enabled) {
            let width = canvas.size().width;
            hold_line(canvas, width, b, h.done);
        }
    }
}

/// The blocks of a hold on a button, as [`draw`] draws them for the `at`-th button of the
/// screen: drawn again alone, and the part of the canvas they lie in, for a device to hand to
/// the panel ([`present_part`]) when the hold moved on and nothing else on the screen did.
/// The blocks lie under the bar of the network, across the width of the screen, where every
/// screen leaves its background, so the pixels around them are as a whole draw leaves them.
/// `None` where the screen holds no hold on that button, no block is lit, or the button
/// cannot be pressed: a whole draw draws none there either.
pub fn bar<C: TrueColor>(
    canvas: &mut Canvas<'_, C>,
    vm: &ScreenWidgets,
    at: usize,
) -> Option<Rectangle> {
    let hold = vm.hold.filter(|h| h.button == at)?;
    let b = vm.buttons.get(at).filter(|b| b.enabled)?;
    let width = canvas.size().width;
    hold_line(canvas, width, b, hold.done)?;
    canvas.part(hold_track(width))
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
    let rect = rect(k.x, k.y, k.w, k.h);
    let color = parse_color(&k.color);
    // a key the screen shows inactive (lv.btnm CTRL.INACTIVE) draws faded, as a button that
    // cannot be pressed does; it still takes the tap that lands on it (`specte_device::Session::tap`)
    if k.enabled {
        canvas.fill(rect, color.into());
    } else {
        panel(&mut canvas.tinted(color, 127), rect, 0, color);
    }
    draw_text(
        canvas,
        rect,
        TextStyle {
            text: &k.text,
            size: k.size as i32,
            color: parse_color(&k.text_color),
            align: Align::Center,
            valign: VAlign::Middle,
            wrap: Wrap::None,
            spacing: 0,
            alpha: if k.enabled { u8::MAX } else { 127 },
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
/// the words of a short tap stand in place of its text; the blocks of the hold are not
/// drawn here, but across the top of the screen ([`hold_line`]).
/// The size of a button's text: the theme's ([`BUTTON_TEXT`]) for the buttons the theme
/// lays out (70 px high on the Specter panel), and for a lower button a size that fits its
/// height: seven sixteenths of it, so a button of 32 px (the SeedSigner screens) reads at 14.
/// A button of 70 px or more keeps the theme's size.
pub(crate) fn button_text_size(height: i64) -> i32 {
    BUTTON_TEXT.min((height.max(1) * 7 / 16) as i32)
}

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
            size: button_text_size(b.h),
            color: parse_color(&b.text_color),
            align: Align::Center,
            valign: VAlign::Middle,
            wrap: Wrap::None,
            spacing: 0,
            alpha: if b.enabled { u8::MAX } else { 127 },
        },
    );
}

/// The box the blocks of a hold lie in, on a screen `width` pixels wide: across the whole
/// width, right under the bar of the network ([`TOP_BAR`]).
fn hold_track(width: u32) -> Rectangle {
    rect(
        0,
        i64::from(TOP_BAR),
        i64::from(width),
        i64::from(HOLD_LINE),
    )
}

/// How many of the [`HOLD_BLOCKS`] blocks of a hold are lit at `done` of [`HELD`]: the first
/// lights as the hold begins, the last a tenth before the whole.
pub fn hold_lit(done: u32) -> u32 {
    let tenths = HELD / HOLD_BLOCKS;
    done.min(HELD).div_ceil(tenths)
}

/// The `at`-th of the [`HOLD_BLOCKS`] blocks of a hold, on a screen `width` pixels wide: the
/// blocks are spread over the width with a gap between two and half of it at each end. On a
/// screen with no spare room they start at its edge, and what runs past the other is cut.
fn hold_block(width: u32, at: u32) -> Rectangle {
    let width = width.max(HOLD_BLOCKS * HOLD_BLOCK);
    let spare = width - HOLD_BLOCKS * HOLD_BLOCK;
    let gap = (spare / (HOLD_BLOCKS * 2 - 1)).max(HOLD_GAP);
    let side = spare.saturating_sub(gap * (HOLD_BLOCKS - 1)) / 2;
    let x = side + at * (HOLD_BLOCK + gap);
    rect(
        i64::from(x),
        i64::from(TOP_BAR),
        i64::from(HOLD_BLOCK),
        i64::from(HOLD_LINE),
    )
}

/// The blocks of a hold `done` of [`HELD`] on a button, on a screen `width` pixels wide: as
/// many as [`hold_lit`] says, from the left, in the colour of the button's text, and nothing
/// where a block is not lit. Nothing before the hold begins, and nothing to draw ([`None`])
/// where the blocks would lie off the canvas.
fn hold_line<C: TrueColor>(
    canvas: &mut Canvas<'_, C>,
    width: u32,
    b: &BtnVm,
    done: u32,
) -> Option<()> {
    if hold_lit(done) == 0 {
        return None;
    }
    canvas.part(hold_track(width))?;
    for at in 0..hold_lit(done) {
        canvas.fill(hold_block(width, at), parse_color(&b.text_color).into());
    }
    Some(())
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
    fn the_blocks_are_spread_over_the_width_with_a_gap_between_two() {
        let first = hold_block(480, 0);
        let last = hold_block(480, HOLD_BLOCKS - 1);
        assert_eq!(
            (first.top_left.x, first.size.width),
            (4, HOLD_BLOCK),
            "the first block, with half a gap at the left"
        );
        assert_eq!(
            (last.top_left.x, last.size.width),
            (436, HOLD_BLOCK),
            "the last block, with half a gap at the right"
        );
        assert_eq!(
            hold_block(480, 1).top_left.x - first.top_left.x,
            i32::try_from(HOLD_BLOCK + HOLD_GAP).unwrap(),
            "the gap between two"
        );
        assert_eq!(first.size.height, HOLD_LINE);
        // on the panel the blocks span 4..476 of its 480: clear of both edges
        assert_eq!(last.top_left.x + last.size.width as i32, 476);
        // a screen narrower than its blocks, with no spare room for a gap at the ends, is
        // laid out from its edge: what runs past the other edge is cut there, as every fill is
        assert_eq!(hold_block(300, 0).top_left.x, 0);
        assert_eq!(hold_block(300, 9).top_left.x, 432);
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

    /// Where the blocks of a hold lie: across the width of the screen, 12 px tall, right
    /// under the 5 px of the bar of the network. Nowhere near the button, so that a finger
    /// holding it cannot hide them.
    fn on_the_line(p: (usize, usize)) -> bool {
        (0..480).contains(&p.0) && (5..17).contains(&p.1)
    }

    /// Whether `(x, y)` is inside the `at`-th of the ten blocks, 40 px wide and 8 apart.
    fn in_block(at: usize, p: (usize, usize)) -> bool {
        (4 + at * 48..44 + at * 48).contains(&p.0) && (5..17).contains(&p.1)
    }

    #[test]
    fn a_hold_lights_its_blocks_across_the_top_of_the_screen_in_the_colour_of_its_button_s_text() {
        let plain = pixels(&screen_with(None));
        let half = pixels(&screen_with(Some((500, None))));
        // only the blocks changed: the button, its text and all around are as they were
        let differ = changed(&plain, &half);
        assert!(!differ.is_empty());
        assert!(differ.iter().all(|p| on_the_line(*p)));
        // five of the ten are lit, from the left, in the colour of the button's text; the
        // rest is the background, as it was
        for at in 0..10 {
            let lit = at < 5;
            assert_eq!(
                half[10 * 480 + 24 + at * 48] != plain[10 * 480 + 24 + at * 48],
                lit
            );
            assert_eq!(
                half[10 * 480 + 24 + at * 48] == Rgb888::WHITE,
                lit,
                "block {at}"
            );
        }
        assert!(differ.iter().all(|p| (0..5).any(|at| in_block(at, *p))));
        assert_eq!(differ.len(), 5 * 40 * 12);
        // the rows above and below the blocks are as they were
        for (y, what) in [
            (4usize, "the last row of the bar of the network"),
            (17, "below"),
        ] {
            assert_eq!(half[y * 480 + 100], plain[y * 480 + 100], "{what}");
        }
        // no pixel of the button changed
        assert!(differ.iter().all(|&(_, y)| y < 17));
        // a tenth more lights one block more; the whole hold lights the tenth
        assert_eq!(
            changed(&half, &pixels(&screen_with(Some((501, None))))).len(),
            40 * 12
        );
        let whole = pixels(&screen_with(Some((HELD, None))));
        assert!(changed(&plain, &whole).iter().all(|p| on_the_line(*p)));
        assert!(changed(&plain, &whole)
            .iter()
            .all(|p| (0..10).any(|at| in_block(at, *p))));
        assert_eq!(changed(&whole, &half).len(), 5 * 40 * 12);
        // an empty hold draws nothing, and more than the whole is the whole
        assert_eq!(
            changed(&plain, &pixels(&screen_with(Some((0, None))))),
            Vec::<(usize, usize)>::new()
        );
        assert_eq!(
            changed(&whole, &pixels(&screen_with(Some((HELD + 7, None))))),
            Vec::<(usize, usize)>::new()
        );
    }

    #[test]
    fn as_many_blocks_are_lit_as_the_hold_is_far_in_tenths() {
        assert_eq!((hold_lit(0), hold_lit(1), hold_lit(100)), (0, 1, 1));
        assert_eq!((hold_lit(101), hold_lit(500), hold_lit(900)), (2, 5, 9));
        assert_eq!(
            (hold_lit(901), hold_lit(HELD), hold_lit(HELD + 7)),
            (10, 10, 10)
        );
    }

    #[test]
    fn the_blocks_alone_are_what_the_whole_draw_makes_of_them_and_only_they_are_handed_over() {
        let whole = pixels(&screen_with(Some((500, None))));
        // the blocks drawn again alone, on a picture drawn without them
        let mut pixels = pixels(&screen_with(None));
        let mut canvas = Canvas::new(&mut pixels, size()).unwrap();
        let part = bar(&mut canvas, &screen_with(Some((500, None))), 0).expect("the blocks");
        assert_eq!(part, Rectangle::new(Point::new(0, 5), Size::new(480, 12)));
        assert_eq!(
            canvas.as_pixels(),
            whole,
            "the blocks alone make the picture whole"
        );
        // and only that part is handed to a panel
        let mut panel_pixels = vec![Rgb888::MAGENTA; (480 * 800) as usize];
        let mut panel = Canvas::new(&mut panel_pixels, size()).unwrap();
        present_part(&canvas, part, &mut panel).unwrap();
        let handed = changed(&panel_pixels, &whole);
        assert_eq!(handed.len(), (480 * 800 - 480 * 12) as usize);
        assert!(handed.iter().all(|p| !on_the_line(*p)));
        assert_eq!(panel_pixels[10 * 480 + 100], Rgb888::WHITE);
        assert_eq!(
            panel_pixels[10 * 480 + 300],
            Rgb888::new(0x19, 0x24, 0x32),
            "a block that is not lit is the background"
        );
        assert_eq!(
            panel_pixels[760 * 480 + 300],
            Rgb888::MAGENTA,
            "the button is not handed over"
        );
    }

    #[test]
    fn a_key_the_screen_shows_inactive_draws_faded_and_nowhere_else() {
        // the Next word of the recovery keyboard, in its row of suggestions' shape
        let key = |enabled| KeyVm {
            x: 0,
            y: 480,
            w: 96,
            h: 50,
            key: String::from("Next word"),
            text: String::from("Next word"),
            size: 22,
            color: String::from("#191919"),
            text_color: String::from("#ffffff"),
            enabled,
        };
        let mut on = screen_with(None);
        on.keys = vec![key(true)];
        let mut off = screen_with(None);
        off.keys = vec![key(false)];
        let differ = changed(&pixels(&on), &pixels(&off));
        assert!(
            !differ.is_empty(),
            "an inactive key is drawn otherwise than an active one"
        );
        assert!(
            differ
                .iter()
                .all(|&(x, y)| (0..96).contains(&x) && (480..530).contains(&y)),
            "and nowhere but on the key: {:?}",
            &differ[..differ.len().min(8)]
        );
    }

    #[test]
    fn there_are_no_blocks_to_hand_over_where_the_screen_holds_none() {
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
        // a hold that has not begun to fill
        assert!(bar(&mut canvas, &screen_with(Some((0, None))), 0).is_none());
        // a screen too small to hold the blocks
        let mut tiny = vec![Rgb888::BLACK; 4];
        let mut tiny = Canvas::new(&mut tiny, Size::new(2, 2)).unwrap();
        assert!(bar(&mut tiny, &screen_with(Some((500, None))), 0).is_none());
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
        // within the button, and nowhere else: the blocks of a hold are not drawn for
        // words alone
        assert!(differ
            .iter()
            .all(|&(x, y)| (250..460).contains(&x) && (700..770).contains(&y)));
        let xs = differ.iter().map(|&(x, _)| x).collect::<Vec<_>>();
        let (lo, hi) = (*xs.iter().min().unwrap(), *xs.iter().max().unwrap());
        assert!(
            lo >= 260 && hi <= 449,
            "the words stand clear of the sides of the button: {lo}..{hi}"
        );
    }
}
