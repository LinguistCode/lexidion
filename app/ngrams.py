# SPDX-License-Identifier: GPL-3.0-or-later
"""
Word lists, n-grams and skip-grams: frequency, range, dispersion (DP) and ARF of every item of a
corpus or subcorpus, and the counts used for key n-grams.

Definitions
- Item: a token of the chosen attribute (word form, lowercased form, lemma, tag, POS).
- Counting unit: which tokens are counted (all tokens; words = no punctuation; words without
  numbers; letter-only words). A token outside the unit is not listed, and an n-gram cannot
  contain it or skip over it: it breaks the sequence ("of the , people" gives no "of the people").
- n-gram: n consecutive items of the unit, inside one document and, by default, one sentence.
- k-skip-n-gram (Guthrie et al. 2006): n items in text order, the first at position p and the
  gaps between consecutive items summing to at most k tokens; the contiguous n-gram is the case
  of no gap. "Insurgents killed in ongoing fighting" has 9 2-skip-bigrams and 10 2-skip-trigrams,
  as in the paper's example. Frequency: an n-gram is counted once at each position where it
  starts, however many ways of skipping give it there ("I want to go to" has one "I want to"
  with k = 2, not two), so its frequency is the number of places where it occurs, which is also
  the number of lines of its concordance.
- Size N: the number of tokens of the unit in the documents searched (a hyphenated word kept whole
  counts once). Relative frequencies are per million of N; parts of the dispersion measures are
  the documents, with s_i = the document's share of N, for n-grams too.

The type of an n-gram is found exactly, without hashing: the first item id is combined with the
next one (prev * V + id) and replaced by its rank among all the pairs observed, step by step
(see encode). The ranks are decoded back into item ids the same way (see decode).

References
- Guthrie, D., Allison, B., Liu, W., Guthrie, L. & Wilks, Y. (2006). A closer look at skip-gram
  modelling. In Proceedings of LREC'06, Genoa: ELRA.
- Biber, D., Johansson, S., Leech, G., Conrad, S. & Finegan, E. (1999). Longman grammar of spoken
  and written English, ch. 13 (lexical bundles). Harlow: Longman.
- Gries, S. Th. (2008). Dispersions and adjusted frequencies in corpora. IJCL 13(4), 403-437.
- Juilland, A. & Chang-Rodríguez, E. (1964). Frequency dictionary of Spanish words. The Hague: Mouton.
- Savický, P. & Hlaváčová, J. (2002). Measures of word commonness. JQL 9(3), 215-231.
"""
from __future__ import annotations

import itertools
import re

import numpy as np

from . import stats

MAX_N = 6
MAX_SKIP = 3
# Occurrences (n-gram positions summed over the gap patterns) above which the computation is
# refused: memory grows with about 40 bytes per occurrence.
MAX_OCCURRENCES = 60_000_000


def gap_patterns(n: int, k: int) -> list[tuple[int, ...]]:
    """Offsets of the n items from the first one, for every way of skipping at most k tokens in
    total; the contiguous pattern (0, 1, …, n-1) comes first."""
    pats = []
    for gaps in itertools.product(range(k + 1), repeat=n - 1):
        if sum(gaps) <= k:
            offs = [0]
            for g in gaps:
                offs.append(offs[-1] + 1 + g)
            pats.append(tuple(offs))
    pats.sort(key=lambda o: (o[-1], o))
    return pats


def segment_breaks(corpus, within_s: bool) -> np.ndarray:
    """True on every token that starts a document (and a sentence when within_s): no n-gram
    spans one of these positions after its first token."""
    brk = np.zeros(corpus.N, bool)
    ds = corpus.doc_starts[:-1]
    brk[ds[ds < corpus.N]] = True
    if within_s and corpus.N > 1:
        brk[1:] |= corpus.sent[1:] != corpus.sent[:-1]
    return brk


def valid_starts(keep: np.ndarray, brk: np.ndarray, span: int) -> np.ndarray:
    """Positions p where tokens p … p+span-1 are all kept and none of p+1 … p+span-1 starts a
    document or a sentence (brk)."""
    N = len(keep)
    if span > N:
        return np.zeros(0, np.int64)
    if span == 1:
        return np.flatnonzero(keep)
    bad = np.zeros(N + 1, np.int32)
    np.cumsum(~keep, out=bad[1:])
    brc = np.zeros(N + 1, np.int32)
    np.cumsum(brk, out=brc[1:])
    ok = bad[span:] == bad[:N + 1 - span]                      # no excluded token in the span
    ok &= brc[span:N + 1] == brc[1:N + 2 - span]               # no break after its first token
    return np.flatnonzero(ok)


