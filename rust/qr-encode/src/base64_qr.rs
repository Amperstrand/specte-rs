use alloc::format;
use alloc::string::String;
use base64::Engine as _;
use base64::engine::general_purpose::STANDARD;
use zeroize::Zeroize;

use crate::balanced_part_len;

pub const MAX_PREFIX_LEN: usize = 8;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Base64Encoder {
    encoded: String,
    part_len: usize,
}

impl Drop for Base64Encoder {
    fn drop(&mut self) {
        self.encoded.zeroize();
    }
}

impl Base64Encoder {
    pub fn new(raw_bytes: &[u8], max_part_len: usize) -> Self {
        let encoded = STANDARD.encode(raw_bytes);
        let part_len = balanced_part_len(encoded.len(), max_part_len, MAX_PREFIX_LEN);
        Self { encoded, part_len }
    }

    pub fn encoded(&self) -> &str {
        &self.encoded
    }

    pub fn part_len(&self) -> usize {
        self.part_len
    }

    pub fn full(&self, max_len: Option<usize>) -> Option<&str> {
        if max_len.is_some_and(|m| self.encoded.len() > m) {
            None
        } else {
            Some(&self.encoded)
        }
    }

    pub fn len(&self) -> usize {
        if self.encoded.is_empty() {
            1
        } else {
            self.encoded.len().div_ceil(self.part_len)
        }
    }

    pub fn is_empty(&self) -> bool {
        self.encoded.is_empty()
    }

    pub fn part(&self, idx: usize) -> String {
        let n = self.len();
        let i = idx % n;
        let start = i * self.part_len;
        let end = (start + self.part_len).min(self.encoded.len());
        format!("p{}of{} {}", i + 1, n, &self.encoded[start..end])
    }
}
