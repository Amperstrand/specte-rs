"""Writes the third CRC probe (an experiment of 2026-12-09, not kept) into the experiment tree's image.rs:
the register moves of the failing image around its writes to DR, with `p` no-ops before the reset write (the
phase of the clock of the bus) and `g` no-ops after it, for four ways of the reset: one reset write, two,
a reset write read back in DR, and a reset write followed by a barrier.
Usage: w2-crc-probe3-gen.py <tree>/rust/board"""

import sys
from pathlib import Path

tree = Path(sys.argv[1])
P, G, REPS = 8, 4, 64
p = tree / "firmware/src/image.rs"
s = p.read_text()
cut = s.index("/// An experiment of 2026-12-09, not kept")
head = s[:cut]

PRE = '''"movw r9, #0x3000", "movt r9, #0x4002", "mov.w r12, #1",
        "movw r1, #0x3334", "movt r1, #0x3132",
'''
AFTER = {
    "plain1": ['"str.w r12, [r9, #8]",'],
    "plain2": ['"str.w r12, [r9, #8]", "str.w r12, [r9, #8]",'],
    "read": ['"str.w r12, [r9, #8]",', '"ldr.w r2, [r9]",'],
    "dsb": ['"str.w r12, [r9, #8]",', '"dsb sy",'],
}
FEED = '''        "str.w r1, [r9]",
        "add.w r1, r1, #0x04040404", "ldr.w r2, [r9]",
        "str.w r1, [r9]",
        "ldr.w r1, [r9]",
        "mov.w r1, #0x39000000",
        "str.w r1, [r9]",
        "ldr.w r1, [r9]",
        "ldr.w r0, [r9]",
'''
OUTS = '''lateout("r0") v, lateout("r1") _, lateout("r2") _, lateout("r9") _, lateout("r12") _, options(nostack),
'''


def fn(kind, ph, gap):
    return f'''    #[inline(never)]
    unsafe fn {kind}_{ph}_{gap}() -> u32 {{
        let v;
        core::arch::asm!(
        {PRE}        {" ".join('"nop", ' for _ in range(ph))}
        {"".join(AFTER[kind])}
        {" ".join('"nop", ' for _ in range(gap))}
{FEED}        {OUTS}        );
        v
    }}
'''


def peek(kind, ph, gap):
    last = '"ldr.w r2, [r9, #8]",' if kind == "cr" else '"ldr.w r2, [r9]",'
    return f'''    #[inline(never)]
    unsafe fn peek{kind}_{ph}_{gap}() -> u32 {{
        let v;
        core::arch::asm!(
        "movw r9, #0x3000", "movt r9, #0x4002", "mov.w r12, #1",
        {" ".join('"nop", ' for _ in range(ph))}
        "str.w r12, [r9, #8]",
        {" ".join('"nop", ' for _ in range(gap))}
        {last}
        lateout("r0") v, lateout("r2") _, lateout("r9") _, lateout("r12") _, options(nostack),
        );
        v
    }}
'''


def table(kind):
    t = f"        pub unsafe fn {kind}(phase: u32, gap: u32) -> u32 {{\n            match (phase, gap) {{\n"
    for ph in range(P):
        for gap in range(G):
            t += f"                ({ph}, {gap}) => {kind}_{ph}_{gap}(),\n"
    return t + "                _ => unreachable!(),\n            }\n        }\n\n"


kinds = list(AFTER)
src = '''/// An experiment of 2026-12-09, not kept: what the unit says of the manual's example when the
/// first word follows its reset by a few cycles, at every phase of the clock of the bus.
pub mod probe {
    use alloc::format;
    use alloc::string::String;
    use alloc::vec::Vec;

    const EXPECTED: u32 = 0xae24_e09d;
    const P: u32 = __P__;
    const G: u32 = __G__;
    const REPS: u32 = __REPS__;

    #[allow(dead_code)]
    mod gaps {
        use super::*;

'''
for kind in kinds:
    for ph in range(P):
        for gap in range(G):
            src += fn(kind, ph, gap)
for kind in kinds:
    src += table(kind)
for kind in ("cr", "dr"):
    for ph in range(P):
        for gap in range(G):
            src += peek(kind, ph, gap)
    t = f"        pub unsafe fn peek{kind}(phase: u32, gap: u32) -> u32 {{\n            match (phase, gap) {{\n"
    for ph in range(P):
        for gap in range(G):
            t += f"                ({ph}, {gap}) => peek{kind}_{ph}_{gap}(),\n"
    src += t + "                _ => unreachable!(),\n            }\n        }\n\n"
src += '''    }

    fn said(values: &[u32]) -> String {
        let mut s = String::new();
        for v in values {
            s += &format!(" {v:#010x}");
        }
        s
    }

    /// For each way of the reset: a row per gap, a count per phase, of the reps that were wrong.
    fn census(kind: unsafe fn(u32, u32) -> u32, values: &mut Vec<u32>) -> String {
        // SAFETY: the caller holds the unit.
        let mut rows: Vec<String> = Vec::new();
        for gap in 0..G {
            let mut row = String::new();
            for phase in 0..P {
                let mut wrong = 0;
                for _ in 0..REPS {
                    let v = unsafe { kind(phase, gap) };
                    if v != EXPECTED {
                        wrong += 1;
                        if !values.contains(&v) {
                            values.push(v);
                        }
                    }
                }
                row += &format!("{:x}", wrong.min(15));
            }
            rows.push(row);
        }
        rows.join("|")
    }

    /// One line for the console, after `digest` ran.
    pub fn line() -> String {
        use gaps::{dsb, peekcr, peekdr, plain1, plain2, read};
        let mut values: Vec<u32> = Vec::new();
        // what CR says after the reset (its bit 0), and whether DR says 0xffffffff (the reset applied);
        // a computation comes first each time, so DR holds something else before the reset
        let mut cr_rows: Vec<String> = Vec::new();
        let mut dr_rows: Vec<String> = Vec::new();
        for gap in 0..G {
            let (mut cr_row, mut dr_row) = (String::new(), String::new());
            for phase in 0..P {
                let (mut cr_bits, mut dr_bits) = (0, 0);
                for _ in 0..REPS {
                    unsafe { plain1(7, 3) };
                    cr_bits += unsafe { peekcr(phase, gap) } & 1;
                    unsafe { plain1(7, 3) };
                    dr_bits += u32::from(unsafe { peekdr(phase, gap) } == 0xffff_ffff);
                }
                cr_row += &format!("{:x}", cr_bits.min(15));
                dr_row += &format!("{:x}", dr_bits.min(15));
            }
            cr_rows.push(cr_row);
            dr_rows.push(dr_row);
        }
        let plain1 = census(plain1, &mut values);
        let plain2 = census(plain2, &mut values);
        let read = census(read, &mut values);
        let dsb = census(dsb, &mut values);
        format!(
            "crc-probe3: p0..{} g0..{} reps {} plain1=[{}] plain2=[{}] read=[{}] dsb=[{}] cr1=[{}] drreset=[{}] values=[{}]",
            P - 1,
            G - 1,
            REPS,
            plain1,
            plain2,
            read,
            dsb,
            cr_rows.join("|"),
            dr_rows.join("|"),
            said(&values),
        )
    }
}
'''
for a, b in (("__P__", P), ("__G__", G), ("__REPS__", REPS)):
    src = src.replace(a, str(b))
p.write_text(head + src)

m = tree / "firmware/src/main.rs"
t = m.read_text()
call = "    console.text(&image::probe::line()).await;\n"
assert call in t
print("written", len(src))
