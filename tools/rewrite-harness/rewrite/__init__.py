"""rewrite-harness: a contract-gated, ledger-driven rewrite harness for cheap LLMs.

The model proposes; the contract disposes. A unit (one source test file) is
converted by a cheap model, then checked by mechanical gates (Robot dryrun,
contract parity, style, optional run). Failures are fed back verbatim as a
repair prompt. Every attempt is a ledger event, so runs resume for free and
prompt/model variants compare as tables, not memories.
"""

__version__ = "0.1.0"
