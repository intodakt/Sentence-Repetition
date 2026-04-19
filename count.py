"""
Sentence Repetition Analyzer
=============================
Analyzes all PDF books in a folder (or passed as arguments) to demonstrate
how rarely language repeats itself. Shows per-book stats and a combined
cross-book summary with a word-count distribution table.

Usage:
    python sentence_repetition_analyzer.py book1.pdf book2.pdf ...
    python sentence_repetition_analyzer.py        # auto-detects all PDFs in folder
"""

import sys
import os
import re
import time
from collections import defaultdict
from pathlib import Path


# ── PDF text extraction ──────────────────────────────────────────────────────

def extract_text_from_pdf(pdf_path: str) -> str:
    try:
        import pdfplumber
    except ImportError:
        sys.exit("❌  pdfplumber is not installed. Run:  pip install pdfplumber")

    text_parts = []
    try:
        with pdfplumber.open(pdf_path) as pdf:
            total = len(pdf.pages)
            for i, page in enumerate(pdf.pages, 1):
                if i % 50 == 0 or i == total:
                    print(f"      page {i}/{total}", end="\r")
                t = page.extract_text()
                if t:
                    text_parts.append(t)
    except Exception as exc:
        print(f"\n  ⚠  Could not read '{pdf_path}': {exc}")
        return ""
    print()
    return "\n".join(text_parts)


# ── Sentence splitting ───────────────────────────────────────────────────────

_SENT_RE = re.compile(
    r"""
    (?<!\w\.\w.)
    (?<![A-Z][a-z]\.)
    (?<=\.|\?|!)
    \s+
    """,
    re.VERBOSE,
)
_CLEAN_RE    = re.compile(r"\s+")
_NONALPHA_RE = re.compile(r"[^a-z0-9 ]")


def split_sentences(text: str) -> list[str]:
    text = re.sub(r"-\n", "", text)
    text = text.replace("\n", " ")
    raw  = _SENT_RE.split(text)
    sentences = []
    for s in raw:
        s = _CLEAN_RE.sub(" ", s).strip()
        # Minimum 4 words — filters out noise like "No!", "3.", "Mrs."
        if len(s.split()) >= 4 and s and s[-1] in ".?!":
            sentences.append(s)
    return sentences


def normalize(sentence: str) -> str:
    return _NONALPHA_RE.sub("", sentence.lower()).strip()


# ── Core analysis ────────────────────────────────────────────────────────────

def analyze_one(pdf_path: str) -> dict:
    """Analyze a single PDF. Returns per-book stats including all sentences."""
    index: dict[str, list[str]] = defaultdict(list)
    word_dist: dict[int, int]   = defaultdict(int)
    title = Path(pdf_path).stem

    t0   = time.time()
    text = extract_text_from_pdf(pdf_path)
    if not text:
        return {"title": title, "error": True}

    sentences = split_sentences(text)
    for s in sentences:
        word_dist[len(s.split())] += 1
        key = normalize(s)
        if key:
            index[key].append(s)

    elapsed    = time.time() - t0
    rep_groups = {k: v for k, v in index.items() if len(v) > 1}
    print(f"  ✓  {len(sentences):,} sentences  ({elapsed:.1f}s)")

    return {
        "title":                   title,
        "sentences":               sentences,   # kept for cross-book index
        "total_sentences":         len(sentences),
        "unique_sentences":        len(index),
        "repeated_groups":         rep_groups,
        "repeated_sentence_count": sum(len(v) for v in rep_groups.values()),
        "word_dist":               dict(word_dist),
    }


