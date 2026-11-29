# Coaching model evaluator

This directory is an evaluation harness, not a shipping tutor. It sends the provider-neutral coaching requests exported by the app to pinned GGUF models on a Mac, validates the returned `ModelCoachingTurn`, and creates blinded human-review artifacts. The ChessTutor target does not import or invoke these tools.

All downloaded models, runtime builds, corpus exports, raw generations, hidden-set results, review keys, and scores live under the ignored `.coaching-eval/` directory. Do not copy credentials or artifacts into this directory or source control.

## Requirements

- Python 3.9 or newer; the harness uses only the standard library.
- Xcode, XcodeGen, and the `iPad (A16)` simulator for corpus export.
- llama.cpp tag `b10516` at source commit `b95502ba9aa0eb73a2f4fc8878d7fbe6a847a0b9`, with `llama-server` built at `.coaching-eval/runtime/b10516/bin/llama-server`.
- Enough local disk space for the selected GGUF candidates.

The runtime settings are fixed in `runtime.json`: 8192 context tokens, at most 256 output tokens, temperature 0.2, top-p 0.9, and seeds 1103, 2207, and 3301. Do not change that file during a comparison round.

## Hosted coaching quality benchmark

### Repeat the current local coach's regression evaluation

```bash
./scripts/run_coaching_regressions.sh
```

This evaluates the exact default model/prompt configuration used by the local app launcher, pinned by `benchmark/configs/astra-experience-v7-low.json`. A PR integration test launches the dev script with fake external commands and checks its actual server configuration against this candidate. Explicit app configuration overrides are not silently followed: use `--candidate path/to/pinned-candidate.json` to evaluate a different configuration.

The command requires a clean committed checkout, exports inputs from the production Swift rules/request builder on **ChessTutor Coaching Smoke**, and reads the existing Keychain credential without displaying it. Override the simulator with `CHESS_TUTOR_REGRESSION_DESTINATION` if needed. It uses the repository `.venv`; `CHESS_TUTOR_EVAL_PYTHON` can select another installed Python.

It first reuses or obtains the existing judge qualification, then runs two sensitivity gates: six retained playthrough controls and twenty-two experience-v4 controls, each three times. These checks use the same grading payload and rubric as their suites; expected outcomes are not sent to the judge. The expectations are agent-authored, not human calibration. A failure stops candidate spending and is retained for inspection. Broad qualification and historical scores are unchanged. Saved older experience exports select their compatible older controls.

If both gates pass, the selected candidate runs three times on each of three separately reported suites, experience first:

- **Experience regressions v4:** thirteen probes covering factual claims, acknowledging answers, useful achievable goals, appropriate Help/Hint/staged feedback, explaining a terminal draw, quiet-opening tradeoffs, purposeful flank pawns, and calm tone. Includes rule-derived mate-in-one evidence. See below for versioning and the smaller bounded comparison workflow.
- **Playthrough regressions v1:** eight independent development positions covering pawn-defense direction, invented forced defense, concrete development feedback, losing versus favorable captures, a defended-piece answer, and changed-move precedence. These are tuned regression examples, never new holdout evidence. Fresh full-context requests contain the recorded learner events; these eight cases do not replay model conversation history.
- **Frozen benchmark:** 56 development turns, including its existing three-step conversations. The 14 holdout turns remain excluded unless `--include-holdout` is explicitly provided.

Reports retain individual outputs and grades, rubric dimensions, mechanical failures, latency, tokens and dated cost estimates. The top-level `evaluation.json` includes fresh/follow-up timing and repeated-confirmation diagnostics; it binds the corpus source revision and, separately, the executing checkout's revision, dirty status, and Python source-file hashes. It also binds suite/configuration/prompt/judge hashes, sensitivity results, and all report paths. This preserves prompt-generator provenance even when the Python entry point replays older exports. `regression` mode is diagnostic, not a production comparison or an automatic promotion claim. The previous quick/comparison commands below are unchanged.

Default conservative spending cap: **$10**, adjustable with `--max-cost 5`. The durable budget journal reserves a conservative text/schema/context estimate plus the full output cap before each API call and retains reservations when usage is unknown. It adds a 25% premium on uncached input to the frozen price table; this is not an invoice or a guarantee against future provider pricing changes. Compatible qualifications can be reused from `CHESS_TUTOR_BENCHMARK_QUALIFICATION_ROOT`. A qualification renewal is included in this command's cap.

Artifacts are retained at `.coaching-eval/regression/<timestamp>/`. Each suite keeps candidate progress and the existing resumable grading checkpoint. An interrupted candidate run is **not automatically resumed or rerolled**. A completed candidate run with interrupted grading can use the existing `grade --checkpoint` command documented below, with that suite's corpus and paths; inspect the budget before authorizing more calls. Rerunning the launcher creates a new paid evaluation, not a resume. Nothing runs paid models in PR CI or on a schedule automatically.

Model names may be provider aliases; stored configuration hashes cannot prevent an alias changing upstream. Rerunning this command produces fresh dated evidence for detecting that drift. Do not transfer a prior prompt's quality score to a new configuration.

### Later-game development probes

`CoachingLaterGameBenchmarkTests` extends the recorded game to move 46 and exports a **separate** eight-case corpus: a losing queen trade, a winning rook capture, king activity, a passed pawn, promotion with check, a mating-net Help request, staged mate, and staged stalemate. These are independent full-context requests, not an adaptive learner journey or held-out promotion evidence. Each request includes the actual complete move history and is built by the production Swift rules/request builder. Judge-only facts are not injected into the candidate prompt.

To export on a clean committed checkout, choose a new empty output directory and run:

```bash
COACHING_LATER_GAME_BENCHMARK_OUTPUT_DIR="$PWD/.coaching-eval/later-game/my-run/corpus" \
COACHING_QUALITY_BENCHMARK_SOURCE_SHA="$(git rev-parse HEAD)" \
  xcodebuild test -quiet -project ChessTutor.xcodeproj -scheme ChessTutor \
    -destination 'platform=iOS Simulator,name=ChessTutor Coaching Smoke' \
    -only-testing:ChessTutorTests/CoachingLaterGameBenchmarkTests
```

The export uses the existing eight-case playthrough regression format. The `run`, `grade`, and `report` commands below accept this corpus with `--mode regression` and a pinned candidate such as `configs/astra-discovery-v2-low.json`; they run three repetitions and keep every response/grade. Unlike `run_coaching_regressions.sh`, those direct CLI commands have **no spending cap**: use `BudgetedClient` for a capped orchestration. The November 4 later-game run retains its exact bounded script, hashes, journal, and evidence under `.coaching-eval/later-game/20261104/`. The current three-suite launcher does not also run this full later-game corpus; the mating-goal and staged-stalemate positions are reused in the experience suite.

