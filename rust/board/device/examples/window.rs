//! A desktop window that shows the framebuffer `specte-render` drew for the real session,
//! and feeds mouse clicks and drags into the touch seam (`Session::touch`).
//!
//! ```
//! cargo host-run -p specte-device --example window -- regtest --scale 2
//! ```

#[path = "loopback/common.rs"]
mod common;
#[path = "loopback/scanner.rs"]
mod scanner;
#[path = "loopback/usb.rs"]
mod usb;

use std::path::{Path, PathBuf};
use std::sync::mpsc::{self, TryRecvError};
use std::thread;
use std::time::Duration;

use common::{
    bind_usb, build_device, say, spawn_console, DeviceArgs, Incoming, Panel,
};
use minifb::{MouseButton, MouseMode, Window, WindowOptions};
use specte_device::pointer::{Phase, Pointer, Sample, Slide, MOVE_PX};
use specte_device::{display_of, Flow, Frontend, Scanner};

struct WindowArgs {
    device: DeviceArgs,
    scale: usize,
    dump: Option<PathBuf>,
}

fn parse_scale(said: &str) -> usize {
    match said.parse::<usize>() {
        Ok(1 | 2 | 4) => said.parse().unwrap(),
        _ => {
            eprintln!("--scale={said}: expected 1, 2, or 4");
            std::process::exit(2);
        }
    }
}

fn parse_args(raw: &[String]) -> WindowArgs {
    let mut scale = 1usize;
    let mut dump: Option<PathBuf> = None;
    let mut rest = Vec::with_capacity(raw.len());
    let mut i = 0;
    while i < raw.len() {
        let arg = &raw[i];
        if let Some(val) = arg.strip_prefix("--scale=") {
            scale = parse_scale(val);
        } else if arg == "--scale" {
            let val = raw.get(i + 1).unwrap_or_else(|| {
                eprintln!("--scale: expected 1, 2, or 4");
                std::process::exit(2);
            });
            scale = parse_scale(val);
            i += 1;
        } else if let Some(val) = arg.strip_prefix("--dump=") {
            dump = Some(PathBuf::from(val));
        } else if arg == "--dump" {
            let val = raw.get(i + 1).unwrap_or_else(|| {
                eprintln!("--dump: directory path expected");
                std::process::exit(2);
            });
            dump = Some(PathBuf::from(val));
            i += 1;
        } else {
            rest.push(arg.clone());
        }
        i += 1;
    }
    WindowArgs {
        device: DeviceArgs::parse(&rest),
        scale,
        dump,
    }
}

/// The button of the device a key of the computer keyboard presses, as the web simulator
/// maps them (`specte_model::input::Key::from_code`): the arrows, Enter or a space for the
/// click, 1, 2 and 3 for the buttons beside the joystick.
fn from_window_key(key: minifb::Key) -> Option<specte_model::input::Key> {
    use minifb::Key as W;
    use specte_model::input::Key;
    match key {
        W::Up => Some(Key::Up),
        W::Down => Some(Key::Down),
        W::Left => Some(Key::Left),
        W::Right => Some(Key::Right),
        W::Enter | W::Space => Some(Key::Press),
        W::Key1 | W::NumPad1 => Some(Key::Key1),
        W::Key2 | W::NumPad2 => Some(Key::Key2),
        W::Key3 | W::NumPad3 => Some(Key::Key3),
        _ => None,
    }
}

/// The panel the window shows: the size of the frontend the device boots into (the Specter
/// frontend's 480 by 800, the SeedSigner frontend's 240 by 240).
fn panel_size(frontend: Frontend) -> (usize, usize) {
    let (w, h) = display_of(frontend);
    (w as usize, h as usize)
}

fn window_size(scale: usize, panel: (usize, usize)) -> (usize, usize) {
    (panel.0 / scale, panel.1 / scale)
}

