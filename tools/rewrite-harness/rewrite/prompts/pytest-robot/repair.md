# Repair task
Your previous conversion of `{{source_path}}` failed verification. Fix every listed problem. Change nothing else: do not add or remove tests, do not reorder them, do not change expected values.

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
