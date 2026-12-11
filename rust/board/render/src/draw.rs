//! The screen: one function for the whole view model, following `rust/sim/ui/app.slint`.

use embedded_graphics::geometry::{Angle, Dimensions, Point, Size};
use embedded_graphics::pixelcolor::{Rgb888, RgbColor};
use embedded_graphics::prelude::{DrawTarget, Drawable, Primitive};
use embedded_graphics::primitives::{
    Arc, Circle, CornerRadii, PrimitiveStyle, Rectangle, RoundedRectangle,
};
use specte_model::{ArcVm, BtnVm, KeyVm, Lbl, MboxVm, PageVm, QrVm, ScreenWidgets, SwVm, TaVm};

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

/// The colour of a `#RRGGBB` of the theme; black when the text is not one, as in the simulator.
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
    for b in &vm.buttons {
        button(canvas, b);
    }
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
    let thumb = (height as u64 * p.shown as u64 / total as u64 as u64) as i32;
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
    // A stroke lies centred on the outline of the circle, as the ring's line does in Slint.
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

/// A button: solid when it can be pressed, half transparent when it cannot.
fn button<C: TrueColor>(canvas: &mut Canvas<'_, C>, b: &BtnVm) {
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
            text: &b.text,
            size: BUTTON_TEXT,
            color: parse_color(&b.text_color),
            align: Align::Center,
            valign: VAlign::Middle,
            wrap: Wrap::None,
            spacing: 0,
            alpha: if b.enabled { u8::MAX } else { 127 },
        },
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
    use std::vec;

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
}
