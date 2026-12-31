//! Text in its box: a label fills its box from the top, wrapping in the width of the box or,
//! when it does not wrap, cut with three dots; a key, a button or a text area holds one line in
//! its middle.

use embedded_graphics::geometry::{Point, Size};
use embedded_graphics::mono_font::ascii::{
    FONT_10X20, FONT_4X6, FONT_5X7, FONT_5X8, FONT_6X10, FONT_6X12, FONT_6X9, FONT_7X13, FONT_7X14,
    FONT_9X15, FONT_9X18,
};
use embedded_graphics::mono_font::{MonoFont, MonoTextStyle};
use embedded_graphics::pixelcolor::Rgb888;
use embedded_graphics::prelude::{DrawTarget, Drawable, Primitive};
use embedded_graphics::primitives::{Circle, Line, PrimitiveStyle, Rectangle};
use embedded_graphics::text::{renderer::TextRenderer, Baseline, Text};

use crate::canvas::{Canvas, TrueColor};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Align {
    Left,
    Center,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum VAlign {
    Top,
    Middle,
}

/// Whether a text breaks into lines: at spaces, anywhere, or never.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Wrap {
    None,
    Word,
    Char,
}

/// A text and how it sits in its box.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct TextStyle<'t> {
    pub text: &'t str,
    /// The font size of the theme, in pixels.
    pub size: i32,
    pub color: Rgb888,
    pub align: Align,
    pub valign: VAlign,
    pub wrap: Wrap,
    /// Pixels added between characters.
    pub spacing: i32,
    /// 0..=255; 255 draws the text solid.
    pub alpha: u8,
}

/// The built-in font for a font size of the theme: the tallest whose glyphs are not taller
/// than the size. Above the tallest one (20 px) that one stands in.
pub fn font_for(size: i32) -> &'static MonoFont<'static> {
    match size {
        ..=6 => &FONT_4X6,
        7 => &FONT_5X7,
        8 => &FONT_5X8,
        9 => &FONT_6X9,
        10 => &FONT_6X10,
        11..=12 => &FONT_6X12,
        13 => &FONT_7X13,
        14 => &FONT_7X14,
        15..=17 => &FONT_9X15,
        18..=19 => &FONT_9X18,
        _ => &FONT_10X20,
    }
}

/// From the top of one line to the top of the next, for a font size of the theme: the line
/// heights of the theme are about nine eighths of the size (16 px: 18, 22 px: 24, 28 px: 31).
pub fn line_height(size: i32) -> i32 {
    size.max(1) * 9 / 8
}

/// What stands in for a character the bitmap fonts do not have.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Shape {
    Dot,
    Check,
    Cross,
    Left,
    Right,
    Up,
    Down,
    /// the power button (U+23FB): a ring open at the top, with a bar in the opening
    Power,
    Missing,
}

fn shape_of(c: char) -> Shape {
    match c {
        '\u{25CF}' | '\u{2022}' | '\u{25AA}' => Shape::Dot,
        '\u{2713}' | '\u{2714}' => Shape::Check,
        '\u{2715}' | '\u{2716}' | '\u{00D7}' => Shape::Cross,
        '\u{2190}' | '\u{2039}' => Shape::Left,
        '\u{2192}' | '\u{203A}' => Shape::Right,
        '\u{2191}' => Shape::Up,
        '\u{2193}' => Shape::Down,
        '\u{23FB}' => Shape::Power,
        _ => Shape::Missing,
    }
}

/// The width of the stand-in for a character, in pixels: a share of the font size of the theme.
fn shape_width(shape: Shape, size: i32, font: &MonoFont<'static>) -> i32 {
    match shape {
        Shape::Dot => size * 7 / 10,
        Shape::Missing => font.character_size.width as i32,
        _ => size * 6 / 10,
    }
}

fn advance(c: char, font: &MonoFont<'static>, size: i32, spacing: i32) -> i32 {
    let width = match c {
        c if c.is_ascii() => font.character_size.width as i32 + font.character_spacing as i32,
        c => shape_width(shape_of(c), size, font),
    };
    width + spacing
}

