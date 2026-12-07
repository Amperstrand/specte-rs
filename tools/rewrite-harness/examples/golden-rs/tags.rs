//! Port of `tags.py`: same names, same behaviour, the unit tests ported below.

/// Maximum number of tags `top_tags` keeps by default.
pub const MAX_TAGS: usize = 3;

/// Lowercase, keep ascii letters and digits, everything else becomes one dash.
pub fn slugify(text: &str) -> String {
    let mut out = String::new();
    for ch in text.to_lowercase().chars() {
        if ch.is_alphanumeric() && ch.is_ascii() {
            out.push(ch);
        } else if !out.is_empty() && !out.ends_with('-') {
            out.push('-');
        }
    }
    out.trim_matches('-').to_string()
}

/// The first `limit` non-empty tags in order, duplicates dropped.
pub fn top_tags(tags: &[String], limit: usize) -> Vec<String> {
    let mut seen: Vec<String> = Vec::new();
    for tag in tags {
        let tag = tag.trim();
        if !tag.is_empty() && !seen.iter().any(|s| s == tag) && seen.len() < limit {
            seen.push(tag.to_string());
        }
    }
    seen
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_slugify_basic() {
        assert_eq!(slugify("Hello World"), "hello-world");
        assert_eq!(slugify("  --A--B--  "), "a-b");
        assert_eq!(slugify("!!!"), "");
    }

    #[test]
    fn test_slugify_drops_non_ascii() {
        assert_eq!(slugify("Grüße"), "gr-e");
    }

    #[test]
    fn test_slugify_never_starts_or_ends_with_a_dash() {
        for text in ["-a-", " - ", "a b", ""] {
            let result = slugify(text);
            assert!(!result.starts_with('-'));
            assert!(!result.ends_with('-'));
        }
    }

    #[test]
    fn test_top_tags_keeps_order_and_drops_duplicates() {
        let tags = ["b", " a ", "b", ""].map(String::from);
        assert_eq!(top_tags(&tags, MAX_TAGS), vec!["b".to_string(), "a".to_string()]);
    }

    #[test]
    fn test_top_tags_respects_limit() {
        let tags = ["x", "y", "z"].map(String::from);
        assert_eq!(top_tags(&tags, 2).len(), 2);
    }

    #[test]
    fn test_top_tags_default_limit_is_max_tags() {
        assert_eq!(MAX_TAGS, 3);
        let tags = ["p", "q", "r", "s"].map(String::from);
        assert_eq!(top_tags(&tags, MAX_TAGS).len(), MAX_TAGS);
    }
}
