"""The model of the chip's CRC unit in Python: a CRC-32, the polynomial 0x04C11DB7, the most
significant bit first, the first value 0xFFFFFFFF (specte_device::identity is the same in
Rust). The unit takes a word at a time, each word four bytes from its first to its last, as
the firmware hands the image to it (firmware/src/image.rs, `feed`).

Then what the unit would say of the manual's example, `123456789` made up to three words,
when each of the words is there or lost: what the board said is matched against this.
Usage: python3 w2-crc-model.py"""

POLY = 0x04C11DB7


def crc_bytes(data: bytes, first: int = 0xFFFFFFFF) -> int:
    crc = first
    for byte in data:
        crc ^= byte << 24
        for _ in range(8):
            crc = ((crc << 1) & 0xFFFFFFFF) ^ POLY if crc & 0x80000000 else (crc << 1) & 0xFFFFFFFF
    return crc


def crc_words(words, first: int = 0xFFFFFFFF) -> int:
    crc = first
    for word in words:
        crc ^= word
        for _ in range(32):
            crc = ((crc << 1) & 0xFFFFFFFF) ^ POLY if crc & 0x80000000 else (crc << 1) & 0xFFFFFFFF
    return crc


EXAMPLE = b"123456789"
A, B, C = (int.from_bytes(EXAMPLE[i:i + 4].ljust(4, b"\0"), "big") for i in (0, 4, 8))
assert (A, B, C) == (0x31323334, 0x35363738, 0x39000000)

rows = [
    ("the three words: what the unit says when it is well", [A, B, C]),
    ("the first word lost", [B, C]),
    ("the first two words lost (the last alone)", [C]),
    ("the last word lost", [A, B]),
    ("the first word alone", [A]),
    ("the first and the last lost", [B]),
    ("a zero word before the three", [0, A, B, C]),
    ("the first word twice", [A, A, B, C]),
    ("0xffffffff before the three", [0xFFFFFFFF, A, B, C]),
    ("the three words and a zero after", [A, B, C, 0]),
    ("the three words byte-swapped", [0x34333231, 0x38373635, 0x00000039]),
    ("the last word first", [C, A, B]),
]
print(f"the model of the example, byte by byte: {crc_bytes(EXAMPLE + bytes(3)):#010x}"
      f"  (the check of the firmware wants this)")
for name, words in rows:
    print(f"{name:58} {crc_words(words):#010x}")
