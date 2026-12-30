# Standing research mission (as given by the owner on 2026-12-06)

## How it is used

Written by the Hermes session of the night window of 2026-12-06. The mission text
below is the owner's, unchanged.

- **The registry is `docs/research/registry.json`.** One entry per paper, tool or page,
  nine experiments (`EXP-A` to `EXP-I`), the open questions and the follow-ups. Read it
  with `python3 tools/research_registry.py summary`; `check` validates it.
- **Each wake takes one bounded step.** A wake of a window note under `docs/windows/`,
  or any later session that works on this mission: read the registry first, take ONE
  open item by priority, do one bounded step, write the evidence under
  `docs/research/`, raise the entry's `status` only together with the evidence, update
  the registry, commit.
- **Established knowledge against hypotheses.** `status` says how far an entry was
  taken (listed, metadata-verified, abstract-read, full-text-read, artifact-inspected,
  reproduced); `basis` says where its statements come from; `applicability` is a
  hypothesis until an experiment records evidence. A paper's own numbers are the
  authors' claims until we reproduce them.
- **Nothing is investigated twice.** `prior_research_in_repo` in the registry lists the
  digests already on `main` and the work of the OpenCode lanes (the ai-testing branch,
  the generative-migration worktree, the improvement backlog), each with its subject.
- **No physical hardware.** Everything here runs on simulators, read-only clones and
  synthetic wallet data. External projects are read, never written to.

### Order of the experiments

The owner asked for A to F to be prioritised by the state of the project. The order
chosen on 2026-12-06, with the reason:

| priority | experiment | why here |
|---|---|---|
| 1 | `EXP-A` function contracts from the legacy calls during the stories | no model calls; uses the gate's existing `legacy_sim` run |
| 2 | `EXP-E` amplify one story, measure coverage and mutants killed | no model calls if the amplification is mechanical; needs a mutation tool for Rust (none installed on 2026-12-06) |
| 3 | `EXP-C` typed skeleton before the model; `EXP-G` evaluation protocol after TRACTOR | both compare against the harness that already exists |
| 4 | `EXP-B` transfer one semantic story; `EXP-H` Bitcoin differential | need read-only clones of the other wallets and the BIP vectors |
| 5 | `EXP-D` harness against adversarial agents | costs model calls; one unit |
| 6 | `EXP-F` small feature model; `EXP-I` compatibility profile and upstream changes | wait on `EXP-B`'s canonical story and on reading |

### Rules for a wake that works on this mission

- Never write into `$HOME/src/specter-diy`, into another lane's worktree, or into a
  file that judges the work (`tools/gate.sh`, `tools/supervisor.py`,
  `tools/validate_spec.py`, `tools/compile_spec.py`, `tools/gen_robot.py`,
  `python/specter_harness/`). Propose such a change as a PR.
- Work in your own worktree. Stage by explicit path. English only. No phone numbers or
  addresses in anything committed.
- A statement about a paper cites the section or the page read; a number we measured
  cites the command and the file it is in.

## The mission as given by the owner

# Standing research mission: Automated software migration, generative verification and software product-line engineering

## Context

Specte-rs is evolving from a Rust port of Specter-DIY into an experimentally validated methodology for migrating legacy firmware.

The long-term objective is a shared native Rust Bitcoin signing platform with application profiles informed by Specter-DIY, SeedSigner and Krux.

Specter-DIY remains the primary implementation target.

We have identified substantial academic and industrial research addressing many of the problems we are currently solving.

Your mission is to assimilate this research into the existing project, identify techniques we can reuse, and experimentally determine which approaches accelerate implementation or improve correctness.

Do not merely summarize academic papers. Convert useful findings into bounded engineering experiments, reusable tools and persistent work units.

Continue genuine firmware implementation alongside this research.

No physical hardware operations until separately authorized.

## Research track 1: Repository-level program translation

Study:

- Program Skeletons for Automated Program Translation, PLDI 2025:
  https://arxiv.org/abs/2504.07483

- Scalable, validated code translation of entire projects using large language models, PLDI 2025:
  https://www.amazon.science/publications/scalable-validated-code-translation-of-entire-projects-using-large-language-models

- Reproducible artifact:
  https://zenodo.org/records/15242640

- AlphaTrans:
  https://arxiv.org/abs/2410.24117
  https://github.com/Intelligent-CAT-Lab/AlphaTrans

- FLOURINE:
  https://arxiv.org/abs/2405.11514

- Syzygy:
  https://arxiv.org/abs/2412.14234
  https://syzygy-project.github.io/

