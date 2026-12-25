# SPDX-License-Identifier: GPL-3.0-or-later
"""CQL structures and MU queries: <s/>|<doc/> containing / !containing, !within, within (<s/> containing ...),
(meet A B lo hi | s | doc), (union A B). Hand counts on the hand corpus (see test_cql.py for its token
positions) and brute-force comparisons on the random corpus."""
import re

import numpy as np
import pytest

from app.cql import CQLError


def spans(c, q, **kw):
    s, e = c.hits(q, **kw)
    return list(zip(s.tolist(), e.tolist()))


def starts(c, q, **kw):
    return c.hits(q, **kw)[0].tolist()


# sentences of the hand corpus: [0, 7) [7, 13) | [13, 17) [17, 23) | [23, 28) [28, 31) | [31, 41)
@pytest.mark.parametrize("q, expected", [
    ('<s/> containing [lemma="fear"]', [(0, 7), (13, 17), (28, 31), (31, 41)]),
    ('<s> containing [lemma="fear"]', [(0, 7), (13, 17), (28, 31), (31, 41)]),
    ('<s/> containing [lemma="fear"] !containing [lc="of"]', [(13, 17), (28, 31)]),
    ('<s/> containing [lemma="fear"] not containing [lc="of"]', [(13, 17), (28, 31)]),
    ('<s/> !containing [lemma="fear"]', [(7, 13), (17, 23), (23, 28)]),
    ('<s/> containing [lc="of"] containing [lemma="afraid"]', [(7, 13), (31, 41)]),   # both, any order
    ('<s/> containing [lemma="fear"] []{0,2} [lc="of"]', [(0, 7)]),
    ('<s/> containing [lc="\\."] [lc="fear"]', []),                     # a match crossing sentences is not inside one
    ('<doc/> containing "Terror"', [(13, 23)]),
    ('<doc speaker="B"/> containing [lemma="fear"]', [(13, 23), (23, 31)]),
    ('<doc/> !containing [lemma="afraid"]', [(13, 23), (23, 31)]),
    ('<text year="20(01|13)"/> containing [lemma="afraid"]', [(0, 13), (31, 41)]),
])
def test_structures(hand_corpus, q, expected):
    assert spans(hand_corpus, q) == expected


@pytest.mark.parametrize("q, expected", [
    ('[lemma="fear"] !within <doc speaker="B"/>', [1, 3, 5, 34]),
    ('[lemma="fear"] not within <doc speaker="B|C"/>', [1, 3, 5]),
    ('[lemma="fear"] !within <doc speaker="A"/> !within <doc year="2013"/>', [14, 28, 30]),
    ('[lemma="fear"] within <doc speaker="B"/> !within <doc year="2009"/>', [14]),
    ('[word="\\."] [] !within s', [6, 16, 27]),
    ('[word="\\."] []', [6, 16, 27]),                                  # the same: never within a sentence
    ('[lemma="fear"] [] !within <s/>', []),
    ('[lemma="fear"] within (<s/> containing [lc="of"])', [1, 3, 5, 34]),
    ('[lemma="fear"] !within (<s/> containing [lc="of"])', [14, 28, 30]),
    ('[lemma="fear"] within (<doc/> containing "Terror")', [14]),
    ('[lemma="fear"] within (<doc/> containing [lemma="afraid"] !containing [lc="and"])', [1, 3, 5]),
    ('[lemma="fear"] within (<s/> containing [lc=","]) within <doc year="2009"/>', [28, 30]),
    ('([lemma="fear"] within (<s/> containing [lc="of"])) & match.lc != "fear"', []),
    ('1:[lemma="fear"] within (<s/> containing [lc="of"]) & 1.tag = "NN"', [3, 5, 34]),
])
def test_within_clauses(hand_corpus, q, expected):
    assert starts(hand_corpus, q) == expected


