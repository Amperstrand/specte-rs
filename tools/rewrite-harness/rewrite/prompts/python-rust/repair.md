# Repair task
Your port of `{{source_path}}` failed verification. Fix every listed problem. Change nothing else: do not drop functions, tests or constants, do not change expected values, do not weaken a test.

# Problems reported by the verifier
{{feedback}}

# Your previous output
```rust
{{candidate}}
```

# Source contract (must hold in your output)
{{contract}}

# Source module
```python
{{source}}
```

{{extra_sources}}

# Output
Return the full corrected `.rs` file only. No markdown fences. No commentary.