def occurrences(corpus, keep: np.ndarray, n: int, k: int, within_s: bool):
    """[(offsets, start positions)] for every gap pattern."""
    brk = segment_breaks(corpus, within_s) if n > 1 else None
    by_span = {}
    out = []
    for offs in gap_patterns(n, k):
        span = offs[-1] + 1
        if span not in by_span:
            by_span[span] = valid_starts(keep, brk, span)
        out.append((offs, by_span[span]))
    return out


def uniq(x: np.ndarray, counts: bool = False):
    """Sorted distinct values of an integer array (and their counts): np.unique by sorting, which is
    several times faster than the hash-based path of recent numpy on large int64 arrays."""
    s = np.sort(x)
    if not len(s):
        return (s, np.zeros(0, np.int64)) if counts else s
    first = np.empty(len(s), bool)
    first[0] = True
    np.not_equal(s[1:], s[:-1], out=first[1:])
    u = s[first]
    if not counts:
        return u
    starts = np.flatnonzero(first)
    return u, np.diff(np.append(starts, len(s)))


def encode(groups, V: int):
    """groups: [(column of item ids, start positions, offsets)], all in one id space of size V.
    Returns (type id per occurrence for each group, dictionaries, number of types).
    The type ids of n-grams are exact: each step replaces (prefix type, next item) by its rank
    among the distinct pairs of all groups; dictionaries[j-1] holds those pairs (prefix * V + id)
    for step j, which decode() inverts. For n = 1 the type is the item id itself."""
    if not groups:
        return [], [], V
    n = len(groups[0][2])
    cur = [col[st + offs[0]].astype(np.int64) for col, st, offs in groups]
    dicts = []
    T = V
    for j in range(1, n):
        pairs = [c * V + col[st + offs[j]].astype(np.int64) for c, (col, st, offs) in zip(cur, groups)]
        u = uniq(np.concatenate([uniq(p) for p in pairs]))
        cur = [np.searchsorted(u, p) for p in pairs]
        dicts.append(u)
        T = len(u)
        del pairs
    return cur, dicts, T


def decode(types: np.ndarray, dicts, V: int) -> np.ndarray:
    """Item ids (len(types) × n) of n-gram types numbered by encode()."""
    types = np.asarray(types, np.int64)
    n = len(dicts) + 1
    ids = np.empty((len(types), n), np.int64)
    x = types
    for j in range(n - 1, 0, -1):
        v = dicts[j - 1][x]
        ids[:, j] = v % V
        x = v // V
    ids[:, 0] = x
    return ids


def item_string(lex, row) -> str:
    return " ".join(lex[int(i)] for i in row)


def check_params(n: int, k: int):
    if not 1 <= n <= MAX_N:
        raise ValueError(f"The n-gram size must be between 1 and {MAX_N}")
    if not 0 <= k <= MAX_SKIP:
        raise ValueError(f"The number of skipped tokens must be between 0 and {MAX_SKIP}")
    if n == 1 and k:
        raise ValueError("Skipped tokens apply only to n-grams of 2 items or more")


def count(sources, n: int, k: int, within_s: bool, V: int):
    """sources: [(corpus, column in the common id space, keep mask)]. Returns, per source, the
    type id, document and start position of every occurrence, plus the dictionaries and the
    number of types."""
    groups, owner = [], []
    for si, (c, col, keep) in enumerate(sources):
        for offs, st in occurrences(c, keep, n, k, within_s):
            groups.append((col, st, offs))
            owner.append(si)
    m = sum(len(st) for _, st, _ in groups)
    if m > MAX_OCCURRENCES:
        raise ValueError(f"Too many n-gram occurrences to count ({m:,}): choose a subcorpus, fewer skipped "
                         f"tokens or a smaller n")
    g, dicts, T = encode(groups, V)
    res = []
    for si, (c, _, _) in enumerate(sources):
        idx = [i for i, o in enumerate(owner) if o == si]
        if idx:
            gi = np.concatenate([g[i] for i in idx])
            st = np.concatenate([groups[i][1] for i in idx])
        else:
            gi = np.zeros(0, np.int64)
            st = np.zeros(0, np.int64)
        if k:   # one occurrence per start position, however many gap patterns give the type there
            u = uniq(gi * c.N + st)
            gi, st = u // c.N, u % c.N
        res.append((gi, c.doc_id[st].astype(np.int64), st))
    return res, dicts, T


def doc_counts(g, doc, n_docs):
    """Non-zero (type, document, count) triples of occurrences."""
    key = g * n_docs + doc
    u, cnt = uniq(key, counts=True)
    return u // n_docs, u % n_docs, cnt