fn window_to_panel(x: f32, y: f32, scale: usize, panel: (usize, usize)) -> Option<Sample> {
    let (pw, ph) = panel;
    let (win_w, win_h) = window_size(scale, panel);
    if !x.is_finite()
        || !y.is_finite()
        || x < 0.0
        || y < 0.0
        || x >= win_w as f32
        || y >= win_h as f32
    {
        return None;
    }
    let px = ((x as usize) * scale).min(pw - 1) as i32;
    let py = ((y as usize) * scale).min(ph - 1) as i32;
    Some(Sample { x: px, y: py })
}

fn copy_panel_to_window(panel_argb: &[u8], scale: usize, dst: &mut [u32], panel: (usize, usize)) {
    let pitch = panel.0;
    let (win_w, win_h) = window_size(scale, panel);
    for wy in 0..win_h {
        let py = wy * scale;
        let row_off = py * pitch;
        let dst_row = wy * win_w;
        for wx in 0..win_w {
            let px = wx * scale;
            let idx = (row_off + px) * 4;
            let b = panel_argb[idx] as u32;
            let g = panel_argb[idx + 1] as u32;
            let r = panel_argb[idx + 2] as u32;
            dst[dst_row + wx] = (r << 16) | (g << 8) | b;
        }
    }
}

fn dump_frame(panel: &Panel, dir: &Path, index: usize) {
    let bytes = panel.encode_png().unwrap_or_else(|e| {
        eprintln!("--dump: failed to encode frame {index}: {e}");
        std::process::exit(2);
    });
    let path = dir.join(format!("frame-{index:04}.png"));
    if let Err(e) = std::fs::write(&path, bytes) {
        eprintln!("--dump: failed to write {}: {e}", path.display());
        std::process::exit(2);
    }
}

fn phase_name(phase: Phase) -> &'static str {
    match phase {
        Phase::Down => "down",
        Phase::Move => "move",
        Phase::Up => "up",
    }
}

