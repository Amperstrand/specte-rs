# Task
Convert the pytest/unittest file `{{source_path}}` into ONE Robot Framework suite file.

# Hard rules
1. One test case per source test, in the same order. Test case naming: {{name_rule}}
2. Every source assertion becomes an assertion keyword (`Should Be Equal`, `Should Be True`, `Should Contain`, `Should Not Be Equal`, `Length Should Be`, ...). Keep every expected value exactly as written.
3. `pytest.raises(E)` / `self.assertRaises(E)` becomes `Run Keyword And Expect Error    <pattern containing E>    <the call>`.
4. Keep pytest/unittest markers as `[Tags]`.{{extra_tags_rule}}
   - `skip` / `skipif` / `skipUnless` -> tag `robot:skip`
   - `xfail` / `expectedFailure` -> tags `xfail` and `robot:skip`
5. The device is driven ONLY through the keyword library `SpecterSim` (its own section of the catalogue): `Library    SpecterSim` in *** Settings ***, then `Query`, `Query Hex`, `Send To Display`, `Receive From Device`. Never import `util.controller`, never call `sim.query` through `Evaluate` or `__import__`. `Evaluate` is for bitcoin objects only (embit descriptors, PSBTs), with the modules it needs named in its `modules` argument (`Evaluate    Descriptor.from_string(${d1})    modules=embit.descriptor`); never `__import__`. Every other catalogue keyword belongs to the library named in its section header: import each library you use (`Library    Collections`); BuiltIn needs no import.{{library_hint}}
6. Sections in this order: `*** Settings ***`, `*** Variables ***` (optional), `*** Test Cases ***`, `*** Keywords ***` (optional). Separate cells with four spaces. One keyword call per line. Indent test body lines with four spaces.
7. Strings with leading or trailing spaces: write one `${SPACE}` per space directly next to the text, with no separator spaces inside (`${SPACE}${SPACE}Hello World${SPACE}`); the empty string is `${EMPTY}`. Returned values need an assignment: `${result}=    My Keyword    arg`, then `Should Be Equal    ${result}    expected`.
8. Numbers and compound values: a bare `2` is the string `2` in Robot. Pass numbers as `${2}`, `${3.5}`, `${-1}`; pass lists and dictionaries inline as `${{[1, 2]}}` and `${{{'a': 1}}}`.
{{context_block}}
# Keyword catalogue (the only keywords you may use)
{{keywords}}

# Examples of the expected style
{{golden_block}}

# Source contract (extracted mechanically from the source; every item must hold in your output)
{{contract}}

# Source file
```python
{{source}}
```

# Output
Return only the contents of the `.robot` file. Start with `*** Settings ***`. No markdown fences. No commentary.
