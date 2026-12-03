# Grounded or Not

Checks an AI support answer claim by claim against a reference policy document and labels each claim as `SUPPORTED`, `PARTIAL`, `UNSUPPORTED`, or `CONTRADICTED`. Uses Python 3 standard library only—no paid APIs, no install step.

## Run it

Run the test suite (no setup required):

```bash
python3 -m unittest -v
```

Run the CLI against text files:

```bash
python3 grounded.py --reference policy.txt --answer answer.txt
```

Or run directly with `--inline` (copy-paste runnable from a fresh clone):

```bash
python3 grounded.py --inline \
  --reference "Customers may return unused items in their original packaging within 30 days of purchase for a full refund. Original shipping fees are non-refundable." \
  --answer "You can return unused items in their original packaging within 30 days of purchase. We will email you a prepaid return shipping label automatically. Original shipping fees are refunded." \
  --required "30 days" --required "receipt"
```

Output:

```text
[SUPPORTED] (score=1.00) You can return unused items in their original packaging within 30 days of purchase.
  Reason:   High word overlap (9/9 content words matched).
  Evidence: Customers may return unused items in their original packaging within 30 days of purchase for a full refund.

[UNSUPPORTED] (score=0.17) We will email you a prepaid return shipping label automatically.
  Reason:   Low word overlap (1/6 content words matched).
  Evidence: Customers may return unused items in their original packaging within 30 days of purchase for a full refund.

[CONTRADICTED] (score=1.00) Original shipping fees are refunded.
  Reason:   Negation differs from evidence sentence.
  Evidence: Original shipping fees are non-refundable.

Missing required facts:
  - receipt
```

Importable API: `from grounded import check, missing_facts`.

## How it works

- Splits the answer into claims (at sentence or semicolon boundaries) and the reference into sentences.
- Strips stopwords and applies a small suffix stemmer to extract content words from each claim and sentence.
- Scores each claim by the highest fraction of its content words covered by any single reference sentence: `>= 0.75` is `SUPPORTED`, `0.45–0.75` is `PARTIAL`, `< 0.45` is `UNSUPPORTED`.
- Guardrails on matched claims (`>= 0.45`): flags `CONTRADICTED` if the claim introduces a number not present in the evidence sentence's numbers, or if negation polarity differs (`not`, `no`, `non-`, `cannot`, `n't`, etc.).
- `--required "fact"` reuses `check(answer, fact)` to report required facts the answer never supports.

## What's covered / not covered

- **Covered (core):** claim-level verdicts (`SUPPORTED`, `PARTIAL`, `UNSUPPORTED`), evidence sentence + score + reason, `check()` API, CLI, and 3 hand-written policy cases in `test_grounded.py`.
- **Covered (stretches):** contradiction detection (number mismatch and negation flip) and missing required facts (`--required`).
- **Skipped:** off-topic detection (skipped to stay focused on grounding and keep the tool minimal).

## Where it gets it wrong

Tested against 7 unseen answers not used to tune thresholds (against the 5-sentence policy in `test_grounded.py`):

| Failure mode | Unseen claim | Actual verdict | Why it failed |
|---|---|---|---|
| Paraphrase with synonyms | *"Buyers can send back unopened merchandise inside 30 days to get their money back."* | `UNSUPPORTED` (0.20) | True in meaning, but lexical overlap does not know synonyms (`buyers`/`customers`, `money back`/`refund`). |
| Spelled-out number contradiction | *"You can return unused items in their original packaging within sixty days of purchase."* | `SUPPORTED` (0.89) | Number regex only checks digits (`\d+`), so `"sixty"` is just 1 missed word out of 9. |
| Unit / time conversion | *"You have one month to return an item."* | `PARTIAL` (0.50) | Does not know `one month ≈ 30 days`. |
| Multi-sentence synthesis | *"Original packaging and proof of purchase are required for returns."* | `PARTIAL` (0.67) | Matches against one reference sentence at a time, so facts split across two sentences cannot reach 0.75. |
| Policy-word stitching | *"Full refunds for sale items include original shipping fees within 30 days."* | `PARTIAL` (0.64) | Hallucinated claim reuses policy vocabulary from sentence 1 and sneaks past `UNSUPPORTED`. |
| Meaning flip without negation | *"Approved refunds are issued as store credit within 5 to 7 business days."* | `SUPPORTED` (0.80) | Replaces `"original payment method"` with `"store credit"` using no negation word and no conflicting number. |
| Double-negation / boundary flip | *"Items are not eligible for return after 30 days of purchase."* | `CONTRADICTED` (0.71) | Logically consistent with `"within 30 days"`, but polarity comparison flags `not` against an affirmative sentence. |

Two of these (`paraphrase` and `spelled-out number`) are recorded as `@unittest.expectedFailure` tests in `test_grounded.py`.

## One thing I'd change

Replace content-word overlap with a lightweight NLI (entailment) model or an LLM judge to handle synonyms, paraphrases, multi-sentence synthesis, and non-negated meaning flips—while keeping the deterministic number and negation checks as cheap, explainable guardrails.

## How I used AI / Codex

Used an AI coding assistant to draft the plan and implementation, keeping the approach strictly stdlib-only and deterministic rather than pulling in embeddings or external libraries. Kept claim splitting at sentence/semicolon boundaries instead of splitting on `"and"` (which breaks phrases like `"sale and clearance items"`), and verified the checker against unseen adversarial answers to surface real failure modes instead of trusting the initial unit tests.