/// Draw the text of `style` inside `area`.
pub fn draw_text<C: TrueColor>(canvas: &mut Canvas<'_, C>, area: Rectangle, style: TextStyle<'_>) {
    if style.alpha == u8::MAX {
        paint(canvas, area, &style);
    } else {
        paint(&mut canvas.tinted(style.color, style.alpha), area, &style);
    }
}

fn paint<D: DrawTarget>(target: &mut D, area: Rectangle, style: &TextStyle<'_>)
where
    D::Color: TrueColor,
{
    let size = style.size.max(1);
    let step = line_height(size);
    let width = area.size.width as i32;
    let count = Lines::new(style.text, style, width).count() as i32;
    let mut top = match style.valign {
        VAlign::Top => area.top_left.y,
        VAlign::Middle => area.top_left.y + (area.size.height as i32 - count * step) / 2,
    };
    let mut lines = Lines::new(style.text, style, width);
    while let Some(line) = lines.next() {
        let dots = style.wrap == Wrap::None && lines.width_of(line) > width;
        let (line, w) = if dots {
            let cut = &line[..lines.elide(line)];
            let between = if cut.is_empty() { 0 } else { lines.spacing };
            (cut, lines.width_of(cut) + between + lines.width_of("..."))
        } else {
            (line, lines.width_of(line))
        };
        let x = match style.align {
            Align::Left => area.top_left.x,
            Align::Center => area.top_left.x + (width - w) / 2,
        };
        // The glyphs of the font are centred in the line box of the theme's size.
        let glyph_top = top + (size - lines.font.character_size.height as i32) / 2;
        paint_line(target, line, x, top, glyph_top, style, lines.font);
        if dots {
            paint_line(
                target,
                "...",
                x + w - lines.width_of("..."),
                top,
                glyph_top,
                style,
                lines.font,
            );
        }
        top += step;
    }
}

fn paint_line<D: DrawTarget>(
    target: &mut D,
    line: &str,
    mut x: i32,
    line_top: i32,
    glyph_top: i32,
    style: &TextStyle<'_>,
    font: &MonoFont<'static>,
) where
    D::Color: TrueColor,
{
    let color: D::Color = style.color.into();
    let mut chars = line.char_indices().peekable();
    while let Some((i, c)) = chars.next() {
        if !c.is_ascii() {
            x += paint_shape(c, x, line_top, style, font, target);
        } else if style.spacing == 0 {
            // What the font has is drawn in one go when no space is added between the characters.
            let mut end = i + c.len_utf8();
            while let Some(&(j, next)) = chars.peek() {
                if !next.is_ascii() {
                    break;
                }
                end = j + next.len_utf8();
                chars.next();
            }
            let run = &line[i..end];
            let _ = Text::with_baseline(
                run,
                Point::new(x, glyph_top),
                MonoTextStyle::new(font, color),
                Baseline::Top,
            )
            .draw(target);
            x += run.chars().count() as i32
                * (font.character_size.width + font.character_spacing) as i32;
        } else {
            let mut buf = [0u8; 4];
            let _ = MonoTextStyle::new(font, color).draw_string(
                c.encode_utf8(&mut buf),
                Point::new(x, glyph_top),
                Baseline::Top,
                target,
            );
            x += advance(c, font, style.size, style.spacing);
        }
    }
}

/// The twenty-five vertices of the ring of the Power stand-in ([`Shape::Power`]), in hundredths
/// of the line box's font size and the stand-in's width: the polygon of twenty-four sides of
/// centre (50, 54) and radius 36, open from 60 to 120 degrees (the top), as the host's `f32`
/// gave them once (`(cx + r * angle.cos()) as i32`, from 120 degrees by 300/24). A table, not
/// the arithmetic at draw time: `f32::cos` and `f32::sin` are inherent on the host and come
/// from `micromath` on the board, so the firmware did not build with the arithmetic here; and
/// a table draws on the board the pixels the host draws.
const POWER_RING: [(i32, i32); 25] = [
    (31, 22),
    (25, 27),
    (20, 33),
    (16, 40),
    (14, 47),
    (14, 55),
    (15, 63),
    (18, 70),
    (22, 77),
    (28, 82),
    (34, 86),
    (42, 89),
    (50, 90),
    (57, 89),
    (65, 86),
    (71, 82),
    (77, 77),
    (81, 70),
    (84, 63),
    (85, 55),
    (85, 47),
    (83, 40),
    (79, 33),
    (74, 27),
    (67, 22),
];

/// Draw the stand-in for `c` in the line box of the theme's font size that starts at `line_top`
/// at `x`; how far the line moves on.
fn paint_shape<D: DrawTarget>(
    c: char,
    x: i32,
    line_top: i32,
    style: &TextStyle<'_>,
    font: &MonoFont<'static>,
    target: &mut D,
) -> i32
where
    D::Color: TrueColor,
{
    let size = style.size.max(1);
    let shape = shape_of(c);
    let width = shape_width(shape, size, font).max(1);
    let stroke = (size / 11).max(1) as u32;
    let color: D::Color = style.color.into();
    let stroke = PrimitiveStyle::with_stroke(color, stroke);
    let mut line = |from: Point, to: Point| {
        let _ = Line::new(from, to).into_styled(stroke).draw(target);
    };
    // Points of the shapes, in hundredths of the line box's font size and the stand-in's width.
    let at_ = |hx: i32, hy: i32| Point::new(x + width * hx / 100, line_top + size * hy / 100);
    match shape {
        Shape::Dot => {
            let _ =
                Circle::with_center(Point::new(x + width / 2, line_top + size / 2), width as u32)
                    .into_styled(PrimitiveStyle::with_fill(color))
                    .draw(target);
        }
        Shape::Check => {
            line(at_(6, 54), at_(36, 84));
            line(at_(36, 84), at_(96, 14));
        }
        Shape::Cross => {
            line(at_(12, 14), at_(88, 86));
            line(at_(88, 14), at_(12, 86));
        }
        Shape::Left => {
            line(at_(92, 50), at_(10, 50));
            line(at_(46, 14), at_(10, 50));
            line(at_(46, 86), at_(10, 50));
        }
        Shape::Right => {
            line(at_(8, 50), at_(90, 50));
            line(at_(54, 14), at_(90, 50));
            line(at_(54, 86), at_(90, 50));
        }
        Shape::Up => {
            line(at_(50, 92), at_(50, 10));
            line(at_(14, 46), at_(50, 10));
            line(at_(86, 46), at_(50, 10));
        }
        Shape::Down => {
            line(at_(50, 8), at_(50, 90));
            line(at_(14, 54), at_(50, 90));
            line(at_(86, 54), at_(50, 90));
        }
        Shape::Power => {
            // the ring ([`POWER_RING`]), side by side, and the bar standing in its opening
            for pair in POWER_RING.windows(2) {
                line(at_(pair[0].0, pair[0].1), at_(pair[1].0, pair[1].1));
            }
            line(at_(50, 6), at_(50, 46));
        }
        Shape::Missing => {
            let _ = Rectangle::new(
                at_(0, 20),
                Size::new(width as u32, (size * 3 / 5).max(1) as u32),
            )
            .into_styled(PrimitiveStyle::with_stroke(color, 1))
            .draw(target);
        }
    }
    width + style.spacing
}

/// The lines of a text inside a width, one after the other.
#[derive(Clone, Copy)]
struct Lines<'t> {
    /// What is not laid out yet: the rest of the paragraph being broken, or the next paragraph.
    rest: &'t str,
    /// The paragraphs after the one being broken.
    after: &'t str,
    font: &'static MonoFont<'static>,
    size: i32,
    spacing: i32,
    wrap: Wrap,
    width: i32,
}