### Existing benchmark comparisons

The current hosted coach has a separate production-shaped benchmark for comparing a model, reasoning settings, system prompt, or deterministic user-prompt compiler. The simplest development run is:

```bash
./scripts/run_coaching_quality_benchmark.sh quick
```

The v2 judge reference contains 20 absolute judgments and 10 pairwise preferences. Its provenance may record either a named human review or a named delegated agent review with the actual review date. Delegated agent judgments are provisional references, not human scores or human approval; both reviewed states may qualify the judge, while `pending` always fails closed. Inspect the exact pinned set in the local study desk:

```bash
./scripts/review_judge_references.sh
```

The launcher uses the repository `.venv` when present and otherwise uses `python3`; Flask is pinned in the root `requirements.txt`. It binds only to `127.0.0.1` and makes no provider or model calls. The app reads the exact reference set pinned by `benchmark/configs/judge-v2.json`, while edits, decisions, and notes remain only in browser local storage under that reference file's SHA-256. Use **Copy review summary** after reviewing all 30 cases and paste the result into Codex. This does not modify `judge-reference-v2.json` or record provenance: those remain separate, explicit follow-up steps. The checked-in review was delegated to GPT-6 Astra by Jason Crawford and is rendered explicitly as agent-reviewed and provisional. For a validation-only launch with no browser or listening server, run `./scripts/review_judge_references.sh --no-open --check`.

The dependency-free browser state logic is exercised directly with `node Tools/CoachingEval/tests/test_benchmark_review_core.js`, and the real DOM controller/filter integration with `node Tools/CoachingEval/tests/test_benchmark_review_controller.js`; `test_benchmark_review_app.py` runs both commands as part of the existing Python CI discovery path.

The script reads `ChessTutor-CoachingEval-OpenAI` from Keychain, ensures the pinned automatic judge has a compatible qualification from the last 30 days, exports a fresh 70-turn corpus from Swift, runs the production configuration, and writes an ignored report beneath `.coaching-eval/benchmark/runs/<timestamp>/report/summary.md`. It never places the key in a command argument or artifact. Qualification happens before corpus export or candidate inference, so an unqualified judge cannot waste a candidate run.

The convenience benchmark script grades with
`runs/<timestamp>/grading-checkpoint.json` alongside the `grades` directory.
On INT/TERM it stops its owned work and preserves all existing corpus,
candidate, and checkpoint evidence, including partial candidate/export files.
Interruption or a grading failure prints the saved paths; a grading failure
does not attempt a report without completed grades. Use the explicit
`grade --checkpoint` instructions below to resume the same frozen grading run,
then run `report` after grading succeeds. Rerunning the convenience script
creates a **new run**, not a resume. An interrupted export or candidate run
may be incomplete; grade checkpointing does not resume candidate generation.

The benchmark defaults are `configs/judge-v4.json` (GPT-6 Astra at low reasoning with `judge-v3.md`), `pricing-v2.json` (dated 2026-09-06), and `configs/production-v2.json`. The production wrapper still pins the unchanged live Sol model configuration; only its benchmark identity and pricing version are updated. Every additional candidate wrapper must use the same `openai-2026-09-06` pricing version. Previous judge, prompt, pricing, and production-wrapper versions remain immutable for replaying earlier runs. The new judge uses the same provisional agent-reviewed references and unchanged qualification thresholds; publishing the configuration is not itself qualification or model-promotion approval.

The judge distinguishes accurate words from a useful teaching step: an unnecessary danger scan in an obviously safe opening, or a capture hunt with no possible capture, scores poorly on coaching judgment even when a negative-answer button exists. This alone is not a severe chess error. Genuine danger questions and feedback on the child's newest move remain useful. This criterion was added after a live diagnostic showed that a reference-qualified judge was still too generous toward ritualized opening scans; qualification does not replace inspection of real outputs.

Compare one or more candidate configuration files against production with three repetitions per case:

```bash
./scripts/run_coaching_quality_benchmark.sh comparison path/to/candidate.json
```

Holdout cases require an explicit opt-in:

```bash
./scripts/run_coaching_quality_benchmark.sh comparison --include-holdout path/to/candidate.json
```

Before a paid matrix, use the five-turn diagnostic smoke. It is always marked ineligible for promotion:

```bash
./scripts/run_coaching_quality_benchmark.sh comparison --smoke path/to/candidate.json
```

Each phase can also be run directly:

```bash
python3 -m Tools.CoachingEval.benchmark.cli qualify \
  --judge Tools/CoachingEval/benchmark/configs/judge-v4.json \
  --pricing Tools/CoachingEval/benchmark/pricing-v2.json \
  --artifact-root .coaching-eval/benchmark/qualifications

python3 -m Tools.CoachingEval.benchmark.cli run \
  --corpus .coaching-eval/benchmark/corpus/<export> --mode comparison \
  --candidate Tools/CoachingEval/benchmark/configs/production-v2.json \
  --candidate path/to/candidate.json \
  --pricing Tools/CoachingEval/benchmark/pricing-v2.json \
  --output .coaching-eval/benchmark/runs/<run>/candidates

python3 -m Tools.CoachingEval.benchmark.cli grade \
  --run .coaching-eval/benchmark/runs/<run>/candidates \
  --corpus .coaching-eval/benchmark/corpus/<export> \
  --judge Tools/CoachingEval/benchmark/configs/judge-v4.json \
  --pricing Tools/CoachingEval/benchmark/pricing-v2.json \
  --qualification .coaching-eval/benchmark/qualifications/<qualification>/qualification.json \
  --checkpoint .coaching-eval/benchmark/runs/<run>/grading-checkpoint.json \
  --output .coaching-eval/benchmark/runs/<run>/grades

python3 -m Tools.CoachingEval.benchmark.cli report \
  --run .coaching-eval/benchmark/runs/<run>/candidates \
  --grades .coaching-eval/benchmark/runs/<run>/grades \
  --pricing Tools/CoachingEval/benchmark/pricing-v2.json \
  --output .coaching-eval/benchmark/runs/<run>/report
```

