"""Deterministic claim-level groundedness checker (Python stdlib only)."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import re
import sys

SUPPORTED_THRESHOLD = 0.75
PARTIAL_THRESHOLD = 0.45

STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "by", "can",
    "cannot", "could", "did", "do", "does", "for", "from", "had", "has", "have",
    "if", "in", "into", "is", "it", "its", "may", "might", "must", "neither",
    "never", "no", "non", "nor", "not", "of", "on", "or", "our", "shall",
    "should", "so", "that", "the", "their", "them", "there", "these", "they",
    "this", "those", "to", "was", "we", "were", "will", "with", "without",
    "would", "you", "your", "also",
})

# Limitation: word-boundary regex misses semantic negation ("waived", "exempt", "store credit") — replace with NLI if needed.
NEGATION_RE = re.compile(
    r"\b(?:not|no|never|neither|nor|without|cannot|non|[a-z]+n't)\b",
    re.IGNORECASE,
)
NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?\b")
TOKEN_RE = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
CLAIM_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|;\s*|\n+")


@dataclass(frozen=True)
class Verdict:
    """Result of checking one claim against a reference text."""

    claim: str
    verdict: str
    score: float
    evidence: str
    reason: str


def split_sentences(text: str) -> list[str]:
    """Split reference text into non-empty sentences."""
    return [part.strip() for part in SENTENCE_SPLIT_RE.split(text.strip()) if part.strip()]


def split_claims(text: str) -> list[str]:
    """Split an answer into individual claims at sentence or semicolon boundaries."""
    return [part.strip() for part in CLAIM_SPLIT_RE.split(text.strip()) if part.strip()]


def _stem(word: str) -> str:
    """Apply a crude suffix stemmer to a lowercase token."""
    # Limitation: suffix-only stemmer misses irregulars/synonyms (returns vs refunds) — swap for lemmatizer or NLI.
    if word.isdigit() or len(word) <= 3:
        return word
    for suffix in ("able", "ible", "ing", "ied", "ies", "ed", "es", "ly", "s"):
        if not word.endswith(suffix):
            continue
        if suffix == "s" and word.endswith(("ss", "us", "is")):
            continue
        stem = word[: -len(suffix)]
        if len(stem) >= 3:
            if suffix in ("ing", "ed") and len(stem) >= 4 and stem[-1] == stem[-2]:
                stem = stem[:-1]
            word = stem
            break
    if len(word) > 3 and word.endswith("e") and not word.endswith("ee"):
        word = word[:-1]
    return word


def content_words(text: str) -> set[str]:
    """Extract stemmed content words, excluding stopwords and negation contractions."""
    words: set[str] = set()
    for token in TOKEN_RE.findall(text.lower()):
        if token.endswith("'s"):
            token = token[:-2]
        if not token or token in STOPWORDS or token.endswith("n't"):
            continue
        words.add(_stem(token))
    return words


def _numbers(text: str) -> set[str]:
    return set(NUMBER_RE.findall(text))


def _has_negation(text: str) -> bool:
    return bool(NEGATION_RE.search(text))


def _check_claim(claim: str, ref_sentences: list[tuple[str, set[str]]]) -> Verdict:
    """Compare one claim against pre-tokenized reference sentences."""
    claim_words = content_words(claim)
    if not claim_words:
        return Verdict(claim, "UNSUPPORTED", 0.0, "", "No content words to verify.")
    if not ref_sentences:
        return Verdict(claim, "UNSUPPORTED", 0.0, "", "Reference text is empty.")

    best_sentence = ""
    best_score = -1.0
    best_hits = -1
    for sentence, ref_words in ref_sentences:
        hits = len(claim_words & ref_words)
        score = hits / len(claim_words)
        if (score, hits) > (best_score, best_hits):
            best_sentence, best_score, best_hits = sentence, score, hits

    rounded = round(best_score, 2)
    if best_score >= PARTIAL_THRESHOLD:
        claim_nums = _numbers(claim)
        ref_nums = _numbers(best_sentence)
        if claim_nums and ref_nums and not claim_nums.issubset(ref_nums):
            extra = ", ".join(sorted(claim_nums - ref_nums))
            expected = ", ".join(sorted(ref_nums))
            return Verdict(
                claim,
                "CONTRADICTED",
                rounded,
                best_sentence,
                f"Number mismatch: claim has {extra}, evidence has {expected}.",
            )
        if _has_negation(claim) != _has_negation(best_sentence):
            return Verdict(
                claim,
                "CONTRADICTED",
                rounded,
                best_sentence,
                "Negation differs from evidence sentence.",
            )

    if best_score >= SUPPORTED_THRESHOLD:
        verdict = "SUPPORTED"
        reason = f"High word overlap ({best_hits}/{len(claim_words)} content words matched)."
    elif best_score >= PARTIAL_THRESHOLD:
        verdict = "PARTIAL"
        reason = f"Partial word overlap ({best_hits}/{len(claim_words)} content words matched)."
    else:
        verdict = "UNSUPPORTED"
        reason = f"Low word overlap ({best_hits}/{len(claim_words)} content words matched)."

    return Verdict(claim, verdict, rounded, best_sentence, reason)


def check(reference: str, answer: str) -> list[Verdict]:
    """Return a groundedness Verdict for each claim in answer."""
    ref_sentences = [(s, content_words(s)) for s in split_sentences(reference)]
    return [_check_claim(claim, ref_sentences) for claim in split_claims(answer)]


def missing_facts(answer: str, required: list[str]) -> list[str]:
    """Return required facts that are not supported by the answer."""
    return [
        fact
        for fact in required
        if not all(v.verdict == "SUPPORTED" for v in check(answer, fact))
    ]


def _format_report(verdicts: list[Verdict], missing: list[str] | None = None) -> str:
    blocks = [
        f"[{v.verdict}] (score={v.score:.2f}) {v.claim}\n"
        f"  Reason:   {v.reason}\n"
        f"  Evidence: {v.evidence or '(none)'}"
        for v in verdicts
    ]
    if missing is not None:
        if missing:
            lines = "\n".join(f"  - {fact}" for fact in missing)
            blocks.append(f"Missing required facts:\n{lines}")
        else:
            blocks.append("Missing required facts: none")
    return "\n\n".join(blocks)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check whether claims in an AI answer are grounded in a reference text."
    )
    parser.add_argument("--reference", required=True, help="Path to reference text file (or inline text with --inline).")
    parser.add_argument("--answer", required=True, help="Path to AI answer file (or inline text with --inline).")
    parser.add_argument(
        "--required",
        action="append",
        default=[],
        help="Required fact that must appear in the answer (repeatable).",
    )
    parser.add_argument(
        "--inline",
        action="store_true",
        help="Treat --reference and --answer as raw text instead of file paths.",
    )
    args = parser.parse_args(argv)

    reference = args.reference if args.inline else Path(args.reference).read_text(encoding="utf-8")
    answer = args.answer if args.inline else Path(args.answer).read_text(encoding="utf-8")

    verdicts = check(reference, answer)
    missing = missing_facts(answer, args.required) if args.required else None
    print(_format_report(verdicts, missing))
    return 0


if __name__ == "__main__":
    sys.exit(main())