fn main() {
    let raw_args: Vec<String> = std::env::args().skip(1).collect();
    let args = parse_args(&raw_args);
    if let Some(dir) = args.dump.as_deref() {
        if let Err(e) = std::fs::create_dir_all(dir) {
            eprintln!("--dump {}: {e}", dir.display());
            std::process::exit(2);
        }
    }

    let panel_size = panel_size(args.device.frontend);
    let (win_w, win_h) = window_size(args.scale, panel_size);
    let mut window = Window::new(
        &format!("specte-rs — {}", args.device.frontend.name()),
        win_w,
        win_h,
        WindowOptions::default(),
    )
        .unwrap_or_else(|e| {
            eprintln!("cannot open window: {e}");
            std::process::exit(2);
        });
    window.set_target_fps(50);

    let (mut panel, mut session) = build_device("window", &args.device);
    let mut out = Vec::new();
    let mut frame_buf = vec![0u32; win_w * win_h];
    let mut frame_index = 0usize;

    panel.show(&session);
    session.take_screen();
    copy_panel_to_window(panel.pixels(), args.scale, &mut frame_buf, panel_size);
    let _ = window.update_with_buffer(&frame_buf, win_w, win_h);
    if let Some(dir) = args.dump.as_deref() {
        dump_frame(&panel, dir, frame_index);
        frame_index += 1;
    }

    let stdout = std::io::stdout();
    let mut stdout = stdout.lock();
    say(
        &mut stdout,
        "specte-device window: framebuffer window with console; console up",
    );
    let opening = session.opening();
    say(&mut stdout, &opening);

    let (incoming, inbox) = mpsc::channel::<Incoming>();
    spawn_console(incoming.clone());
    let mut scanner = Scanner::new();
    if let Some(address) = args.device.scanner.as_deref() {
        let listener = scanner::bind(address, &mut stdout);
        let source = incoming.clone();
        thread::spawn(move || scanner::serve(listener, source));
        // what the firmware is told by its task of the scanner (`News::Said`): a line of the
        // console, and what the board keeps of it
        scanner.said(scanner::said(address));
        panel.keeps_of_scanner(scanner.told());
        say(&mut stdout, scanner.told().said_line().as_str());
    }
    if let Some(address) = args.device.usb.as_deref() {
        let listener = bind_usb(address, &mut stdout);
        thread::spawn(move || usb::serve(listener, incoming));
    }

    let mut waiting: Option<mpsc::Sender<String>> = None;
    // the buttons a key of the keyboard is holding: one press of a key is one press of a button
    let mut held: Vec<specte_model::input::Key> = Vec::new();
    let mut pointer = Pointer::new(MOVE_PX);
    let mut slide = Slide::new();
    let mut events = 0u64;

    'main: while window.is_open() {
        // the keyboard of the computer is the joystick (the SeedSigner frontend moves its
        // focus with it; the Specter frontend takes no buttons, and the press is refused in
        // the console)
        let down: Vec<specte_model::input::Key> = window
            .get_keys()
            .iter()
            .filter_map(|k| from_window_key(*k))
            .collect();
        let fresh: Vec<_> = down.iter().copied().filter(|b| !held.contains(b)).collect();
        for button in fresh {
            held.push(button);
            session.button(button, &mut out);
        }
        held.retain(|b| down.contains(b));
        for line in out.drain(..) {
            say(&mut stdout, &line);
        }
        if session.take_screen().is_some() {
            panel.show(&session);
            copy_panel_to_window(panel.pixels(), args.scale, &mut frame_buf, panel_size);
            let _ = window.update_with_buffer(&frame_buf, win_w, win_h);
        }
        if session.refresh() && session.take_screen().is_some() {
            panel.show(&session);
            copy_panel_to_window(panel.pixels(), args.scale, &mut frame_buf, panel_size);
            if let Some(dir) = args.dump.as_deref() {
                dump_frame(&panel, dir, frame_index);
                frame_index += 1;
            }
        }
        loop {
            match inbox.try_recv() {
                Ok(Incoming::Console(line)) => {
                    let flow = session.command(&line, &mut out, &mut panel);
                    for answer in &out {
                        say(&mut stdout, answer);
                    }
                    usb::route(&out, None, &mut waiting);
                    out.clear();
                    if session.take_screen().is_some() {
                        panel.show(&session);
                        copy_panel_to_window(panel.pixels(), args.scale, &mut frame_buf, panel_size);
                        if let Some(dir) = args.dump.as_deref() {
                            dump_frame(&panel, dir, frame_index);
                            frame_index += 1;
                        }
                    }
                    if flow != Flow::Open {
                        say(
                            &mut stdout,
                            "(the device starts over; this window ends here)",
                        );
                        break 'main;
                    }
                }
                Ok(Incoming::Wire { request, reply }) => {
                    let line = usb::console_line(&request);
                    let flow = session.command(&line, &mut out, &mut panel);
                    for answer in &out {
                        say(&mut stdout, answer);
                    }
                    usb::route(&out, Some(reply), &mut waiting);
                    out.clear();
                    if session.take_screen().is_some() {
                        panel.show(&session);
                        copy_panel_to_window(panel.pixels(), args.scale, &mut frame_buf, panel_size);
                        if let Some(dir) = args.dump.as_deref() {
                            dump_frame(&panel, dir, frame_index);
                            frame_index += 1;
                        }
                    }
                    if flow != Flow::Open {
                        say(
                            &mut stdout,
                            "(the device starts over; this window ends here)",
                        );
                        break 'main;
                    }
                }
                // what the source read: the arm the firmware's loop has for a frame (`gm65::News`)
                Ok(Incoming::Scan(news)) => {
                    scanner::heard(&mut scanner, &mut session, news, &mut out);
                    panel.keeps_of_scanner(scanner.told());
                    for answer in &out {
                        say(&mut stdout, answer);
                    }
                    usb::route(&out, None, &mut waiting);
                    out.clear();
                    if session.take_screen().is_some() {
                        panel.show(&session);
                        copy_panel_to_window(panel.pixels(), args.scale, &mut frame_buf, panel_size);
                        if let Some(dir) = args.dump.as_deref() {
                            dump_frame(&panel, dir, frame_index);
                            frame_index += 1;
                        }
                    }
                }
                Ok(Incoming::End) | Err(TryRecvError::Disconnected) => break 'main,
                Err(TryRecvError::Empty) => break,
            }
        }

        let reading = if window.get_mouse_down(MouseButton::Left) {
            window
                .get_mouse_pos(MouseMode::Discard)
                .and_then(|(x, y)| window_to_panel(x, y, args.scale, panel_size))
        } else {
            None
        };
        let event = session.touch(&mut pointer, &mut slide, reading, &mut out);
        if let Some(ev) = event {
            events += 1;
            say(
                &mut stdout,
                &format!(
                    "{{\"event\":\"pointer\",\"phase\":\"{}\",\"x\":{},\"y\":{},\"tap\":{},\"n\":{}}}",
                    phase_name(ev.phase),
                    ev.x,
                    ev.y,
                    ev.tap,
                    events,
                ),
            );
        }
        // what the finger made the device say goes out at once: a hold on Confirm that
        // comes to its count says its lines while the finger is still down
        for answer in &out {
            say(&mut stdout, answer);
        }
        usb::route(&out, None, &mut waiting);
        out.clear();
        // the window draws whole screens: a bar of a hold that moved on is one to draw again
        if session.take_bar().is_some() || session.take_screen().is_some() {
            panel.show(&session);
            copy_panel_to_window(panel.pixels(), args.scale, &mut frame_buf, panel_size);
            if let Some(dir) = args.dump.as_deref() {
                dump_frame(&panel, dir, frame_index);
                frame_index += 1;
            }
        }

        if window.update_with_buffer(&frame_buf, win_w, win_h).is_err() {
            break;
        }
        thread::sleep(Duration::from_millis(5));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn window_to_panel_maps_all_scales() {
        for scale in [1usize, 2, 4] {
            let (w, h) = window_size(scale, panel_size(Frontend::Specter));
            assert_eq!(w * scale, 480);
            assert_eq!(h * scale, 800);

            assert_eq!(
                window_to_panel(0.0, 0.0, scale, panel_size(Frontend::Specter)),
                Some(Sample { x: 0, y: 0 })
            );
            assert_eq!(
                window_to_panel(10.0, 20.0, scale, panel_size(Frontend::Specter)),
                Some(Sample {
                    x: (10 * scale) as i32,
                    y: (20 * scale) as i32,
                })
            );
            assert_eq!(
                window_to_panel((w - 1) as f32, (h - 1) as f32, scale),
                Some(Sample {
                    x: ((w - 1) * scale) as i32,
                    y: ((h - 1) * scale) as i32,
                })
            );
            assert_eq!(window_to_panel(-1.0, 0.0, scale), None);
            assert_eq!(window_to_panel(0.0, -0.5, scale), None);
            assert_eq!(window_to_panel(w as f32, 0.0, scale), None);
            assert_eq!(window_to_panel(0.0, h as f32, scale), None);
            assert_eq!(window_to_panel(f32::NAN, 0.0, scale), None);
        }
    }

    #[test]
    fn copy_panel_to_window_packs_rgb_and_scales() {
        let mut argb = vec![0u8; WIDTH * HEIGHT * 4];
        let set = |buf: &mut [u8], x: usize, y: usize, r: u8, g: u8, b: u8| {
            let i = (y * WIDTH + x) * 4;
            buf[i] = b;
            buf[i + 1] = g;
            buf[i + 2] = r;
            buf[i + 3] = 255;
        };
        set(&mut argb, 0, 0, 0x12, 0x34, 0x56);
        set(&mut argb, 4, 8, 0xab, 0xcd, 0xef);

        for scale in [1usize, 2, 4] {
            let (w, h) = window_size(scale, panel_size(Frontend::Specter));
            let mut dst = vec![0u32; w * h];
            copy_panel_to_window(&argb, scale, &mut dst);
            assert_eq!(dst[0], 0x0012_3456);
            assert_eq!(dst[(8 / scale) * w + (4 / scale)], 0x00ab_cdef);
        }
    }
}