- RustPrint:
  https://arxiv.org/abs/2605.14634

- Reboot:
  https://arxiv.org/abs/2606.27122

- ACToR:
  https://arxiv.org/abs/2510.03879

- SACTOR:
  https://aclanthology.org/2026.acl-long.28/

Investigate architecture extraction, program skeletons, dependency-ordered translation, typed intermediate representations, dynamic observations, localized equivalence tests, mechanical generation and adversarial verification agents.

Compare these approaches with the existing rewrite harness.

Identify what can be mechanically generated before invoking an LLM.

## Research track 2: DARPA TRACTOR

Study:

https://www.darpa.mil/research/programs/translating-all-c-to-rust

https://www.ll.mit.edu/r-d/projects/translating-all-c-rust-tractor-benchmarks

https://github.com/DARPA-TRACTOR-Program/PUBLIC-Test-Corpus

https://arxiv.org/abs/2609.25121

Investigate the evaluation methodology.

Pay particular attention to independent holdout tests, functional equivalence, memory safety, idiomatic Rust, maintainability, translation cost and reproducibility.

Determine whether we can establish an analogous benchmark for MicroPython firmware migration.

Investigate the research groups and tools participating in this programme.

## Research track 3: Observation-based testing and test amplification

Study:

- Meta TestGen-LLM:
  https://arxiv.org/abs/2402.09171

- Observation-Based Unit Test Generation at Meta:
  https://2024.esec-fse.org/details/fse-2024-industry/17/Observation-based-unit-test-generation-at-Meta

- DSpot:
  https://arxiv.org/abs/1811.08330

- Pynguin:
  https://pynguin.readthedocs.io/

- Randoop:
  https://randoop.github.io/randoop/publications.html

- CrossHair:
  https://github.com/pschanely/CrossHair

- Hypothesis:
  https://hypothesis.readthedocs.io/

Investigate automatically instrumenting the legacy firmware during existing Robot Framework user stories.

Extract function calls, input/output observations, exceptions and relevant state changes.

Convert suitable observations into candidate function-level regression tests.

Investigate automatically amplifying existing stories through input mutation, sequence mutation, boundary values and additional assertions.

Keep generated tests independent from the implementation agents where practical.

Measure coverage and mutation detection rather than test count alone.

## Research track 4: GUI ripping and state-machine discovery

Study:

- GUI Ripping:
  https://www.cs.umd.edu/~atif/papers/MemonWCRE2003-abstract.html

- Event-Flow Model of GUI-Based Applications:
  https://www.cs.umd.edu/~atif/pubs/MemonSTVR2007-abstract.html

- Sapienz:
  https://discovery.ucl.ac.uk/id/eprint/1508043/

- Stoat:
  https://doi.org/10.1145/3106237.3106298

- APE:
  https://dblp.org/rec/conf/icse/GuSMC0YZLS19.html

- GPTDroid:
  https://doi.org/10.1145/3597503.3639180

- DroidAgent:
  https://github.com/coinse/droidagent

- AALpy:
  https://github.com/DES-Lab/AALpy

Investigate how these methods can augment the current crawler.

Prioritize semantic state refinement, transition-pair coverage, meaningful input generation, efficient sequence exploration and counterexample minimization.

Do not replace deterministic exploration with expensive LLM inference for every action.

## Research track 5: Software product-line engineering

Study the disciplines of extractive software product-line adoption, variability mining, feature location, commonality analysis and feature modelling.

References:

https://www.cs.cmu.edu/~ckaestne/pdf/tse_fm.pdf

https://but4reuse.github.io/

https://link.springer.com/article/10.1007/s10664-021-10104-3

https://doi.org/10.1007/s10664-024-10516-x

https://www.sciencedirect.com/science/article/pii/S0164121220300868

https://featureide.github.io/

Investigate extracting a shared capability model from Specter-DIY, SeedSigner and Krux.

Identify common Bitcoin functionality, differing UX workflows, hardware requirements and intentional security-policy differences.

Determine whether valid product configurations and their applicable tests can eventually be generated from a feature model.

Do not build speculative product-line infrastructure before proving useful reuse in Specte-rs.

## Research track 6: Cross-application test transfer

This is particularly important.

Study:

- CraftDroid:
  https://ics.uci.edu/~seal/projects/craftdroid/index.html

- MigratePro:
  https://doi.org/10.1145/3650212.3680327

- Intention-Based GUI Test Migration:
  https://doi.org/10.1145/3728978