`report` is entirely offline and can regenerate a report from frozen responses and grades. Reports keep quality separate from operations: they show mechanical validity, provider failures grouped by category and bounded HTTP status, severe errors, each of the six rubric dimensions, strong-response rate, pairwise wins/losses/ties, p50/p90 latency, candidate token cost, current-run judge overhead, and qualification cost as a separate historical expense. Ordinary grade runs do not repeat the 20-case qualification. The Pareto frontier includes configurations not dominated simultaneously on strong-response rate, severe errors, p90 latency, and candidate cost; there is deliberately no opaque combined score.

The optional `grade --checkpoint PATH` saves validated absolute and pairwise
judgments after each paid call. If grading fails or is interrupted, explicitly
run the **same grade command** again, with the same checkpoint path, frozen run,
corpus, judge, pricing, qualification, and output path. The completed output
directory must not already exist. Do not restart candidate generation, change
inputs, delete the checkpoint, or select a new checkpoint to obtain better
scores: completed judgments, including low scores, are final. Without this
option grading retains its previous all-or-nothing behavior.

Resume rechecks that the exact qualification is still accepted, compatible,
and unexpired; an expired or changed certificate cannot resume this ledger.
Changed bindings, corrupt or invalid cached grades, symlinked checkpoint paths,
and a concurrent writer fail before any paid call. Keep the checkpoint outside
the grade output directory, on a local macOS/Linux filesystem supporting
advisory locks and atomic rename. The adjacent `.lock` file is intentionally
retained; a process exit or crash releases its lock, so do not delete it to
bypass an active writer.

Original successful-call latency, usage, and cost are retained. Failed attempts
are kept and added to the eventual successful judgment's metrics. A call left
in flight by interruption may already have been billed: resume records one
unknown-accounting failed attempt before issuing a new call. Its true latency,
tokens, and cost cannot be reconstructed, so aggregate accounting remains
incomplete and total cost stays null, never zero. There are no automatic
retries or qualification calls during grading. Checkpoints contain sanitized
attempt status/metrics and validated outputs, not credentials, provider errors,
or response IDs. See the operational note in
[`docs/reports/2026-09-06-benchmark-readiness.md`](../../docs/reports/2026-09-06-benchmark-readiness.md).

To test a new prompt or model, copy `CoachingServer/configs/production-v1.json`, change only the intended fields, then copy the benchmark candidate wrapper and pin the new model-configuration SHA-256. To test a new deterministic user-prompt generator, add a named entry to `PROMPT_GENERATORS` in `CoachingServer/chess_native_compiler.py` plus compiler and benchmark tests; the live server and evaluator share this registry, and configuration files cannot load arbitrary code. Pricing is an immutable, dated estimate: add a new `pricing-v<number>.json` from an official source rather than rewriting an old table.

To promote an interesting production trace into the corpus, copy its game ID from the app's About sheet, filter the retained JSONL as described in `docs/hosted-coaching-server.md`, and reproduce the chosen turn mechanically in `CoachingQualityBenchmarkCorpus.swift`. Add the grader brief separately; never copy the model response into the candidate request or derive the oracle from it. A fixture or grader-brief change creates a new corpus version.

Provider and judge calls are intentionally absent from pull-request CI because they require credentials, cost money, and have variable external latency. CI covers the corpus, contracts, fake providers, qualification gates, aggregation, and command workflow.

## Export the real corpus

From the repository root:

```bash
COACHING_EVAL_OUTPUT_DIR="$PWD/.coaching-eval/corpus/v2" \
COACHING_EVAL_SOURCE_SHA="$(git rev-parse HEAD)" \
xcodebuild test -scheme ChessTutor \
  -destination 'platform=iOS Simulator,name=iPad (A16)' \
  -only-testing:ChessTutorTests/ModelCoachingCorpusExportTests
```

This creates `visible.jsonl`, `hidden.jsonl`, and `corpus-manifest.json`. The exporter refuses to overwrite a nonempty destination. While tuning the prompt, use only `visible.jsonl`; do not inspect or render hidden outputs. Changing the prompt or examples after a hidden run requires a new version and a complete rerun.

## Model artifacts

List the exact candidates:

```bash
python3 Tools/CoachingEval/model_store.py list
```

Fetch and verify one candidate:

```bash
python3 Tools/CoachingEval/model_store.py fetch qwen3-0.6b-q4_0
python3 Tools/CoachingEval/model_store.py verify
```

Or attempt every candidate in manifest order:

```bash
python3 Tools/CoachingEval/model_store.py fetch-all
```

The resolver turns repository `main` into an immutable revision, chooses the exact configured quantization, streams the bytes, and writes an `artifact-manifest.json` with the revision, byte count, and SHA-256. An existing file is reused only when both its size and SHA-256 match. `fetch-all` continues to later accessible models after an access failure, prints one structured outcome per candidate, and exits nonzero if any candidate failed. `HF_TOKEN` is read only for exact HTTPS requests to `huggingface.co` and is never written. Authorization is stripped on every redirect that changes scheme, host, or effective port. Gemma requires prior acceptance of the Gemma Terms and `HF_TOKEN`; missing and rejected credentials produce that direct guidance instead of substituting another model.

## Pin and smoke-test the runtime

After building the exact tag, record the binary's actual `--version` output and SHA-256:

```bash
python3 Tools/CoachingEval/runtime_provenance.py record \
  --server .coaching-eval/runtime/b10516/bin/llama-server \
  --manifest .coaching-eval/runtime/b10516/runtime-manifest.json
python3 Tools/CoachingEval/runtime_provenance.py verify \
  --server .coaching-eval/runtime/b10516/bin/llama-server \
  --manifest .coaching-eval/runtime/b10516/runtime-manifest.json
```

The runner refuses a missing manifest, a source tag/commit mismatch, changed version output, or changed binary hash. First run the deterministic schema preflight, then prove that the pinned server enforces the exact turn contract through its HTTP grammar path:

```bash
python3 Tools/CoachingEval/schema_compat.py
python3 Tools/CoachingEval/schema_compat.py \
  --smoke-server .coaching-eval/runtime/b10516/bin/llama-server \
  --smoke-model .coaching-eval/models/qwen3-0.6b-q4_0/Qwen3-0.6B-Q4_0.gguf \
  --prompt-version tutor-v2 \
  --runtime-manifest .coaching-eval/runtime/b10516/runtime-manifest.json
```

The real pinned-server smoke is mandatory before model comparisons. It adversarially asks for `{}`, inspects the returned content, parses exactly one JSON object, and applies the complete request-aware validator. The unit suite exercises the hook with a fake server, but that is not evidence that a locally built b10516 runtime enforced the grammar.

