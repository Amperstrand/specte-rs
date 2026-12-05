# Task
Port the Python module `{{source_path}}` and its tests into ONE Rust source file (`{{target_path}}`).

# Hard rules
1. Same names: `def foo` -> `fn foo`, `def _bar` -> `fn _bar`, `CONST = 16` -> `pub const CONST: u16 = 16;`, `class Thing` -> `struct Thing` or `enum Thing`. Make a function `pub` when other modules or the tests use it; otherwise keep it private.
2. Mirror the behaviour exactly: same arithmetic and operator precedence (`//` is integer division, `%` keeps the sign of the divisor), same comparisons, same short-circuit order, same error cases. Python integers are unbounded: pick the smallest width that cannot overflow and say so in a short comment.
3. Where Python raises an exception, return `Result<_, _>` or `Option<_>`, or panic only for programmer errors.
4. Keep pure functions pure. A function that reads or writes module-level state, files, hardware or the network keeps that boundary in one small function so the logic around it stays testable.
5. Tests: each `def test_x(self)` becomes `#[test] fn test_x()` inside `#[cfg(test)] mod tests`. `self.assertEqual(a, b)` -> `assert_eq!(a, b)`, `assertTrue(x)` -> `assert!(x)`, `assertFalse(x)` -> `assert!(!x)`, `assertIsNone(x)` -> `assert!(x.is_none())`, `self.fail("msg")` -> `panic!("msg")`, a `with self.assertRaises(E): f(x)` block -> `assert!(f(x).is_err())`. Keep every input and every expected value exactly. Python `bytes` -> `&[u8]` or `Vec<u8>`, `str` -> `&str` or `String`.
6. A test that patches module state or hardware so that it cannot be ported without changing what it checks: do not invent a weaker test. Write `// rw-omit: <test name>: <one-line reason>` at the top of the file instead.
7. Dependencies: std only, plus these crates if needed: {{rust_deps}}. Edition {{rust_edition}}. Short doc comments on public items, nothing else.

# Verification (mechanical; nobody reads your output before these run)
- `cargo check`, then `cargo test`: every `#[test]` must pass.
- Every function, class and constant of the module must exist in your file; every test must exist or be declared omitted.
- {{differential_note}}
{{context_block}}
# Examples of the expected style
{{golden_block}}

# Source contract (extracted mechanically from the source; every item must hold in your output)
{{contract}}

# Source module
```python
{{source}}
```

{{tests_block}}

# Output
Return only the contents of the `.rs` file. No markdown fences. No commentary.