impl<'t> Lines<'t> {
    fn new(text: &'t str, style: &TextStyle<'_>, width: i32) -> Self {
        let size = style.size.max(1);
        Self {
            rest: text,
            after: "",
            font: font_for(size),
            size,
            spacing: style.spacing,
            wrap: style.wrap,
            width: width.max(0),
        }
    }

    /// The width of a line as it is drawn: the letter space stands between characters, not
    /// after the last one (lvgl's `lv_txt_get_width` trims it, "important if the text is center
    /// aligned").
    fn width_of(&self, text: &str) -> i32 {
        let w: i32 = text
            .chars()
            .map(|c| advance(c, self.font, self.size, self.spacing))
            .sum();
        if text.is_empty() {
            0
        } else {
            w - self.spacing
        }
    }

    /// Where the text stops fitting: the end of the last character that fits, or the end of
    /// the first character when even that one is too wide, so that a line is never stuck.
    fn fit(&self, text: &str) -> usize {
        let mut w = 0;
        for (i, c) in text.char_indices() {
            w += advance(c, self.font, self.size, self.spacing);
            if self.width_of_up_to(w) > self.width {
                return if i == 0 { c.len_utf8() } else { i };
            }
        }
        text.len()
    }

    /// The width of what is drawn when the advances so far add up to `w`.
    fn width_of_up_to(&self, w: i32) -> i32 {
        if w == 0 {
            0
        } else {
            w - self.spacing
        }
    }

