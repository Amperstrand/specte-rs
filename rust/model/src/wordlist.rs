//! The BIP-39 word list as a keyboard reads it: the words that begin with what is typed so
//! far, and the letters a word may continue with. One implementation for every frontend that
//! types a mnemonic a letter at a time (the SeedSigner frontend, `specte-seedsigner`; the
//! `mnemonic_recover` keyboard of the Specter-DIY spec when the compiler forwards its keys).
//!
//! The list is the one the wallet core reads mnemonics with (`bip39`, English): there is one
//! copy of it in the tree. The list is public data, so what this module answers is public
//! data too: the words that match a prefix say nothing that the prefix did not, and the
//! prefix itself is never kept here.

use alloc::vec::Vec;
use bip39::Language;

/// How many words the list has.
pub const WORDS: usize = 2048;

/// The list, in its order (the order of the BIP-39 index).
pub fn words() -> &'static [&'static str; WORDS] {
    Language::English.word_list()
}

/// The words that begin with `prefix`, in the order of the list. An empty prefix matches every
/// word; so does one with letters in any case, as the list is compared without regard to it.
pub fn candidates(prefix: &str) -> Vec<&'static str> {
    let prefix = prefix.trim();
    if prefix.is_empty() {
        return words().iter().copied().collect();
    }
    let lower = prefix.to_ascii_lowercase();
    words().iter().copied().filter(|w| w.starts_with(&lower)).collect()
}

/// The letters a word that begins with `prefix` may go on with, each once, from `a` to `z`.
/// Empty where no word begins with `prefix` or where the prefix is already a whole word that
/// nothing longer begins with (so a keyboard may lock the word in).
pub fn next_letters(prefix: &str) -> Vec<char> {
    let lower = prefix.trim().to_ascii_lowercase();
    let mut letters: Vec<char> = Vec::with_capacity(26);
    for w in words().iter() {
        if let Some(rest) = w.strip_prefix(&lower) {
            if let Some(c) = rest.chars().next() {
                if letters.last() != Some(&c) {
                    if !letters.contains(&c) {
                        letters.push(c);
                    }
                }
            }
        }
    }
    letters.sort_unstable();
    letters
}

/// Whether `word` is one of the list, read without regard to its case and to the space
/// around it.
pub fn is_word(word: &str) -> bool {
    let lower = word.trim().to_ascii_lowercase();
    words().binary_search(&lower.as_str()).is_ok()
}

/// Whether the words are a mnemonic the list knows: `12` or `24` words, each in the list.
/// The checksum is not checked here (the wallet core does that, `bip39`).
pub fn are_words(mnemonic: &str) -> bool {
    let count = mnemonic.split_whitespace().count();
    if count != 12 && count != 24 {
        return false;
    }
    mnemonic.split_whitespace().all(is_word)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_list_is_the_bip39_list() {
        assert_eq!(words()[0], "abandon");
        assert_eq!(words()[2047], "zoo");
        assert_eq!(words()[2048 / 2], "length"); // the word of the index 1024
    }

    #[test]
    fn an_empty_prefix_matches_every_word() {
        assert_eq!(candidates("").len(), WORDS);
        assert_eq!(candidates("   ").len(), WORDS);
    }

    #[test]
    fn a_prefix_matches_the_words_that_begin_with_it_in_order() {
        assert_eq!(candidates("abando"), vec!["abandon"]);
        assert_eq!(candidates("ab").len(), candidates("AB").len());
        assert!(candidates("ab").starts_with(&["abandon", "ability", "able"]));
        assert!(candidates("zz").is_empty());
    }

    #[test]
    fn the_next_letters_are_those_the_candidates_go_on_with() {
        assert_eq!(next_letters(""), ('a'..='z').filter(|c| *c != 'x').collect::<Vec<_>>());
        assert_eq!(next_letters("abando"), vec!['n']);
        // "abandon" is whole; "abandoned" is not in the list, so nothing goes on
        assert_eq!(next_letters("abandon"), Vec::<char>::new());
        // "abando" + "n" is the only way on from "abando"
        let after_ab = next_letters("ab");
        assert!(after_ab.contains(&'a') && after_ab.contains(&'i') && after_ab.contains(&'o'));
        assert!(after_ab.windows(2).all(|w| w[0] < w[1]), "sorted and once each");
    }

    #[test]
    fn a_whole_word_goes_on_only_where_a_longer_word_begins_with_it() {
        // derived from the list, so the test does not guess which words it holds
        let extended: Vec<&str> = words()
            .iter()
            .copied()
            .filter(|w| words().iter().any(|other| other.len() > w.len() && other.starts_with(w)))
            .collect();
        assert!(!extended.is_empty(), "the list has words that begin with other words");
        for w in &extended {
            assert!(!next_letters(w).is_empty(), "{w} begins a longer word");
            assert!(candidates(w).len() >= 2);
        }
        for w in words().iter().filter(|w| !extended.contains(w)) {
            assert_eq!(next_letters(w), Vec::<char>::new(), "{w} begins no longer word");
            assert_eq!(candidates(w), vec![*w]);
        }
    }

    #[test]
    fn is_word_reads_without_regard_to_case_or_space() {
        assert!(is_word("Zoo"));
        assert!(is_word(" zoo "));
        assert!(!is_word("zoos"));
        assert!(!is_word(""));
    }

    #[test]
    fn a_mnemonic_has_twelve_or_twenty_four_known_words() {
        let twelve = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
        assert!(are_words(twelve));
        assert!(!are_words("abandon abandon"));
        assert!(!are_words(
            "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon zoos"
        ));
    }

    #[test]
    fn every_letter_but_x_begins_a_word() {
        // a fact of the list: no English BIP-39 word begins with an x, so a keyboard that
        // offers the first letter of a word shows 25 letters it may take and one it may not
        for c in 'a'..='z' {
            let s = c.to_string();
            assert_eq!(!candidates(&s).is_empty(), c != 'x', "letter {c}");
        }
        assert_eq!(next_letters("").len(), 25);
        assert!(!next_letters("").contains(&'x'));
    }

    #[test]
    fn a_prefix_no_word_begins_with_matches_nothing_and_offers_no_letter() {
        assert!(candidates("qq").is_empty());
        assert_eq!(next_letters("qq"), Vec::<char>::new());
    }
}