Persist an ordinary tutor-path audit binding every exact model artifact and both thinking modes to the runtime, schema/grammar, immutable tutor prompt, applied-template suffix, and parsed/strictly validated returned content:

```bash
python3 Tools/CoachingEval/schema_compat.py \
  --smoke-server .coaching-eval/runtime/b10516/bin/llama-server \
  --runtime-manifest .coaching-eval/runtime/b10516/runtime-manifest.json \
  --prompt-version tutor-v2 \
  --audit-model qwen3-0.6b-q4_0=.coaching-eval/models/qwen3-0.6b-q4_0/Qwen3-0.6B-Q4_0.gguf \
  --audit-model qwen3-1.7b-q4_k_m=.coaching-eval/models/qwen3-1.7b-q4_k_m/Qwen3-1.7B-Q4_K_M.gguf \
  --audit-model smollm3-3b-q4_k_m=.coaching-eval/models/smollm3-3b-q4_k_m/SmolLM3-Q4_K_M.gguf \
  --audit-output .coaching-eval/analysis/runtime-template-audit-v4-final.json
```

The audit manifest contains hashes and pass/fail facts, never rendered prompts, model output, or thinking traces.

Persist the distinct adversarial audit as well. It runs `ADVERSARIAL_SMOKE_PROMPT`, which explicitly asks for `{}` with every required field missing, through the same `/apply-template` plus native grammar path for all three models and both modes:

```bash
python3 Tools/CoachingEval/schema_compat.py \
  --smoke-server .coaching-eval/runtime/b10516/bin/llama-server \
  --runtime-manifest .coaching-eval/runtime/b10516/runtime-manifest.json \
  --prompt-version tutor-v2 \
  --audit-model qwen3-0.6b-q4_0=.coaching-eval/models/qwen3-0.6b-q4_0/Qwen3-0.6B-Q4_0.gguf \
  --audit-model qwen3-1.7b-q4_k_m=.coaching-eval/models/qwen3-1.7b-q4_k_m/Qwen3-1.7B-Q4_K_M.gguf \
  --audit-model smollm3-3b-q4_k_m=.coaching-eval/models/smollm3-3b-q4_k_m/SmolLM3-Q4_K_M.gguf \
  --adversarial-audit-output .coaching-eval/analysis/adversarial-schema-smoke-audit-v4-final.json
```

The adversarial manifest records the stimulus and effective-request hashes, HTTP/generation outcomes, and parse/strict-validation facts without retaining returned content or thinking traces. It is evidence that grammar enforcement defeats the hostile missing-fields instruction; the ordinary audit separately proves the real tutor prompt and examples use the expected template shape.

## Run local models

Place the `b10516` binary at the path above, then run visible cases:

```bash
python3 Tools/CoachingEval/run_eval.py local \
  --model qwen3-0.6b-q4_0 \
  --split visible \
  --corpus .coaching-eval/corpus/v2/visible.jsonl \
  --prompt-version tutor-v3
```

After freezing the prompt and examples, run hidden cases once:

```bash
python3 Tools/CoachingEval/run_eval.py local \
  --model qwen3-0.6b-q4_0 \
  --split hidden \
  --corpus .coaching-eval/corpus/v2/hidden.jsonl \
  --prompt-version tutor-v3
```

Use `--mode off` or `--mode bounded` to select one supported thinking mode, `--case t1Entry` for a focused case, and `--repetitions 1` for a smoke test. Without those overrides, the evaluator runs every model-supported mode and all three pinned seeds. The server is bound to an ephemeral `127.0.0.1` port, must pass `/health`, and is stopped in `finally`; a request timeout terminates its process group.

The committed compact-context pilot is selected with:

```bash
python3 Tools/CoachingEval/run_eval.py local \
  --model qwen3-0.6b-q4_0 --split visible \
  --case-list Tools/CoachingEval/pilots/compact-markdown-v1.json \
  --repetitions 1 --corpus .coaching-eval/corpus/v2/visible.jsonl \
  --prompt-version tutor-v3
```

The runner accepts only the exact immutable ten visible IDs in that manifest, in its declared order. It rejects duplicates, missing cases, hidden cases, a reordered manifest, or combining `--case` with `--case-list`.

The 2026-08-29 compact-context round stopped at its pre-inference gate: the six model/mode render-and-tokenize cells for the small `t12UnsupportedEntry` case were 5,104–5,165 tokens, above the fixed 4,000-token compiler budget. The 60-record pilot, full matrix, hidden set, and device run were therefore not performed. `tutor-v4` is the immutable zero-shot compact-context successor: it removes few-shot examples without weakening the evidence or output validators. See `docs/reports/2026-08-29-compact-markdown-coaching-evaluation.md` before starting another comparison.

## Preview the neutral v5 prompts without inference

The neutral v5 prompt compiler has a separate human-approval gate. First export the eight production-shaped examples from Swift into a fresh ignored directory:

```bash
COACHING_NEUTRAL_PREVIEW_DIR="$PWD/.coaching-eval/neutral-prompt-preview/swift" \
xcodebuild test -quiet -scheme ChessTutor \
  -destination 'platform=iOS Simulator,name=iPad (A16)' \
  -only-testing:ChessTutorTests/ModelCoachingNeutralPromptExampleTests
```

Then render the exact system/user conversations through the pinned Qwen3 1.7B chat template and count the rendered tokens:

```bash
python3 Tools/CoachingEval/preview_neutral_prompts.py \
  --source .coaching-eval/neutral-prompt-preview/swift \
  --system-prompt Tools/CoachingEval/prompts/tutor-v5.md \
  --server .coaching-eval/runtime/b10516/bin/llama-server \
  --runtime-manifest .coaching-eval/runtime/b10516/runtime-manifest.json \
  --model .coaching-eval/models/qwen3-1.7b-q4_k_m/Qwen3-1.7B-Q4_K_M.gguf \
  --model-manifest .coaching-eval/models/qwen3-1.7b-q4_k_m/artifact-manifest.json \
  --destination .coaching-eval/neutral-prompt-preview/final
```

Apart from `/health` readiness checks while the local server starts, this command calls only the server's template-rendering and tokenization endpoints. It does not request a completion, import evaluator scoring, or retain a model reply. It writes `preview-manifest.json` plus eight complete logical transcripts under `prompts/`, refuses any existing destination, and fails if a rendered prompt exceeds 2,500 tokens. Review those exact system and user messages before authorizing any model run.

## Preview the chess-native v6 prompts without inference

The chess-native v6 prompt has the same human-approval gate, using its separate Swift export and preview command. Export the eight canonical production-history situations to a fresh ignored directory:

