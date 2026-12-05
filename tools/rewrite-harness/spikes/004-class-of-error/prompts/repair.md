# Repair task
Your previous conversion of `{{source_path}}` failed verification. Fix every listed problem. Each reported failure is one instance of a class of mistakes: a test stops at its first failure, so the same mistake is usually present on other lines of the file. Before answering, find every other line with the same mistake (the same undefined name, the same missing `namespace=`, the same wrong argument) and fix them all in this reply. Change nothing else: do not add or remove tests, do not reorder them, do not change expected values.

# Problems reported by the verifier
{{feedback}}

# Your previous output
```robotframework
{{candidate}}
```

# Source contract (must hold in your output)
{{contract}}

# Source file
```python
{{source}}
```

# Keyword catalogue (the only keywords you may use)
{{keywords}}

# Output
Return the full corrected `.robot` file only. No markdown fences. No commentary.
