//! The pixels the renderer draws into, owned by the caller.

use core::convert::Infallible;

use embedded_graphics::geometry::{Dimensions, Point, Size};
use embedded_graphics::pixelcolor::{Rgb888, RgbColor};
use embedded_graphics::prelude::DrawTarget;
use embedded_graphics::primitives::Rectangle;
use embedded_graphics::Pixel;

/// What the canvas needs of its pixel type: a true-colour pixel that converts to and from
/// `Rgb888`. The pixel types of embedded-graphics do.
pub trait TrueColor: RgbColor + From<Rgb888> + Into<Rgb888> + Copy {}
impl<T> TrueColor for T where T: RgbColor + From<Rgb888> + Into<Rgb888> + Copy {}

/// A picture the renderer draws into: `size` pixels the caller owns, row by row from the top.
pub struct Canvas<'a, C> {
    pixels: &'a mut [C],
    size: Size,
}

impl<'a, C: TrueColor> Canvas<'a, C> {
    /// `None` when the slice holds fewer pixels than `size` takes.
    pub fn new(pixels: &'a mut [C], size: Size) -> Option<Self> {
        let count = (size.width as usize).checked_mul(size.height as usize)?;
        Some(Self {
            pixels: pixels.get_mut(..count)?,
            size,
        })
    }

    pub fn size(&self) -> Size {
        self.size
    }

    /// The pixel at `p`; `None` when `p` is off the canvas.
    pub fn pixel(&self, p: Point) -> Option<C> {
        if p.x < 0 || p.y < 0 || (p.x as u32) >= self.size.width || (p.y as u32) >= self.size.height
        {
            return None;
        }
        Some(self.pixels[p.y as usize * self.size.width as usize + p.x as usize])
    }

    /// The pixels, row by row from the top.
    pub fn as_pixels(&self) -> &[C] {
        self.pixels
    }

    pub fn clear(&mut self, color: C) {
        self.pixels.fill(color);
    }

    /// Paint a rectangle, cut at the edges of the canvas.
    pub fn fill(&mut self, rect: Rectangle, color: C) {
        let Some((x0, y0, x1, y1)) = self.clip(rect) else {
            return;
        };
        let width = self.size.width as usize;
        for y in y0..y1 {
            let row = y * width;
            self.pixels[row + x0..row + x1].fill(color);
        }
    }

    /// `over` over a rectangle, at `alpha`: 0 leaves every pixel as it is, 255 paints it.
    pub fn blend(&mut self, rect: Rectangle, over: Rgb888, alpha: u8) {
        let Some((x0, y0, x1, y1)) = self.clip(rect) else {
            return;
        };
        let width = self.size.width as usize;
        for y in y0..y1 {
            let row = y * width;
            for pixel in &mut self.pixels[row + x0..row + x1] {
                *pixel = mixed(*pixel, over, alpha).into();
            }
        }
    }

    /// A drawing target in which everything drawn is `over` at `alpha`: a translucent label,
    /// a button that cannot be pressed.
    pub fn tinted(&mut self, over: Rgb888, alpha: u8) -> Tint<'_, 'a, C> {
        Tint {
            canvas: self,
            over,
            alpha,
        }
    }

    /// The part of `rect` inside the canvas, or `None` where no pixel of it is.
    pub fn part(&self, rect: Rectangle) -> Option<Rectangle> {
        let inner = rect.intersection(&Rectangle::new(Point::zero(), self.size));
        (inner.size.width > 0 && inner.size.height > 0).then_some(inner)
    }

    /// The part of `rect` inside the canvas, as pixel bounds `[x0, x1)` by `[y0, y1)`.
    fn clip(&self, rect: Rectangle) -> Option<(usize, usize, usize, usize)> {
        let inner = self.part(rect)?;
        let x0 = inner.top_left.x as usize;
        let y0 = inner.top_left.y as usize;
        Some((
            x0,
            y0,
            x0 + inner.size.width as usize,
            y0 + inner.size.height as usize,
        ))
    }
}

/// One pixel of `over` at `alpha` over one pixel of `under`.
fn mixed<C: TrueColor>(under: C, over: Rgb888, alpha: u8) -> Rgb888 {
    let under: Rgb888 = under.into();
    let mix = |u: u8, o: u8| {
        ((u as u32 * (255 - alpha as u32) + o as u32 * alpha as u32 + 127) / 255) as u8
    };
    Rgb888::new(
        mix(under.r(), over.r()),
        mix(under.g(), over.g()),
        mix(under.b(), over.b()),
    )
}

impl<C: TrueColor> DrawTarget for Canvas<'_, C> {
    type Color = C;
    type Error = Infallible;

    fn draw_iter<I>(&mut self, pixels: I) -> Result<(), Self::Error>
    where
        I: IntoIterator<Item = Pixel<C>>,
    {
        let width = self.size.width as usize;
        for Pixel(p, c) in pixels {
            if p.x >= 0
                && p.y >= 0
                && (p.x as u32) < self.size.width
                && (p.y as u32) < self.size.height
            {
                self.pixels[p.y as usize * width + p.x as usize] = c;
            }
        }
        Ok(())
    }
}

impl<C> Dimensions for Canvas<'_, C> {
    fn bounding_box(&self) -> Rectangle {
        Rectangle::new(Point::zero(), self.size)
    }
}

/// A drawing target in which everything is one colour at one alpha; what the canvas shows
/// through it decides the rest.
pub struct Tint<'c, 'a, C> {
    canvas: &'c mut Canvas<'a, C>,
    over: Rgb888,
    alpha: u8,
}

impl<C: TrueColor> DrawTarget for Tint<'_, '_, C> {
    type Color = C;
    type Error = Infallible;

    fn draw_iter<I>(&mut self, pixels: I) -> Result<(), Self::Error>
    where
        I: IntoIterator<Item = Pixel<C>>,
    {
        let width = self.canvas.size.width as usize;
        for Pixel(p, _) in pixels {
            if p.x >= 0
                && p.y >= 0
                && (p.x as u32) < self.canvas.size.width
                && (p.y as u32) < self.canvas.size.height
            {
                let i = p.y as usize * width + p.x as usize;
                self.canvas.pixels[i] = mixed(self.canvas.pixels[i], self.over, self.alpha).into();
            }
        }
        Ok(())
    }

    fn clear(&mut self, _: C) -> Result<(), Self::Error> {
        for pixel in self.canvas.pixels.iter_mut() {
            *pixel = mixed(*pixel, self.over, self.alpha).into();
        }
        Ok(())
    }
}

impl<C> Dimensions for Tint<'_, '_, C> {
    fn bounding_box(&self) -> Rectangle {
        self.canvas.bounding_box()
    }
}