# the tokens of a counting unit in CQL (Corpus.unit_masks). Letters only: a word made of letters, or
# with a part between hyphens made of letters
UNIT_CQL = {"words": 'pos!="PUNCT|SYM|SPACE"', "nopunctnum": 'pos!="PUNCT|SYM|SPACE|NUM"',
            "alpha": r'word="([^-]+-)*[^\W\d_]+(-[^-]+)*"'}


def ngram_cql(attr: str, items: list[str], k: int, within_s: bool, unit: str, mixed=()) -> str:
    """A CQL query that finds the places of an n-gram (for its concordance). Contiguous n-grams:
    the items in sequence; skip-grams: up to k tokens of the unit between consecutive items, and
    a global condition on the total span. With `within s` when n-grams stay in sentences.
    mixed: the items that also occur as tokens outside the unit (a word tagged as a number or a
    symbol in places), which need the condition of the unit to give the lines counted."""
    cond = UNIT_CQL.get(unit)

    def tok(x):
        return '[%s=="%s"%s]' % (attr, x.replace("\\", "\\\\").replace('"', '\\"'),
                                 f" & {cond}" if cond and x in mixed else "")
    n = len(items)
    if k == 0 or n == 1:
        q = " ".join(tok(x) for x in items)
    else:
        gap = f"[{cond or ''}]{{0,{k}}}"
        if n == 2:
            q = f"{tok(items[0])} {gap} {tok(items[1])}"
        else:
            parts = [f"{j + 1}:{tok(x)}" for j, x in enumerate(items)]
            q = f" {gap} ".join(parts) + f" & distance(1, {n}) <= {n - 1 + k}"
    if within_s and n > 1:
        q += " within s"
    return q


def compile_filter(item_regex: str):
    if not item_regex:
        return None
    try:
        return re.compile(item_regex)
    except re.error as ex:
        raise ValueError(f"Invalid item filter: {ex}") from None


def table(corpus, dm: np.ndarray, attr: str, unit: str, n: int, k: int, within_s: bool) -> dict:
    """Every item (n = 1) or every n-gram seen at least twice (n >= 2) of the documents dm, with
    its frequency, range, DP, DPnorm and ARF. N-grams seen once are counted in the totals."""
    check_params(n, k)
    if attr not in corpus.attrs:
        raise ValueError(f"Unknown attribute {attr}")
    if unit not in corpus.unit_masks:
        raise ValueError(f"Unknown counting unit {unit}")
    keep = dm[corpus.doc_id]
    um = corpus.unit_masks[unit]
    if um is not None:
        keep = keep & um
    col = corpus.attr(attr)
    V = len(corpus.lexicon(attr))
    sizes = corpus._per_doc_sum(keep)                    # tokens of the unit per document
    N = int(sizes.sum())
    parts = dm & (sizes > 0)
    rank = np.cumsum(keep, dtype=np.int64) - 1           # position in the text made of kept tokens
    (res,), dicts, T = count([(corpus, col, keep)], n, k, within_s, V)
    g, doc, st = res
    f_all = np.bincount(g, minlength=T)
    occ = int(len(g))
    n_types = int((f_all > 0).sum())
    floor = 1 if n == 1 else 2
    kept = np.flatnonzero(f_all >= floor)
    newid = np.full(T, -1, np.int64)
    newid[kept] = np.arange(len(kept))
    sel = newid[g] >= 0
    g2, doc2, pos2 = newid[g[sel]], doc[sel], rank[st[sel]]
    del g, doc, st, sel
    f = f_all[kept]
    item, part, cnt = doc_counts(g2, doc2, corpus.n_docs)
    rng = np.bincount(item, minlength=len(kept))
    disp = None
    if parts.sum() >= 2:
        disp = stats.dp_sparse(item, part, cnt, f, sizes, parts)
    arf = np.ones(len(kept))
    multi = f[g2] >= 2
    if multi.any():
        gid, _, a = stats.arf_grouped(g2[multi], pos2[multi], N)
        arf[gid] = a
    ids = kept[:, None] if n == 1 else decode(kept, dicts, V)
    return {"ids": ids.astype(np.int32), "f": f, "range": rng, "arf": arf,
            **{k: (None if disp is None else disp[k]) for k in ("dp", "dp_norm", "sd", "cv", "juilland_d")},
            "N": N, "parts": int(parts.sum()), "occurrences": occ, "types": n_types,
            "attr": attr, "unit": unit, "n": n, "skip": k, "within_s": within_s}