def analyze(pdf_paths: list[str]) -> dict:
    """
    Analyze every PDF and build a combined cross-book index.
    Returns per-book results + an 'overall' combined summary.
    """
    book_results   = []
    combined_index: dict[str, list[tuple[str, str]]] = defaultdict(list)
    combined_wdist: dict[int, int] = defaultdict(int)

    print("\n" + "═" * 60)
    print("  SCANNING ALL BOOKS")
    print("═" * 60)

    for path in pdf_paths:
        title = Path(path).stem
        print(f"\n📖  {title}")
        result = analyze_one(path)
        book_results.append(result)
        if result.get("error"):
            continue
        for s in result["sentences"]:
            key = normalize(s)
            if key:
                combined_index[key].append((title, s))
        for wc, cnt in result["word_dist"].items():
            combined_wdist[wc] += cnt

    total     = sum(r.get("total_sentences", 0) for r in book_results)
    unique    = len(combined_index)
    rep_groups = {k: v for k, v in combined_index.items() if len(v) > 1}
    rep_count  = sum(len(v) for v in rep_groups.values())

    return {
        "books": book_results,
        "overall": {
            "total_sentences":         total,
            "unique_sentences":        unique,
            "repeated_groups":         rep_groups,
            "repeated_sentence_count": rep_count,
            "word_dist":               dict(combined_wdist),
        },
    }


# ── Report printing ───────────────────────────────────────────────────────────

def print_summary_box(label: str, total: int, unique: int, rep_count: int, n_groups: int) -> None:
    pct_unique = unique / total * 100 if total else 0
    pct_repeat = rep_count / total * 100 if total else 0
    print(f"""
┌─────────────────────────────────────────────────────┐
│  {label:<51} │
├─────────────────────────────────────────────────────┤
│  Total sentences analysed      {total:>12,}          │
│  Unique (distinct) sentences   {unique:>12,}          │
│  Unique sentence rate          {pct_unique:>11.4f}%          │
├─────────────────────────────────────────────────────┤
│  Distinct sentences repeated   {n_groups:>12,}          │
│  Total occurrences of repeats  {rep_count:>12,}          │
│  Repeated sentence rate        {pct_repeat:>11.4f}%          │
└─────────────────────────────────────────────────────┘""")


