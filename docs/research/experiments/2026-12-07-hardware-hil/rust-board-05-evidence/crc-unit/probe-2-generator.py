"""Writes the CRC probe (an experiment of 2026-12-09, not kept) into the experiment tree's image.rs and
its call into main.rs. The probe repeats the register moves of the failing image around its three writes
to DR, with a gap of `k` no-ops after the reset write."""

import re
import sys
from pathlib import Path

tree = Path(sys.argv[1])
K = 33
p = tree / "firmware/src/image.rs"
s = p.read_text()
cut = s.index("/// An experiment of 2026-12-09, not kept")
head = s[:cut]

PRE = '''"movw r9, #0x3000", "movt r9, #0x4002", "mov.w r12, #1",
        "movw r1, #0x3334", "movt r1, #0x3132", "movw r3, #84", "movw r4, #0xf1c0",
        "movw r5, #0x2000", "movw r10, #0x7498",
'''
ONE = '"str.w r12, [r9, #8]",'
TWO = '"str.w r12, [r9, #8]", "str.w r12, [r9, #8]",'
FEED = '''        "str.w r1, [r9]",
        "add.w r1, r1, #0x04040404", "ldr.w r2, [r9]",
        "str.w r1, [r9]",
        "ldr.w r1, [r9]",
        "mov.w r1, #0x39000000",
        "str.w r1, [r9]",
        "ldr.w r1, [r9]",
        "ldr.w r0, [r9]",
'''
OUTS = '''lateout("r0") v, lateout("r1") _, lateout("r2") _, lateout("r3") _, lateout("r4") _,
        lateout("r5") _, lateout("r10") _, lateout("r9") _, lateout("r12") _, options(nostack),
'''


def fn(name, resets, nops):
    nops = " ".join('"nop", ' for _ in range(nops))
    return f'''    #[inline(never)]
    unsafe fn {name}() -> u32 {{
        let v;
        core::arch::asm!(
        {PRE}        {resets}
        {nops}
{FEED}        {OUTS}        );
        v
    }}
'''


src = '''/// An experiment of 2026-12-09, not kept: what the unit says of the manual's example when the
/// first word follows its reset closely, and when it does not.
pub mod probe {
    use alloc::format;
    use alloc::string::String;
    use alloc::vec::Vec;
    use embassy_stm32::peripherals::CRC;
    use embassy_stm32::rcc;
    use gaps::{one, two};

    const EXPECTED: u32 = 0xae24_e09d;

    #[allow(dead_code)]
    mod gaps {
        use super::*;

'''
for k in range(K):
    src += fn(f"one_{k}", ONE, k)
for k in range(K):
    src += fn(f"two_{k}", TWO, k)
src += "        pub unsafe fn one(k: u32) -> u32 {\n            match k {\n"
for k in range(K):
    src += f"                {k} => one_{k}(),\n"
src += "                _ => unreachable!(),\n            }\n        }\n\n"
src += "        pub unsafe fn two(k: u32) -> u32 {\n            match k {\n"
for k in range(K):
    src += f"                {k} => two_{k}(),\n"
src += '''                _ => unreachable!(),
            }
        }
    }

    fn said(values: &[u32]) -> String {
        let mut s = String::new();
        for v in values {
            s += &format!(" {v:#010x}");
        }
        s
    }

    /// One line for the console, after `digest` ran.
    pub fn line() -> String {
        // SAFETY: the CRC unit, while no other code holds it; the register moves touch it alone.
        unsafe {
            // the firmware's way, the clock reset included, many times: how many are wrong, and
            // what the wrong ones said
            let mut fresh: Vec<u32> = Vec::new();
            let mut tight: Vec<u32> = Vec::new();
            for _ in 0..256 {
                rcc::enable_and_reset::<CRC>();
                let v = two(0);
                if v != EXPECTED {
                    fresh.push(v);
                }
                let v = two(0);
                if v != EXPECTED {
                    tight.push(v);
                }
            }
            // the gap after the reset, one instruction at a time
            let mut one_wrong = String::new();
            let mut two_wrong = String::new();
            let mut first = String::new();
            for k in 0..K as u32 {
                let a = one(k);
                let b = two(k);
                if k == 0 {
                    first = format!(" k0={a:#010x}/{b:#010x}");
                }
                if a != EXPECTED {
                    one_wrong += &format!(" {k}:{a:#x}");
                }
                if b != EXPECTED {
                    two_wrong += &format!(" {k}:{b:#x}");
                }
            }
            // the clock reset, then the gap, then one reset and the words at once
            let mut rcc_wrong = String::new();
            for k in 0..K as u32 {
                rcc::enable_and_reset::<CRC>();
                if one(k) != EXPECTED {
                    rcc_wrong += &format!(" {k}");
                }
            }
            rcc::enable_and_reset::<CRC>();
            let control = {
                cortex_m::asm::delay(2000);
                two(0)
            };
            format!(
                "crc-probe: fresh={}/256{} tight={}/256{} one=[{}] two=[{}] rcc=[{}]{} control={control:#010x}",
                fresh.len(),
                said(&fresh[..fresh.len().min(4)]),
                tight.len(),
                said(&tight[..tight.len().min(4)]),
                one_wrong,
                two_wrong,
                rcc_wrong,
                first,
            )
        }
    }
}
'''
src = src.replace("0..K as u32", f"0..{K} as u32").replace("/{K}", "K")
src = src.replace("{K}", str(K))
p.write_text(head + src)

m = tree / "firmware/src/main.rs"
t = m.read_text()
call = "    console.text(&image::probe::line()).await;\n"
if call not in t:
    i = t.index("    let probe = image::probe(&mut crc);")
    j = t.index("    // The renderer draws into pixels of its own")
    t = t[:i] + call + "\n" + t[j:]
m.write_text(t)
print("written", len(src), "bytes; K =", K)