    /// Where to cut a line that is too wide, so that three dots still fit after it.
    fn elide(&self, line: &str) -> usize {
        let dots = self.width_of("...");
        let mut w = 0;
        for (i, c) in line.char_indices() {
            w += advance(c, self.font, self.size, self.spacing);
            if w + dots > self.width {
                return i;
            }
        }
        line.len()
    }
}

impl<'t> Iterator for Lines<'t> {
    type Item = &'t str;

    fn next(&mut self) -> Option<&'t str> {
        if self.rest.is_empty() {
            return None;
        }
        // The text up to an explicit line break is laid out on its own.
        let (paragraph, after) = match self.rest.find('\n') {
            Some(n) => (&self.rest[..n], &self.rest[n + 1..]),
            None => (self.rest, self.after),
        };
        let (line, rest) = match self.wrap {
            Wrap::None => (paragraph, ""),
            Wrap::Char => {
                let n = self.fit(paragraph);
                (&paragraph[..n], &paragraph[n..])
            }
            Wrap::Word if self.width_of(paragraph) <= self.width => (paragraph, ""),
            Wrap::Word => {
                let n = self.fit(paragraph);
                // A space at the first place that does not fit ends the line as well.
                let over = n + paragraph[n..].chars().next().map_or(0, char::len_utf8);
                match paragraph[..over].rfind(' ') {
                    Some(0) => ("", paragraph.trim_start_matches(' ')),
                    Some(s) => (&paragraph[..s], paragraph[s + 1..].trim_start_matches(' ')),
                    None => (&paragraph[..n], &paragraph[n..]),
                }
            }
        };
        // A paragraph still being broken keeps what follows it waiting.
        self.rest = if rest.is_empty() { after } else { rest };
        self.after = if rest.is_empty() { "" } else { after };
        Some(line.trim_end_matches(' '))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use embedded_graphics::pixelcolor::RgbColor;
    use std::string::String;
    use std::vec;
    use std::vec::Vec;

    fn lines(text: &str, wrap: Wrap, width: i32) -> Vec<String> {
        // The 6 by 10 font: every character is 6 px wide.
        let style = TextStyle {
            text,
            size: 10,
            color: Rgb888::WHITE,
            align: Align::Left,
            valign: VAlign::Top,
            wrap,
            spacing: 0,
            alpha: u8::MAX,
        };
        Lines::new(text, &style, width).map(String::from).collect()
    }

    #[test]
    fn the_tallest_font_that_fits_the_theme_size() {
        for (size, height, width) in [
            (12, 12, 6),
            (16, 15, 9),
            (22, 20, 10),
            (28, 20, 10),
            (6, 6, 4),
            (0, 6, 4),
            (99, 20, 10),
        ] {
            let font = font_for(size);
            assert_eq!(
                (font.character_size.height, font.character_size.width),
                (height, width),
                "size {size}"
            );
        }
        assert_eq!(
            (line_height(16), line_height(22), line_height(28)),
            (18, 24, 31)
        );
    }