def print_word_distribution(word_dist: dict[int, int], total: int) -> None:
    print("\n  📊 SENTENCE LENGTH DISTRIBUTION (by word count, min 4 words)")
    print("  " + "─" * 62)
    print(f"  {'Words':<12} {'Sentences':>12} {'% of Total':>12}  {'Bar'}")
    print("  " + "─" * 62)

    max_count      = max(word_dist.values()) if word_dist else 1
    bar_width      = 20
    INDIVIDUAL_MAX = 30

    bucket: dict[int, int] = {}
    for wc, cnt in word_dist.items():
        key = wc if wc <= INDIVIDUAL_MAX else (wc // 10) * 10
        bucket[key] = bucket.get(key, 0) + cnt

    for wc in sorted(bucket.keys()):
        cnt   = bucket[wc]
        pct   = cnt / total * 100 if total else 0
        bar   = "█" * int(cnt / max_count * bar_width)
        label = (f"{wc} word{'s' if wc != 1 else ' '}"
                 if wc <= INDIVIDUAL_MAX else f"{wc}–{wc+9} words")
        print(f"  {label:<12} {cnt:>12,} {pct:>11.2f}%  {bar}")

    print("  " + "─" * 62)
    print(f"  {'TOTAL':<12} {total:>12,} {'100.00%':>12}")


def print_repeated_examples(rep_groups: dict, show: int = 10, cross_book: bool = False) -> None:
    if not rep_groups:
        return
    print(f"\n  🔁 TOP REPEATED SENTENCES (most frequent first)")
    print("  " + "─" * 56)
    sorted_groups = sorted(rep_groups.items(), key=lambda x: len(x[1]), reverse=True)
    for i, (key, occurrences) in enumerate(sorted_groups[:show], 1):
        if cross_book:
            display   = min((s for _, s in occurrences), key=len)
            books_str = ", ".join(sorted({b for b, _ in occurrences}))
            print(f"\n  [{i}]  Appeared {len(occurrences)}×  |  Books: {books_str}")
        else:
            display = min(occurrences, key=len)
            print(f"\n  [{i}]  Appeared {len(occurrences)}×")
        if len(display) > 120:
            display = display[:117] + "..."
        print(f"       \"{display}\"")


def print_report(results: dict, show_examples: int = 10) -> None:
    books   = results["books"]
    overall = results["overall"]

    # ── Per-book overview table ──
    print("\n" + "═" * 60)
    print("  PER-BOOK RESULTS")
    print("═" * 60)
    print(f"\n  {'BOOK':<42} {'SENTENCES':>9}  {'UNIQUE':>8}  {'UNIQUE%':>8}")
    print("  " + "─" * 72)
    for b in books:
        if b.get("error"):
            print(f"  {b['title'][:42]:<42}  ⚠ error")
            continue
        t   = b["total_sentences"]
        u   = b["unique_sentences"]
        pct = u / t * 100 if t else 0
        print(f"  {b['title'][:42]:<42} {t:>9,}  {u:>8,}  {pct:>7.2f}%")
    print("  " + "─" * 72)

    # Per-book summary boxes
    for b in books:
        if b.get("error"):
            continue
        print_summary_box(
            f"📖 {b['title'][:48]}",
            b["total_sentences"],
            b["unique_sentences"],
            b["repeated_sentence_count"],
            len(b["repeated_groups"]),
        )

    # ── Combined cross-book section ──
    o      = overall
    total  = o["total_sentences"]
    unique = o["unique_sentences"]
    rc     = o["repeated_sentence_count"]
    ng     = len(o["repeated_groups"])
    pct_u  = unique / total * 100 if total else 0
    pct_r  = rc / total * 100 if total else 0

    print("\n\n" + "═" * 60)
    print("  COMBINED RESULTS  (all books together)")
    print("═" * 60)
    print_summary_box(f"All {len(books)} books combined", total, unique, rc, ng)

    print_word_distribution(o["word_dist"], total)

    # Interpretation
    print("\n  💡 INTERPRETATION FOR YOUR PRESENTATION")
    print("  " + "─" * 56)
    if total > 0:
        if pct_u >= 99:
            verdict = "✅  Confirmed: language is extraordinarily non-repetitive."
        elif pct_u >= 95:
            verdict = "✅  Strongly confirmed: nearly all sentences are unique."
        else:
            verdict = "📊  Significant uniqueness, with some expected repetition."
        print(f"  {verdict}")
        print(f"""
  Across {len(books)} books and {total:,} total sentences,
  only {rc:,} sentences ({pct_r:.4f}%) occurred more than once.
  That means {pct_u:.4f}% of all sentences were completely unique —
  never written the same way twice across the entire corpus.

  This supports the linguistic principle of infinite productivity:
  human language can generate an unbounded number of novel sentences
  from a finite set of words and grammatical rules.
""")

    print_repeated_examples(o["repeated_groups"], show=show_examples, cross_book=True)
    print("\n" + "═" * 60 + "\n")


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    if len(sys.argv) > 1:
        pdf_paths = [p for p in sys.argv[1:] if p.lower().endswith(".pdf")]
    else:
        pdf_paths = sorted(str(p) for p in Path(".").glob("*.pdf"))

    if not pdf_paths:
        print("Usage:  python sentence_repetition_analyzer.py book1.pdf book2.pdf ...")
        print("        (or place PDF files in the current folder and run with no arguments)")
        sys.exit(1)

    valid   = [p for p in pdf_paths if os.path.isfile(p)]
    missing = set(pdf_paths) - set(valid)
    for p in missing:
        print(f"⚠  File not found, skipping: {p}")

    if not valid:
        print("❌  No valid PDF files to process.")
        sys.exit(1)

    print(f"\n🔬 Sentence Repetition Analyzer")
    print(f"   Found {len(valid)} book(s) to analyze…")

    results = analyze(valid)
    print_report(results, show_examples=10)


if __name__ == "__main__":
    main()