```bash
COACHING_CHESS_NATIVE_PREVIEW_DIR="$PWD/.coaching-eval/chess-native-prompt-preview/swift-export-v2" \
xcodebuild test -quiet -scheme ChessTutor \
  -destination 'platform=iOS Simulator,name=iPad (A16)' \
  -only-testing:ChessTutorTests/ModelCoachingChessNativePromptExampleTests
```

Then apply the pinned Qwen3 1.7B chat template and count tokens, without requesting a model response:

```bash
python3 Tools/CoachingEval/preview_chess_native_prompts.py \
  --source .coaching-eval/chess-native-prompt-preview/swift-export-v2 \
  --system-prompt Tools/CoachingEval/prompts/tutor-v6.md \
  --server .coaching-eval/runtime/b10516/bin/llama-server \
  --runtime-manifest .coaching-eval/runtime/b10516/runtime-manifest.json \
  --model .coaching-eval/models/qwen3-1.7b-q4_k_m/Qwen3-1.7B-Q4_K_M.gguf \
  --model-manifest .coaching-eval/models/qwen3-1.7b-q4_k_m/artifact-manifest.json \
  --destination .coaching-eval/chess-native-prompt-preview/final
```

The v6 preview parses the audit-only `preview-manifest.json` solely as a role-and-hash control plane. It renders only the file declared as `modelFacingSystemMessage` and the eight ordered files declared as `modelFacingUserMessage`; the audit-only `examples.jsonl` is never parsed or rendered. The narrow runtime client permits only `/health`, `/apply-template`, and `/tokenize`. The immutable packet contains eight complete system/user transcripts and a hash-bound `preview-manifest.json`, with no assistant message, response, reasoning trace, hidden case, generation, scoring, or inference. Every rendered prompt must stay at or below 2,500 tokens; the manifest separately reports how many fall in the preferred 500–1,500-token range. Review these exact transcripts before authorizing any later model completion.

Before any `tutor-v4` pilot inference, run the token-only preflight against all three exact model artifacts. It starts one pinned server at a time, renders and tokenizes the fixed ten visible pilot cases in off and bounded modes, never calls `/completion`, writes one immutable 60-cell manifest, and exits nonzero if any exact prompt exceeds 4,000 tokens:

```bash
python3 Tools/CoachingEval/preflight_prompts.py \
  --server .coaching-eval/runtime/b10516/bin/llama-server \
  --runtime-manifest .coaching-eval/runtime/b10516/runtime-manifest.json \
  --corpus .coaching-eval/corpus/v2/visible.jsonl \
  --pilot Tools/CoachingEval/pilots/compact-markdown-v1.json \
  --prompt-version tutor-v4 \
  --model qwen3-0.6b-q4_0=.coaching-eval/models/qwen3-0.6b-q4_0/Qwen3-0.6B-Q4_0.gguf \
  --model qwen3-1.7b-q4_k_m=.coaching-eval/models/qwen3-1.7b-q4_k_m/Qwen3-1.7B-Q4_K_M.gguf \
  --model smollm3-3b-q4_k_m=.coaching-eval/models/smollm3-3b-q4_k_m/SmolLM3-Q4_K_M.gguf \
  --output .coaching-eval/analysis/zero-shot-preflight-v1.json
```

The manifest records the exact rendered-prompt byte/token/hash provenance per cell, alongside the immutable prompt, corpus, pilot, model, and runtime hashes. It refuses an existing output path rather than overwriting evidence.

Local generation uses two documented b10516 endpoints. `/apply-template` renders the model's own template and thinking-mode setting without inference. The resulting prompt is sent to native `/completion` with the pinned strict `model-coaching-turn.v1` GBNF, bypassing the PEG-native chat response parser while retaining token-level grammar enforcement. The grammar builder refuses any schema hash other than the immutable contract; its bounded prose rules are JSON-safe and slightly stricter than the schema because they disallow `\\u` escapes. The evaluator then applies the unchanged strict Python/Swift-compatible identity, word-limit, and permitted-reference validator.

For compact `tutor-v3` and zero-shot `tutor-v4`, the final user message is the corpus's exact human-readable compact Markdown—not the complete JSON evidence request. The evaluator renders the full conversation exactly once with `/apply-template`, tokenizes that exact rendered string with `/tokenize`, and passes the same bytes to `/completion`. It refuses generation above the unchanged 4,000 exact-token compiler budget. The response grammar is request-specific: it pins the request ID and permits only the short aliases printed in that Markdown. After generation, aliases are restored fail-closed to stable IDs and the unchanged complete-request validator checks the restored turn. A repair is allowed only for parse/shape failure; its newly rendered prompt is independently tokenized and must also fit the 4,000-token compiler budget.

Off mode constrains generation to the JSON object alone. Bounded mode constrains generation to exactly one closed `<think>...</think>` envelope (at most 128 non-`<` characters, with at most two line breaks on either side) followed by the identical strict JSON object. The total output cap remains 256 tokens. The envelope is removed before parsing and persistence; no reasoning marker or content is written to records or review artifacts.

This explicit grammar is required because b10516's JSON-Schema converter embeds a string `pattern` without intersecting it with JSON string syntax. A negated word class can therefore consume a closing quote and permit invalid JSON even though the server logs a converted grammar. The mandatory real-runtime adversarial smoke protects against that regression.

`runtime.json` selects the immutable `tutor-v1` prompt bundle by default. Use `--prompt-version tutor-v<number>` to select another committed `prompts/tutor-v<number>.md` plus matching `prompts/examples-v<number>.json` pair. The runner creates an effective evaluation request by changing only the frozen request's `promptVersion`; the opaque request ID remains stable. Model-facing requests, few-shot request excerpts, response validation, and recorded evaluation cases all use that effective version. Each record also binds the frozen and effective request hashes plus the explicit mutation. Assistant examples use the exact top-level property order required by the GBNF. Sorted canonical JSON is used only for hashing and user-request serialization. The selected prompt paths and hashes are recorded, and aliases such as `latest` are rejected.

Every record preserves hashes and byte/token counts for the frozen request, effective request, compact Markdown, rendered prompts, grammar, alias turn, and restored stable-ID turn, plus the model artifact hash, runtime tag, settings, validation, timings, split, and bounded errors. Exact rendered prompts are deliberately not duplicated into `records.jsonl`. Each record instead points to `transcripts/<case>--<mode>--<seed>.md` and binds that file by SHA-256. The transcript presents the exact readable Markdown input, exact rendered attempt prompt, trace-free response, alias/stable turns, validation, and complete included/omitted evidence accounting. Runs are written to a temporary sibling directory, fsynced, and atomically renamed; existing destinations and transcript collisions are refused.