    #[test]
    fn word_wrap_breaks_at_spaces() {
        assert_eq!(lines("one two three", Wrap::Word, 54), ["one two", "three"]);
        // a word longer than the box is cut where the box ends, and goes on from there
        assert_eq!(lines("abcdefgh", Wrap::Word, 30), ["abcde", "fgh"]);
        assert_eq!(lines("aaaaaa bbb", Wrap::Word, 18), ["aaa", "aaa", "bbb"]);
        // a space at the first place that does not fit ends the line
        assert_eq!(lines("one two", Wrap::Word, 18), ["one", "two"]);
        // what fits is one line; nothing trailing makes another
        assert_eq!(lines("one two ", Wrap::Word, 60), ["one two"]);
        assert_eq!(lines("   ", Wrap::Word, 6), [""]);
    }

    #[test]
    fn char_wrap_breaks_anywhere_and_one_character_always_fits() {
        // the space at the end of a broken line is not shown
        assert_eq!(lines("a b c", Wrap::Char, 12), ["a", "b", "c"]);
        assert_eq!(
            lines("abcdef", Wrap::Char, 1),
            ["a", "b", "c", "d", "e", "f"]
        );
    }

    #[test]
    fn an_explicit_line_break_ends_the_line() {
        for wrap in [Wrap::None, Wrap::Word, Wrap::Char] {
            assert_eq!(lines("ab\ncd", wrap, 60), ["ab", "cd"], "{wrap:?}");
            assert_eq!(lines("ab\n\ncd", wrap, 60), ["ab", "", "cd"], "{wrap:?}");
        }
        // a line that does not wrap is long as it is; the others wrap inside their paragraph
        assert_eq!(
            lines("one two\nthree four", Wrap::None, 36),
            ["one two", "three four"]
        );
        assert_eq!(
            lines("one two\nthree four", Wrap::Word, 36),
            ["one", "two", "three", "four"]
        );
        assert_eq!(
            lines("one two\nthree four", Wrap::Char, 36),
            ["one tw", "o", "three", "four"]
        );
        assert_eq!(lines("ab cd", Wrap::None, 6), ["ab cd"]);
        assert_eq!(lines("", Wrap::None, 60), Vec::<String>::new());
        for wrap in [Wrap::None, Wrap::Word, Wrap::Char] {
            assert_eq!(lines("\n\nab", wrap, 60), ["", "", "ab"], "{wrap:?}");
            assert_eq!(
                lines("\n\nProcessed request is saved to\n\nsparrow.signed.73c5da0a.psbt\n\nShow as QR code?", wrap, 440),
                [
                    "",
                    "",
                    "Processed request is saved to",
                    "",
                    "sparrow.signed.73c5da0a.psbt",
                    "",
                    "Show as QR code?",
                ],
                "{wrap:?}"
            );
        }
        assert_eq!(
            lines("one two three\n\nfour", Wrap::Word, 54),
            ["one two", "three", "", "four"]
        );
    }

    #[test]
    fn a_line_that_does_not_wrap_is_cut_with_three_dots() {
        // 30 px hold five characters of the 6 px font: two of the text and the dots
        let mut pixels = vec![Rgb888::BLACK; 40 * 10];
        let mut canvas = Canvas::new(&mut pixels, Size::new(40, 10)).unwrap();
        draw_text(
            &mut canvas,
            Rectangle::new(Point::new(0, 0), Size::new(30, 10)),
            TextStyle {
                text: "abcdefgh",
                size: 10,
                color: Rgb888::WHITE,
                align: Align::Left,
                valign: VAlign::Top,
                wrap: Wrap::None,
                spacing: 0,
                alpha: u8::MAX,
            },
        );
        // "ab..." is 30 px wide: nothing is drawn to the right of the box
        let lit = |x0: u32, x1: u32| {
            (x0..x1)
                .flat_map(|x| (0..10).map(move |y| (x, y)))
                .filter(|(x, y)| canvas.pixel(Point::new(*x as i32, *y)) == Some(Rgb888::WHITE))
                .count()
        };
        assert_eq!(lit(30, 40), 0);
        assert!(lit(0, 12) > 0, "the two characters");
        assert!(lit(12, 30) > 0, "the dots");
    }