@pytest.mark.parametrize("q, expected", [
    ('(meet [lemma="fear"] [lc="of"] 1 1)', [3]),
    ('(meet [lemma="fear"] [lc="of"] -1 -1)', [5]),
    ('(meet [lemma="fear"] [lc="of"] -3 3)', [1, 3, 5, 34]),
    ('(meet [lemma="fear"] [lc="the"] -1 1)', [1, 3]),
    ('(meet [lemma="fear"] [lemma="fear"] 0 0)', [1, 3, 5, 14, 28, 30, 34]),   # offset 0: the token itself (CWB)
    ('(meet [lemma="fear"] [lemma="fear"] 1 2)', [1, 3, 28]),
    ('(meet [lemma="fear"] [lc="of"] 1 3)', [1, 3]),
    ('(meet [lc="fear"] [lc="of"] 1 1)', [3]),                              # not 30: 30 fear | 31 of crosses documents
    ('(meet [lemma="fear"] [lc="of"] s)', [1, 3, 5, 34]),
    ('MU(meet [lemma="fear"] [lc="of"] s)', [1, 3, 5, 34]),
    ('(meet [lemma="fear"] [lc="change"] doc)', [1, 3, 5]),
    ('(meet [lemma="fear"] [lemma="afraid"] s)', [34]),
    ('(union "I" "We")', [0, 13]),
    ('(union [lemma="fear"] [lemma="terror"])', [1, 3, 5, 14, 17, 28, 30, 32, 34]),
    ('(meet (union [lemma="fear"] [lemma="terror"]) [lc="and"] doc)', [32, 34]),
    ('(meet (meet [lemma="fear"] [lc="of"] 1 1) [lc="the"] -1 -1)', [3]),
    ('(union (meet [lemma="fear"] [lc="of"] 1 1) (meet [lemma="terror"] [lc="of"] 1 1))', [3, 17]),
    ('MU(union (meet "fear" "of" 1 1) "Terror")', [3, 17]),
])
def test_meet_union(hand_corpus, q, expected):
    s, e = hand_corpus.hits(q)
    assert s.tolist() == expected and (e == s + 1).all()


def test_subcorpus_and_doc_mask(hand_corpus):
    sid = hand_corpus.save_subcorpus("B only", {"speaker": ["B"]}, {})
    sid = sid["id"] if isinstance(sid, dict) else sid
    try:
        assert spans(hand_corpus, '<s/> containing [lemma="fear"]', sid=sid) == [(13, 17), (28, 31)]
        assert starts(hand_corpus, '(meet [lemma="fear"] [lc="of"] -3 3)', sid=sid) == []
        assert starts(hand_corpus, '(union "I" "We")', sid=sid) == [13]
        assert starts(hand_corpus, '[lemma="fear"] within (<s/> containing [lc=","])', sid=sid) == [28, 30]
    finally:
        hand_corpus.delete_subcorpus(sid)
    # !within <doc> narrows the documents searched (relative frequencies use their size)
    m = hand_corpus.query_doc_mask('[lemma="fear"] !within <doc speaker="B"/>')
    assert m.tolist() == [True, False, False, True]


@pytest.mark.parametrize("q", [
    '<s/>', '<s/> "fear"', '<p/> containing "fear"', '"fear" containing "of"',
    '<s/> containing "fear" within s', '<s/> containing ("fear" within s)',
    '<s/> containing "fear" & 1.lc = "x"', '"fear" !within <doc/>', '"fear" within ("of")',
    '(meet "fear" "of")', '(meet "fear" "of" 3 1)', '(meet "fear" "of" -1 1) within s',
    '(meet "fear" ("of" "the") 1 1)', '(meet 1:"fear" "of" 1 1)', '(meet [lemma = a.lemma] "of" 1 1)',
    '(union "fear")', 'MU("fear")', 'MU(meet "fear" "of" 1 1', '(meet "fear" "of" 1 1) & 1.lc = "a"',
])
def test_errors(hand_corpus, q):
    with pytest.raises(CQLError):
        hand_corpus.hits(q)


# --------------------------------------------------------------------------- brute force
ITEMS = [("lemma", "fear"), ("lc", "fear|hope"), ("tag", "N.*"), ("pos", "ADJ|ADV"), ("lemma", "be"),
         ("lc", ".*e"), ("tag", "\\."), ("pos", "VERB")]


def _hit(c, attr, rx):
    lex = c.lexicon(attr)
    r = re.compile(rx)
    ok = np.array([r.fullmatch(x) is not None for x in lex])
    return ok[np.asarray(c.attr(attr))]


def _units(c, kind):
    """(start, end) of every sentence or document."""
    if kind == "doc":
        return [(int(c.doc_starts[d]), int(c.doc_starts[d + 1])) for d in range(c.n_docs)]
    out, a = [], 0
    for p in range(1, c.N + 1):
        if p == c.N or c.sent[p] != c.sent[a]:
            out.append((a, p))
            a = p
    return out