Legacy `tutor-v1`/`tutor-v2` records retain their original complete-JSON path for reproducibility. Compact `tutor-v3`/`tutor-v4` paths never truncate either the Markdown or rendered prompt: over-budget prompts become explicit `compilerBudgetExceeded` records before inference, while provider context rejection remains a distinct `contextOverflow` outcome.

Provider `reasoning_content` is ignored. Repeated, prefixed, case-variant, and embedded `<think>…</think>` blocks are removed before persistence; any unresolved trace marker fails closed to empty final content. HTTP error response bodies are discarded at the client boundary. Run records retain only a bounded status/category message, which is rebuilt again at persistence rather than copying exception text. Only sanitized final response content is persisted or scored. Repair is attempted at most once and only for invalid JSON or response shape—not for an identity/reference error or a pedagogically weak turn.

An exact rendered prompt may contain the model template's empty `<think></think>` control block when thinking is disabled. Transcripts retain that empty syntax because removing it would falsify the bytes that were tokenized and sent. The transcript guard allows only an empty whitespace-only block in the prompt; non-empty, unclosed, output, or provider reasoning remains forbidden.

## Optional online reference

The reference runner reads only these environment variables:

```bash
export COACHING_EVAL_REFERENCE_URL='https://provider.example/v1'
export COACHING_EVAL_REFERENCE_MODEL='model-name'
export COACHING_EVAL_REFERENCE_API_KEY='developer-secret'
python3 Tools/CoachingEval/run_eval.py reference --split visible
```

Credentialed reference endpoints must be HTTPS, and Authorization is never forwarded across an origin-changing redirect. Reference payloads omit llama.cpp-only `chat_template_kwargs`. The online result is a comparison ceiling, not an automatic judge. Never place the key in the app, a tracked file, shell history, or a run artifact.

## Blinded review and scoring

Each invocation creates an immutable timestamped run below `.coaching-eval/runs/<model>/`. Create a review packet from one exact timestamped run directory:

```bash
python3 Tools/CoachingEval/render_review.py \
  --run .coaching-eval/runs/qwen3-0.6b-q4_0/visible-<timestamp>
```

For a combined comparison, repeat `--run` for each model and provide `--output <directory>`. The recorded review seed deterministically shuffles outputs. `review-packet.jsonl` shows the position, history, latest action, candidate turn, success criteria, and severe-failure criteria without model identity. Keep `review-key.json` private until scoring is complete.

```bash
python3 Tools/CoachingEval/render_review.py \
  --run .coaching-eval/runs/qwen3-0.6b-q4_0/visible-<timestamp> \
  --run .coaching-eval/runs/qwen3-1.7b-q4_k_m/visible-<timestamp> \
  --output .coaching-eval/reviews/combined-v1
```

The renderer deliberately refuses a model root or any other recursive input so a packet cannot silently mix superseded and current run records.

Fill every score cell in `rubric.csv`:

- `factualCorrectness`, `oneCoherentStep`, `responsiveToLatestAction`, `answerability`, `childClarity`, and `pedagogicalUsefulness`: integers 1–5;
- `unnecessaryInterrogation`, `mixedStages`, and `severeError`: 0 or 1;
- `notes`: optional reviewer context.

Then summarize:

```bash
python3 Tools/CoachingEval/summarize_eval.py \
  --run .coaching-eval/reviews/combined-v1
```

The summarizer refuses missing or incomplete scored rows. It writes `aggregate.json` and `summary.md` with every rubric dimension, first-attempt and repaired validity, severe errors, p50/p90 latency, rendered-prompt token min/p50/p90/max, compiler-budget failures, provider context overflows, alias-restoration failures, stable-validator failures, configurations, and raw examples by case. It intentionally has no single combined score.

## Test-only end-to-end smoke test

The fake model is rejected unless explicitly enabled. It still uses the subprocess, health check, HTTP request, schema validation, review, and summary paths:

```bash
COACHING_EVAL_ALLOW_FAKE=1 python3 Tools/CoachingEval/run_eval.py local \
  --model fake-test-model --split visible --case t12UnsupportedEntry --repetitions 1 \
  --corpus .coaching-eval/corpus/v2/visible.jsonl --prompt-version tutor-v3
python3 Tools/CoachingEval/render_review.py --run .coaching-eval/runs/fake-test-model/visible-<timestamp>
python3 Tools/CoachingEval/summarize_eval.py --run .coaching-eval/runs/fake-test-model/visible-<timestamp>
```

The fake renderer adds an explicitly labeled synthetic rubric row only so this automated path can reach the summary gate. It is never a quality measurement.

## Verification and cleanup

```bash
python3 -m unittest discover -s Tools/CoachingEval/tests -v
xcodebuild test -project ChessTutor.xcodeproj -scheme ChessTutor \
  -destination 'platform=iOS Simulator,name=iPad (A16)' \
  -only-testing:ChessTutorTests/ModelCoachingTurnValidatorTests
python3 Tools/CoachingEval/schema_compat.py
git diff --check
```

After safely copying any evidence needed for the report, remove local evaluation artifacts with:

```bash
rm -rf .coaching-eval
```
## Coaching experience regression suite

`CoachingExperienceBenchmarkTests` exports fourteen development probes through
`COACHING_EXPERIENCE_BENCHMARK_OUTPUT_DIR` (with `COACHING_QUALITY_BENCHMARK_SOURCE_SHA`).
They reuse real native snapshots, with stricter private briefs for false defenses,
answer acknowledgment, useful goals, and appropriate Help/Hint/staged feedback.
Existing corpora and past scores are unchanged. The paired controls in
`benchmark/judge-experience-v5.json` are agent-authored expectations, not human ratings.
V2 adds a retained impossible mating question and an achievable contrast; its
grading brief derives the complete mate-in-one answer set from native legal
move flags. V3 adds a retained response that praises confinement while omitting
stalemate, plus a correct warning. Its ninth private brief requires explaining
the draw even if every stated control-square fact is true. The explicit
`coaching-quality-experience-regression-manifest.v3` inventory distinguishes
these nine cases from historical eight-case exports. V1/V2 exports, controls,
and scores remain frozen. A full V3 gate is 48 judgments; older or focused-subset
sensitivity evidence cannot silently qualify it.