- Automated Test Transfer across Android Apps using LLMs:
  https://doi.org/10.1145/3728975

- Semantic matching in GUI test reuse:
  https://link.springer.com/article/10.1007/s10664-023-10406-8

Investigate whether canonical semantic user stories can be automatically transferred between hardware wallets.

Begin with mnemonic recovery, fingerprint calculation, xpub export and address verification.

For a selected workflow:

1. Establish the source application behaviour.
2. Extract the semantic intention.
3. Identify a candidate equivalent workflow in another application.
4. Generate the target-specific actions.
5. Verify equivalent outputs against an independent oracle.
6. Record intentional differences and unsupported capabilities.
7. Generate appropriate Robot Framework tests.

Distinguish event similarity from actual functional equivalence.

Preserve profile-specific security requirements.

## Research track 7: Bitcoin differential verification

Study:

https://github.com/bitcoinfuzz/bitcoinfuzz

https://opensats.org/projects/bitcoinfuzz

https://github.com/oss-garage/fuzzamoto

https://github.com/C2SP/wycheproof

https://github.com/bitcoin/bips

https://github.com/rust-bitcoin/rust-bitcoin

https://github.com/diybitcoinhardware/embit

Investigate adopting a common adapter interface for testing the original wallets and Rust implementation against generated synthetic Bitcoin fixtures.

Identify potentially shared dependencies between the original implementations.

Do not treat agreement between implementations using the same underlying library as independent verification.

Use independent standards vectors, differential fuzzing, mutation testing and metamorphic properties.

Use exclusively synthetic wallet data.

## Research track 8: Real-world migration projects

Study:

https://github.com/uutils/coreutils

https://github.com/pydantic/pydantic-core

https://arxiv.org/abs/2604.11518

https://docs.aws.amazon.com/transform/latest/userguide/transform-app-mainframe-workflow.html

Investigate how mature migrations manage compatibility, upstream synchronization, intentional divergence, regression testing and new functionality.

Consider whether Specte-rs could eventually maintain a strict legacy compatibility profile alongside explicitly approved extensions.

Investigate automated upstream-change analysis.

Do not automatically integrate upstream changes without verification.

## Initial experiments

Prioritize the following experiments according to current project state:

A. Generate function-level Rust test contracts from actual legacy Robot Framework execution traces.

B. Transfer one semantic user story between Specter-DIY and another reference wallet.

C. Mechanically generate a typed Rust skeleton for one bounded subsystem.

D. Compare the current rewrite harness against adversarial translation and verification agents.

E. Automatically amplify an existing acceptance test and measure additional coverage and mutation detection.

F. Establish a small feature model that identifies which semantic tests apply to each profile.

Use existing project infrastructure wherever possible.

## Research methodology

For each paper or tool, record:

- Title, authors and publication date.
- Publication venue or preprint status.
- Source and artifact links.
- Evaluated language pairs and software domains.
- Benchmark size and experimental methodology.
- Reported findings.
- Assumptions and limitations.
- Applicability to Specte-rs.
- Concrete experimental proposal.
- Reproducibility status.
- Expected implementation benefit.

Do not confuse paper claims with independently reproduced results.

Where an artifact is available, inspect it and attempt bounded reproduction when worthwhile.

Compare methods using equivalent inputs, budgets and verification criteria.

## Persistent research memory

Integrate findings into the actual Hermes wake mechanism and existing research backlog.

Avoid duplicating prior research.

Maintain a registry of:

- Papers investigated.
- Tools investigated.
- Experiments proposed.
- Experiments completed.
- Techniques adopted.
- Techniques rejected.
- Remaining questions.
- Follow-up research.

Each completed experiment should produce durable evidence, commands and measurements.

Ensure future agents can distinguish established knowledge from hypotheses.

## Long-term research question

Can we construct a reusable firmware migration system that combines:

- Static architecture extraction.
- Dynamic behavioural discovery.
- Semantic test transfer.
- Software product-line engineering.
- Mechanical code generation.
- Established Rust library reuse.
- LLM-based implementation.
- Independent differential and formal verification.
- Autonomous continuous improvement.

Use Specter-DIY as the primary practical case study.

SeedSigner and Krux provide additional independent reference applications, not immediate competing porting targets.

Prioritize actual working firmware over framework expansion.

Whenever research identifies a method that could replace repeated manual or AI-generated work, investigate it through a bounded measurable experiment.

The objective is not to collect papers. The objective is to make the migration increasingly automatic, independently verifiable and reusable.