@pytest.mark.parametrize("kind", ["s", "doc"])
def test_containing_brute_force(random_corpus, kind):
    c = random_corpus
    rng = np.random.default_rng(1 if kind == "s" else 2)
    units = _units(c, kind)
    for _ in range(10):
        (a1, v1), (a2, v2) = (ITEMS[i] for i in rng.integers(0, len(ITEMS), 2))
        neg = bool(rng.integers(0, 2))
        q = f'<{kind}/> containing [{a1}="{v1}"] {"!" if neg else ""}containing [{a2}="{v2}"]'
        h1, h2 = _hit(c, a1, v1), _hit(c, a2, v2)
        want = [(a, b) for a, b in units if h1[a:b].any() and h2[a:b].any() != neg]
        assert spans(c, q) == want, q


def test_two_token_containing_brute_force(random_corpus):
    c = random_corpus
    h1, h2 = _hit(c, "tag", "DT|JJ"), _hit(c, "tag", "N.*")
    want = [(a, b) for a, b in _units(c, "s") if (h1[a:b - 1] & h2[a + 1:b]).any()]
    assert spans(c, '<s/> containing [tag="DT|JJ"] [tag="N.*"]') == want


def test_within_struct_brute_force(random_corpus):
    c = random_corpus
    h, x = _hit(c, "lemma", "be"), _hit(c, "pos", "ADJ|ADV")
    good = {i for i, (a, b) in enumerate(_units(c, "s")) if x[a:b].any()}
    sid = np.asarray(c.sent)
    pos = np.flatnonzero(h)
    assert starts(c, '[lemma="be"] within (<s/> containing [pos="ADJ|ADV"])') == \
        [int(p) for p in pos if sid[p] in good]
    assert starts(c, '[lemma="be"] !within (<s/> containing [pos="ADJ|ADV"])') == \
        [int(p) for p in pos if sid[p] not in good]
    # !within s: two-token matches that cross a sentence boundary, within s: the others
    both = starts(c, '[tag="\\."] []')
    out, inn = starts(c, '[tag="\\."] [] !within s'), starts(c, '[tag="\\."] [] within s')
    assert sorted(out + inn) == both and all(sid[p] != sid[p + 1] for p in out)


@pytest.mark.parametrize("window", [(-3, 3), (1, 2), (-2, -1), (0, 0), (-1, 4), (2, 5), ("s",), ("doc",)])
def test_meet_brute_force(random_corpus, window):
    c = random_corpus
    a, b = _hit(c, "lemma", "fear|hope|be"), _hit(c, "tag", "N.*|JJ")
    sid, did = np.asarray(c.sent), np.asarray(c.doc_id)
    want = []
    for p in np.flatnonzero(a):
        if window == ("s",):
            win = np.flatnonzero(sid == sid[p])
        elif window == ("doc",):
            win = np.flatnonzero(did == did[p])
        else:
            win = [q for q in range(p + window[0], p + window[1] + 1) if 0 <= q < c.N and did[q] == did[p]]
        if b[win].any():
            want.append(int(p))
    w = " ".join(map(str, window))
    assert starts(c, f'(meet [lemma="fear|hope|be"] [tag="N.*|JJ"] {w})') == want
    union = sorted(set(np.flatnonzero(a).tolist()) | set(np.flatnonzero(b).tolist()))
    assert starts(c, '(union [lemma="fear|hope|be"] [tag="N.*|JJ"])') == union


def test_kwic_shows_the_start_of_long_matches(hand_corpus, monkeypatch):
    monkeypatch.setattr(type(hand_corpus), "KWIC_NODE_MAX", 5)
    res = hand_corpus.kwic('<doc/> containing "Terror"', page_size=10)
    (ln,) = res["lines"]
    assert (ln["start"], ln["end"]) == (13, 23)
    assert [t[0] for t in ln["node"]] == ["We", "fear", "nothing", ".", "Terror"] and ln["node_more"] == 5
    assert [t[0] for t in ln["right"]] == []            # the match ends with the document
    short = hand_corpus.kwic('"Terror"')["lines"][0]
    assert short["node_more"] == 0 and len(short["node"]) == 1
    # the export has the whole match
    rows = list(hand_corpus.kwic_all('<doc/> containing "Terror"')[1])
    assert rows[0][3] == "We fear nothing . Terror of war is real ."    # the factory puts spaces everywhere