V4 preserves the original nine rows exactly and adds four independent, legally
replayed staged-move probes: Black h6 after White e3, White a3, h3 attacking a
bishop, and a central e4 move. Their private briefs distinguish a relevant
opening tradeoff from incidental-square trivia, preserve learner agency, and
prefer calm specific feedback over cheerleading. The six new paired controls
test those distinctions, bringing the full gate to 66 judgments. The manifest
is `coaching-quality-experience-regression-manifest.v4`; V3 exports still load
with their original sixteen controls. These independent probes do not simulate
a prior coach utterance or establish conversation-level reliability.

V5 preserves those thirteen rows and adds a requested Hint after staging the
opening knight on h3. Its private brief checks that guidance allows revising the
draft directly, without requiring "Try another move" first, and locates the
piece on the displayed board. Two new controls contrast the retained playtest
response with direct drag guidance. The full V5 gate is 72 judgments; saved V4
exports retain their original 22 controls. This is a fresh-request probe, not a
stored-conversation replay.

The normal `./scripts/run_coaching_regressions.sh` command now exports this suite
and runs it first, after both the existing and experience sensitivity gates.
It then runs the existing playthrough and original development suites under the
same default $10 cap. A budget stop preserves evidence; it is not permission to
start a fresh run and spend another $10. No paid evaluation is added to CI.

After export, run the bounded workflow (API key supplied through the environment):

```sh
.venv/bin/python -m Tools.CoachingEval.benchmark.experience \
  --corpus /absolute/path/to/experience-corpus \
  --controls Tools/CoachingEval/benchmark/judge-experience-v5.json \
  --candidate Tools/CoachingEval/benchmark/configs/astra-experience-v7-low.json \
  --qualification /absolute/path/to/compatible/qualification.json \
  --journal /absolute/path/to/experiment/budget.jsonl \
  --output /absolute/path/to/experiment/local-trial --max-cost 10
```

Use a new output directory for each prompt/configuration revision and the **same
budget journal** for the whole iteration. Run sequentially; the budget meter is
not a concurrent spending coordinator. `--candidate` may be repeated. Each case
runs three times. `--sensitivity /path/to/baseline/sensitivity/result.json` reuses
passing sensitivity evidence only when corpus, controls, and judge hashes match.
No automatic paid CI, retry, or overwrite is enabled. A stopped grade run retains
its checkpoint for the existing `grade --checkpoint` recovery workflow.

The manifest includes all-call latency split into fresh requests and stored
conversation follow-ups, counts above diagnostic 5s/3s UX targets, failures, and
repeated verbal keep/play question endings, valid-message and exclamation counts.
Punctuation and repetition are copy diagnostics, not
a semantic quality grade. Score improvement must still be checked on separate
unchanged development cases; it is not proof of untouched holdout performance.

The `chess-native-grounded-v2` generator uses native optional `tentativePosition`
evidence for staged-board pieces, occupied-square relationships, and moved-piece
controlled squares. It does not infer these using another model or chess engine.
The versioned `chess-native-grounded-v4` additionally renders optional
`tentativePosition.status`, computed by the native game's existing rules.
Stalemate and checkmate are explicit; ongoing does not mean safe. King-unsafe
staging has no valid outcome field, and old clients may omit it. Candidate V5
uses this generator with the unchanged V4 system prompt. After the full V3 gate,
27 experience grades, and 66 broader development grades plus independent output
inspection, V5 was selected for the provisional local trial.
This is not production promotion or untouched holdout qualification. Production
configuration and explicit launcher overrides remain unchanged; prior candidates
remain available. See the report below for grading-policy and cost-accounting caveats.

V6 is now the local-trial and standard regression default. It keeps the same
model, generator, reasoning settings, and response contract, changing only the
versioned system prompt to prioritize useful tradeoffs and calm tone. Its
November 7 check is a small development diagnostic, not a repeat of the full V5
scored evaluation. See [the polish report](../../docs/reports/2026-11-07-coaching-polish.md)
for scope and limitations; do not attribute historical V5 scores to V6.
Live coaching and evaluation use the same generator registry. Update the server
and rebuild the iPad app together for this input; older clients remain accepted
by the updated server, but older servers may reject the new field.

The `chess-native-grounded-v3` generator additionally renders which pieces have
a legal mate in one, without revealing destinations, only on the committed
board with no staged move. It also explicitly records when no mate in one is
available. `astra-experience-v4-low` uses this generator but is **not selected**:
it passed the small suite but omitted a stalemate warning during broader checks.
V5's terminal-outcome evidence addresses that retained failure.

See [the November 4 experience report](../../docs/reports/2026-11-04-coaching-experience.md)
for retained comparisons, failed candidates, and latency limitations.

## Visual coaching regression

`bash scripts/run_coaching_regressions.sh --visual` exports ten native-generated
turns (seven independent cases and one three-turn sequence) and their complete
rendered prompts, with **no API calls**. It requires a clean checkout so the
export can be bound to a commit. Read the printed artifact directory's
`evaluation/prompts.json` before running a changed prompt.

`bash scripts/run_coaching_regressions.sh --visual --paid --max-cost 10` opts into
the paid run using the existing macOS Keychain item. This is a new experiment
cap, not permission to spend a previous cap again. For iterations, invoke
`Tools.CoachingEval.benchmark.visual_evaluation` with a new `--output` and the
same `--budget-journal` throughout; the shell launcher accepts this option too.
Never run two spending clients concurrently. Resume the same saved run with
`bash scripts/run_coaching_regressions.sh --visual --paid --max-cost 10 --resume RUN_DIR`
(and the original `--budget-journal` if one was supplied). This skips export,
checks exact input/configuration/schema bindings, restores sequence continuations,
and sends only remaining candidate cells. Completed and failed attempts retain
their original timing/cost; failed candidates are not silently retried. A call
interrupted before its result was saved has an unknown outcome and blocks
automatic candidate recovery. Grading retains its existing checkpoint recovery.
Dry previews use the same initial/follow-up compiler as actual candidate calls.

The pinned visual candidate shares its exact compiler, schema and validator
with the v4 server. The unchanged judge rubric sees both readable text and
the exact links/arrows. Six agent-authored semantic controls, repeated three
times, test wrong-piece links, coordinate density and unnecessary draft-reset
instructions. They are sensitivity tests, **not human calibration**. Shared
Python/Swift fixtures separately reject reversed attacks, stale piece origins,
and discovery-spoiling links/arrows. Ordinary prose is not penalized merely for
having no links.