    #[test]
    fn the_font_size_decides_the_font_and_the_line_box_its_place() {
        // 28 px of theme: the 10 by 20 font, its glyph row 4 px below the top of the 28 px line box
        let mut pixels = vec![Rgb888::BLACK; 60 * 40];
        let mut canvas = Canvas::new(&mut pixels, Size::new(60, 40)).unwrap();
        draw_text(
            &mut canvas,
            Rectangle::new(Point::new(0, 0), Size::new(60, 40)),
            TextStyle {
                text: "H",
                size: 28,
                color: Rgb888::WHITE,
                align: Align::Left,
                valign: VAlign::Top,
                wrap: Wrap::None,
                spacing: 0,
                alpha: u8::MAX,
            },
        );
        let rows: Vec<i32> = (0..40)
            .filter(|y| canvas.pixel(Point::new(2, *y)) == Some(Rgb888::WHITE))
            .collect();
        assert!(!rows.is_empty());
        assert!(rows[0] >= 4 && rows[0] < 24, "first lit row {}", rows[0]);
    }

    #[test]
    fn a_transparent_label_leaves_the_colour_under_it() {
        let mut pixels = vec![Rgb888::BLACK; 40 * 10];
        let mut canvas = Canvas::new(&mut pixels, Size::new(40, 10)).unwrap();
        draw_text(
            &mut canvas,
            Rectangle::new(Point::new(0, 0), Size::new(40, 10)),
            TextStyle {
                text: "I",
                size: 10,
                color: Rgb888::WHITE,
                align: Align::Left,
                valign: VAlign::Top,
                wrap: Wrap::None,
                spacing: 0,
                alpha: 0,
            },
        );
        assert!(canvas.as_pixels().iter().all(|p| *p == Rgb888::BLACK));
    }

    #[test]
    fn shapes_stand_in_for_the_glyphs_the_fonts_lack() {
        // A dot the size of the font, a cross, and a box for what is not known
        let mut pixels = vec![Rgb888::BLACK; 120 * 40];
        let mut canvas = Canvas::new(&mut pixels, Size::new(120, 40)).unwrap();
        let mut draw = |x: i32, text: &'static str| {
            draw_text(
                &mut canvas,
                Rectangle::new(Point::new(x, 0), Size::new(30, 40)),
                TextStyle {
                    text,
                    size: 28,
                    color: Rgb888::WHITE,
                    align: Align::Left,
                    valign: VAlign::Top,
                    wrap: Wrap::None,
                    spacing: 0,
                    alpha: u8::MAX,
                },
            );
        };
        draw(0, "\u{25CF}");
        draw(40, "\u{2715}");
        draw(80, "\u{2603}");
        let pixel = |x: i32, y: i32| canvas.pixel(Point::new(x, y));
        // The dot: 19 px wide at 28 px, around the middle of its 28 px line box (centred at 9, 14).
        assert_eq!(pixel(9, 14), Some(Rgb888::WHITE));
        assert_eq!(
            (pixel(2, 14), pixel(9, 8)),
            (Some(Rgb888::WHITE), Some(Rgb888::WHITE))
        );
        assert_eq!(
            (pixel(26, 14), pixel(9, 2)),
            (Some(Rgb888::BLACK), Some(Rgb888::BLACK))
        );
        // The cross: its strokes meet in the middle of its line box (49, 14); the corner of the
        // box stays free.
        assert_eq!(pixel(49, 14), Some(Rgb888::WHITE));
        assert_eq!(
            (pixel(40, 0), pixel(56, 27)),
            (Some(Rgb888::BLACK), Some(Rgb888::BLACK))
        );
        // The box of a character nobody draws: 10 px wide like a character of the font, in the
        // middle of the line box; its edge is drawn, the inside is not.
        assert_eq!(pixel(84, 5), Some(Rgb888::WHITE));
        assert_eq!(pixel(84, 13), Some(Rgb888::BLACK));
    }
}