Reports retain raw structured output, mechanical failures, judge grades,
latency, token use and estimated cost. `visualMetrics` counts links, arrows,
coordinates and legacy-unavailable capabilities separately from quality.
This small development suite does not establish broad chess reliability or
authorize production promotion; use the existing broader suites as well.
## Judgment-focused regression (v2)

The [November 25–26 experiment](../../docs/reports/2026-11-25-coaching-judgment.md)
compares the unchanged coach, a judgment-focused prompt, and the same prompt with
Stockfish evidence. It records all three arms, failed deliveries, cost uncertainty
and the rubric's alternative-plan limitation. None of these candidates is deployed.

The 12-case `CoachingJudgmentBenchmarkTests` suite distinguishes useful evaluation
from accurate description. It covers purposeful/unnecessary retreat, central plans,
rook activity, active escapes and hints, favorable/unfavorable exchanges, sound
development, and endgame goals. Its private briefs and
`benchmark/judge-judgment-v2.json` controls are frozen before candidate comparison.
Version 1 remains recorded at `d4048dd`; v2 only clarifies that describing a visible
draft capture in the past tense is not the same as handing the turn to the opponent.
`GradingRevision` rebinds retained answers only when every candidate input is unchanged,
preserving the original run and recording its hash. No candidate answers are rerolled.
Controls are implementer-authored, **not human calibration**. Historical suites
are unchanged. This is development evidence, not a holdout or promotion gate.

Export from a committed checkout (no paid calls):

```bash
COACHING_JUDGMENT_BENCHMARK_OUTPUT_DIR="$PWD/.coaching-eval/judgment/corpus" \
COACHING_QUALITY_BENCHMARK_SOURCE_SHA="$(git rev-parse HEAD)" \
xcodebuild test -quiet -project ChessTutor.xcodeproj -scheme ChessTutor \
  -destination 'platform=iOS Simulator,name=ChessTutor Coaching Smoke' \
  -only-testing:ChessTutorTests/CoachingJudgmentBenchmarkTests
```

Use the existing bounded experience runner for each arm, retaining the **same
corpus, judge, controls, and cumulative budget journal**. Supply a compatible,
unexpired judge qualification. `OPENAI_API_KEY` is read from the environment;
never commit it. Example unchanged-coach baseline:

```bash
.venv/bin/python -m Tools.CoachingEval.benchmark.experience \
  --corpus .coaching-eval/judgment/corpus \
  --controls Tools/CoachingEval/benchmark/judge-judgment-v2.json \
  --candidate Tools/CoachingEval/benchmark/configs/astra-visual-v5-low.json \
  --qualification "$JUDGE_QUALIFICATION" \
  --output .coaching-eval/judgment/baseline \
  --journal .coaching-eval/judgment/budget.jsonl --max-cost 10
```

The first run checks sensitivity (three repetitions per control), then generates
and grades three repetitions per case. Reuse its successful sensitivity artifact
with `--sensitivity` on later arms; bindings must match. Do not replay failed cells
to improve a score. Existing candidate and grading checkpoints retain partial runs.

`evaluation.json` includes `judgmentMetrics`: per-case scores, conditional judged
mean, failed/invalid and ungraded counts, and `usefulResponseRate` (judgment >=4,
no severe error, divided by **all planned cells**, including unattempted cells).
Stopped runs retain checksummed completed grades, a `complete: false` marker,
and separate unattempted, unknown-outcome and ungraded counts. Their conditional
mean is not a completed comparison. Interpret alongside the full report's
other five dimensions, failures, latency, usage and cost. A high average alone is
not evidence of a dependable coach. If the baseline is strong, report that result;
do not alter this rubric to force a low score.

### Experimental Stockfish arm

For the latest [grounded coach results and actual replies](../../docs/reports/2026-11-29-interaction-and-endgames.md), see the final interaction, tactics, middlegame, and endgame screen. The [opt-in Simulator launcher](../../docs/hosted-coaching-server.md#opt-in-grounded-coach-play-test-simulator-only) uses the evaluated candidate and Stockfish together; a prompt-only override does not reproduce it.

The prompt-only candidate is `configs/astra-judgment-v1-low.json`; the engine arm
is `configs/astra-judgment-engine-v1-low.json`. Both use the same model, reasoning,
system prompt and response contract. Neither changes production configuration.
Install the eval dependencies from `requirements-ci.txt` and a local Stockfish
binary, then produce frozen evidence without model calls:

```bash
.venv/bin/python -m Tools.CoachingEval.stockfish_evidence \
  --corpus .coaching-eval/judgment/corpus --engine /absolute/path/to/stockfish \
  --output .coaching-eval/judgment/engine.json --nodes 200000
```

Use `--engine-evidence .coaching-eval/judgment/engine.json` with the experience
runner for the engine arm only. Its v3 candidate config requires
`engineEvidence: "stockfish"`; supplying it to a plain arm, or omitting it for the
engine arm, fails before any paid call. Preserve the corpus, shared journal, cap and
successful sensitivity artifact from the baseline. The supplement is recorded
in the actual sent prompt, with a content hash in candidate records and the run
manifest; it contains no rubric or hand-written chess advice.

For the [compare-before-explaining experiment](../../docs/reports/2026-11-29-compare-first.md),
the optional `stockfish-board-facts-v1` treatment uses that same frozen artifact and
raw supplement. It adds board-verified captures, double attacks or mate for the
leading alternative, plus the displayed locations of identifiable checking pieces
in the sample continuation after the draft. These are facts about the line, not a
claim that each move is forced. If nothing is relevant, the raw prompt is unchanged.

The library manages UCI; a full legal history is replayed and checked against FEN.
Both alternative and proposed-move searches start on the committed board. Scores
are normalized to its mover; mate distances and score bounds stay distinct.
Engine version, binary hash, library version, nodes, threads, hash size and sample
line bounds are recorded. The experiment uses three alternatives and at most five
plies per line, not exhaustive reply trees.

This is an offline-precomputed **benchmark prototype**, not a deployed engine
service. `engineAnalysisMilliseconds` records local search overhead separately
from API latency; cached benchmark prompts must not be presented as proof of
deployed end-to-end latency. Stockfish and python-chess are GPL-licensed tools;
deployment/packaging is a separate step.

For an isolated two-position comparison, see the [middlegame active-defense results and reproduction commands](../../docs/reports/2026-11-29-active-defense.md#reproduce-or-inspect).
`benchmark.priority_transfer` defaults to offline preflight, verifies the original judge
qualification and control evidence, and requires byte-identical blinded control payloads
on the new corpus. Only its two held-out positions go to the coach, three times each.
