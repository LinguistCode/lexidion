# SPDX-License-Identifier: GPL-3.0-or-later
"""
A CQL (Corpus Query Language) engine over a positional numpy index.

Supported syntax (the core of Sketch Engine / CWB CQL):

  "fear"                      bare string: regex on the default attribute
  [lemma="fear"]              attribute = regex (full match)
  [word!="the"]               negated regex
  [lc=="a.b"]                 literal comparison (no regex; \\\\ is a backslash, \\" a quote)
  [lemma="fear" & tag="N.*"]  boolean & | ! and parentheses inside brackets
  "terror"%c                  %c flag: case-insensitive
  []                          any token
  X? X* X+ X{2} X{1,3} X{,3} X{2,}   repetition of a token or a (group)
  ( A B | C )                 grouping and alternation of sequences
  ... within s                matches may not cross a sentence boundary
  ... within <doc author="Hugo|Sand" year="18[56]." />
                              restrict to documents whose metadata match; conditions on
                              the same attribute add up, and a name that is not a plain
                              word goes in quotes: <doc "text type"="novel"/>
  ... !within <s/>            (also `not within`) matches that cross a sentence boundary
  ... !within <doc year="2001"/>   matches outside the documents whose metadata match
  ... within (<s/> containing "fear")   matches inside a sentence (document) that
                              contains a match of the inner query; !within: outside one

Structures (Sketch Engine; the match is the whole structure):

  <s/> containing "fear"      sentences with a match of the query inside them
  <s/> containing "fear" !containing "hope"   (also `not containing`); clauses are
                              conjoined, in any order of their matches; within <doc .../>
                              and !within <doc .../> may follow
  <doc year="200."/> containing [lemma="war"]   documents (metadata as in within)

Meet and union (CWB CQP MU queries; Sketch Engine since manatee 2.28):

  (meet A B -3 3)             the tokens matching A with a token matching B at an
                              offset from -3 to 3 (bounds included; offset 0 is A's own
                              token, as in CWB), in the same document
  (meet A B s)                ... with B in the same sentence (also doc)
  (union A B)                 the tokens matching A or B
  MU(meet A B 1 2)            CWB spelling, same query
  A and B are token patterns ([...] or "...") or nested (meet ...) / (union ...).
  The match is A's token. Meet and union are whole queries: no containing, labels or
  global conditions, and only within <doc .../> or !within <doc .../> after them.

Labels and global conditions (Sketch Engine >= manatee 2.32; CWB CQP 4.1):

  1:[tag="N.*"] adj:"big"     a label (digits or a name) on a token pattern
                              stores the position of the token it matched
  ... & 1.lemma = 2.lemma     global condition, after the query (Sketch Engine)
  ... :: a.lemma = b.lemma    same, CQP spelling
  (A within <s/>) & ...       a within clause may sit in the parenthesised query
  1.tag = 2.tag   1.lc != 2.lc       label vs label: string (in)equality, no regex
  1.lemma = "be|have"         label vs string: regex (== / !== literal), %c allowed
  f(1.lemma) > 10000          corpus frequency of the value; < <= > >= = !=
  distance(1, 2) <= 3         signed distance 2 - 1 (also dist); distabs = |2 - 1|
  & | ! -> ( )                boolean operators; & binds tighter than |; -> implies
  a                           a bare label is true when the label is defined
  match, matchend             first and last token of the match, usable as labels
  [pos = a.pos]               label references inside a token pattern (CQP);
  [_.pos = "NN"]              _ is the current token; f(lemma) < 10 also works

A label on an optional pattern can be undefined; any comparison involving an
undefined label is false (CQP raises an error instead: test definedness with
`a -> ...`). A label on a repeated pattern holds the last token it matched.
Global conditions are applied before the longest match per start is chosen,
so a shorter match that satisfies them is kept.

Matches never cross document boundaries. For each start position the longest
match is kept. Unbounded repetitions (* and +) stop after MAX_REPEAT tokens.
"""
from __future__ import annotations

import re
import threading
from collections import OrderedDict
from dataclasses import dataclass, field

import numpy as np

MAX_REPEAT = 25
_REGEX_META = re.compile(r"[.^$*+?{}\[\]\\|()]")


class CQLError(ValueError):
    pass


# --------------------------------------------------------------------------- lexer
_TOKEN_RE = re.compile(r"""
    (?P<ws>\s+)
  | (?P<str>"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')
  | (?P<flag>%[a-z]+)
  | (?P<lref>(?:\d+|[^\W\d]\w*)\.[^\W\d]\w*(?![\w.]|-(?!>)))
  | (?P<op>!==|==|!=|::|->|<=|>=|[\[\](){},|&!=?*+<>/:])
  | (?P<num>-?\d+)
  | (?P<ident>[^\W\d](?:[\w.]|-(?!>))*)
""", re.X)


@dataclass
class Tok:
    kind: str
    value: str
    pos: int


def literal(s: str) -> str:
    """A CQL string for a literal comparison (== or !==) with s."""
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _both(a: str, b: str) -> str:
    """A regex that a value matches in full when it matches both a and b in full."""
    def scoped(rx):         # a leading (?i) is only allowed at the start of a whole pattern
        m = re.match(r"\(\?([aimsx]+)\)", rx)
        return f"(?{m[1]}:{rx[m.end():]})" if m else f"(?:{rx})"
    return f"(?={scoped(a)}\\Z){scoped(b)}"


def _add_filter(filters: dict, attr: str, rx: str):
    """Repeated conditions on a document attribute all apply."""
    filters[attr] = _both(filters[attr], rx) if attr in filters else rx


def lex(q: str) -> list[Tok]:
    out, i = [], 0
    while i < len(q):
        m = _TOKEN_RE.match(q, i)
        if not m:
            raise CQLError(f"Unexpected character {q[i]!r} at position {i + 1}")
        kind = m.lastgroup
        if kind != "ws":
            val = m.group(kind)
            if kind == "str":
                body = val[1:-1]
                # unescape only the quote character; keep other escapes for the regex
                val = body.replace("\\" + val[0], val[0])
            out.append(Tok(kind, val, i))
        i = m.end()
    out.append(Tok("eof", "", len(q)))
    return out


# --------------------------------------------------------------------------- AST
@dataclass
class Leaf:          # attribute test
    attr: str
    op: str          # "=", "!=", "==", "!=="
    value: str
    icase: bool = False


@dataclass
class Not:
    e: object


@dataclass
class And:
    a: object
    b: object


@dataclass
class Or:
    a: object
    b: object


@dataclass
class AnyTok:
    pass


@dataclass
class LabelRef:      # label.attr operand; label None = current token (_)
    label: str | None
    attr: str


@dataclass
class Str:           # string operand: regex (= !=) or literal (== !==)
    value: str
    icase: bool = False


@dataclass
class Num:
    value: int


@dataclass
class Freq:          # f(label.attr): corpus frequency of the value
    ref: LabelRef


@dataclass
class Dist:          # distance(a, b) = b - a; distabs = |b - a|
    a: str
    b: str
    absolute: bool = False


@dataclass
class Cmp:           # general comparison (label references, f(), distance())
    left: object
    op: str          # = != == !== < <= > >=
    right: object


@dataclass
class Defined:       # bare label: true when the label is set
    label: str


@dataclass
class Implies:
    a: object
    b: object


@dataclass
class TokenNode:
    expr: object
    label: int | None = None   # column of the label set by this token


@dataclass
class SeqNode:
    items: list


@dataclass
class AltNode:
    branches: list


@dataclass
class RepNode:
    item: object
    mn: int
    mx: int | None


@dataclass
class StructNode:    # <s/> or <doc .../> with containing clauses; a match is the whole structure
    kind: str        # "s" | "doc"
    doc_filters: dict
    clauses: list    # (negated, node)


@dataclass
class MeetNode:      # (meet a b lo hi) or (meet a b s|doc): the positions of a
    a: object
    b: object
    lo: int = 0
    hi: int = 0
    struct: str | None = None


@dataclass
class UnionNode:
    a: object
    b: object


@dataclass
class Query:
    root: object
    within_s: bool = False
    doc_filters: dict = field(default_factory=dict)  # attr -> regex
    not_within_s: bool = False                       # matches must cross a sentence boundary
    doc_neg_filters: list = field(default_factory=list)   # !within <doc ...>: one dict per clause
    span_filters: list = field(default_factory=list)      # (negated, StructNode) of within (...)
    labels: list = field(default_factory=list)       # label names, by column
    condition: object = None                         # global condition


# --------------------------------------------------------------------------- parser
class Parser:
    SPECIAL = ("match", "matchend")

    def __init__(self, q: str, attrs: set[str], default_attr: str):
        self.toks = lex(q)
        self.i = 0
        self.attrs = attrs
        self.default_attr = default_attr
        self.q = Query(None)
        self.label_col: dict[str, int] = {}
        self.refs: list[tuple[str, Tok]] = []   # label references, checked at the end
        self.depth = 0                            # parenthesis depth (sequence level)
        self.within_group = None                  # group holding a within clause
        self.cur_label: str | None = None         # label of the token being parsed
        self.in_struct = False                    # parsing a containing clause

    @property
    def cur(self) -> Tok:
        return self.toks[self.i]

    def peek(self, k=1) -> Tok:
        return self.toks[min(self.i + k, len(self.toks) - 1)]

    def take(self, kind=None, value=None) -> Tok:
        t = self.cur
        if (kind and t.kind != kind) or (value is not None and t.value != value):
            want = value or kind
            got = t.value or "end of query"
            raise CQLError(f"Expected {want!r} but found {got!r} at position {t.pos + 1}")
        self.i += 1
        return t

    def accept(self, kind, value=None) -> Tok | None:
        t = self.cur
        if t.kind == kind and (value is None or t.value == value):
            self.i += 1
            return t
        return None

    def is_op(self, *values) -> bool:
        return self.cur.kind == "op" and self.cur.value in values

    def parse(self) -> Query:
        if self.cur.kind == "eof":
            raise CQLError("Empty query")
        q = self.q
        if self.at_mu():
            q.root = self.mu()
            self.doc_clauses(q, "Meet and union queries")
            if self.cur.kind != "eof":
                raise CQLError(f"meet and union can only be followed by within <doc …/> or !within <doc …/>: "
                               f"unexpected {self.cur.value!r} at position {self.cur.pos + 1}")
            if self.refs:
                raise CQLError(f"Labels cannot be used in meet and union (position {self.refs[0][1].pos + 1})")
            return q
        if self.is_op("<"):
            q.root = self.struct_query()
            self.doc_clauses(q, "<s/> and <doc/> queries")
            if self.cur.kind != "eof":
                raise CQLError(f"A <s/> or <doc/> query takes only containing and !containing clauses, then "
                               f"within <doc …/> or !within <doc …/>: "
                               f"unexpected {self.cur.value!r} at position {self.cur.pos + 1}")
        else:
            q.root = self.alt()
            if self.within_group is not None and q.root is not self.within_group:
                raise CQLError("A within clause inside parentheses must apply to the whole query: "
                               "(A within s) & …")
            self.within_clauses(q)
            if self.accept("op", "&") or self.accept("op", "::"):
                q.condition = self.g_implies()
                self.within_clauses(q)
            if self.word_at("containing"):
                raise CQLError(f"containing needs a structure on its left, as in <s/> containing … "
                               f"(position {self.cur.pos + 1})")
            if self.cur.kind != "eof":
                raise CQLError(f"Unexpected {self.cur.value!r} at position {self.cur.pos + 1}")
        for name, t in self.refs:
            if name not in self.label_col and name not in self.SPECIAL:
                raise CQLError(f"Label {name!r} at position {t.pos + 1} is not set anywhere in the query")
        q.labels = list(self.label_col)
        return q

    def word_at(self, word: str) -> bool:
        """At `word`, `!word` or `not word`."""
        c = self.cur
        if c.kind == "ident" and c.value == word:
            return True
        return ((c.kind == "op" and c.value == "!") or (c.kind == "ident" and c.value == "not")) and \
            self.peek().kind == "ident" and self.peek().value == word

    def take_word(self, word: str) -> bool | None:
        """Consume `word` (False), `!word` or `not word` (True: negated); None if not there."""
        if not self.word_at(word):
            return None
        neg = self.cur.value != word
        if neg:
            self.take()
        self.take()
        return neg

    def within_clauses(self, q: Query):
        while (neg := self.take_word("within")) is not None:
            self.within(q, neg)

    def doc_clauses(self, q: Query, what: str):
        """The within clauses of a whole-query form, which can only choose documents."""
        t = self.cur
        self.within_clauses(q)
        if q.within_s or q.not_within_s or q.span_filters:
            raise CQLError(f"{what} can only be restricted by within <doc …/> or !within <doc …/> "
                           f"(position {t.pos + 1})")

    def structure(self, bare: bool) -> tuple[str, dict]:
        """<s/>, <doc attr="regex" .../> (also <text .../>), or with bare, s and doc."""
        if not self.accept("op", "<"):
            if not bare:
                raise CQLError(f"Expected <s/> or <doc/> at position {self.cur.pos + 1}")
            name = self.take("ident").value
            if name == "s":
                return "s", {}
            if name in ("doc", "text"):
                return "doc", {}
            raise CQLError(f"Unknown structure {name!r}: use s or doc")
        name = self.take("ident").value
        filters = {}
        if name in ("doc", "text"):
            while self.cur.kind in ("ident", "lref", "str"):      # a name in quotes may hold spaces
                attr = self.take().value
                self.take("op", "=")
                _add_filter(filters, attr, self.take("str").value)
        elif name != "s":
            raise CQLError(f"Unknown structure <{name}>: use <s/> or <doc .../>")
        self.accept("op", "/")
        self.take("op", ">")
        return ("s" if name == "s" else "doc"), filters

    def within(self, q: Query, neg: bool = False):
        if self.in_struct:
            raise CQLError(f"within cannot be used inside a containing clause (position {self.cur.pos + 1})")
        if self.accept("op", "("):
            if not self.is_op("<"):
                raise CQLError(f"within (...) takes a structure query, as in within (<s/> containing …) "
                               f"(position {self.cur.pos + 1})")
            sq = self.struct_query()
            self.take("op", ")")
            q.span_filters.append((neg, sq))
            if sq.kind == "s" and not neg:
                q.within_s = True
            return
        kind, filters = self.structure(bare=True)
        if kind == "s":
            if neg:
                q.not_within_s = True
            else:
                q.within_s = True
        elif neg:
            if not filters:
                raise CQLError("Every match is inside a document: !within <doc/> needs attributes, "
                               "as in !within <doc year=\"2001\"/>")
            q.doc_neg_filters.append(filters)
        else:
            for attr, rx in filters.items():
                _add_filter(q.doc_filters, attr, rx)

    def struct_query(self) -> StructNode:
        kind, filters = self.structure(bare=False)
        clauses = []
        while (neg := self.take_word("containing")) is not None:
            self.in_struct = True
            try:
                clauses.append((neg, self.alt()))
            finally:
                self.in_struct = False
        if not clauses:
            raise CQLError(f"<{kind}/> must be followed by containing or !containing "
                           f"(position {self.cur.pos + 1})")
        return StructNode(kind, filters, clauses)

    # meet and union (CWB MU queries)
    def at_mu(self) -> bool:
        c, n = self.cur, self.peek()
        return (c.kind == "ident" and c.value == "MU" and n.kind == "op" and n.value == "(") or \
            (c.kind == "op" and c.value == "(" and n.kind == "ident" and n.value in ("meet", "union"))

    def mu(self):
        wrapped = self.cur.kind == "ident"
        if wrapped:
            self.take()
            self.take("op", "(")
            if not (self.cur.kind == "ident" and self.cur.value in ("meet", "union")):
                raise CQLError(f"MU( must be followed by meet or union (position {self.cur.pos + 1})")
            node = self.mu_clause(opened=True)
            self.take("op", ")")
            return node
        return self.mu_clause()

    def mu_clause(self, opened: bool = False):
        if not opened:
            self.take("op", "(")
        op = self.take("ident").value
        a, b = self.mu_arg(), self.mu_arg()
        if op == "union":
            node = UnionNode(a, b)
        elif self.cur.kind == "ident" and self.cur.value in ("s", "doc", "text"):
            node = MeetNode(a, b, struct="s" if self.take().value == "s" else "doc")
        elif self.cur.kind == "num":
            t = self.take()
            lo, hi = int(t.value), int(self.take("num").value)
            if lo > hi:
                raise CQLError(f"meet window {lo} {hi}: the first offset must not exceed the second "
                               f"(position {t.pos + 1})")
            node = MeetNode(a, b, lo, hi)
        else:
            raise CQLError(f"meet needs a window (two offsets, as in -3 3) or s or doc after its two "
                           f"arguments (position {self.cur.pos + 1})")
        if not opened:
            self.take("op", ")")
        return node

    def mu_arg(self):
        if self.is_op("(") and self.peek().kind == "ident" and self.peek().value in ("meet", "union"):
            return self.mu_clause()
        if self.cur.kind == "str" or self.is_op("["):
            return self.atom()
        got = self.cur.value or "end of query"
        raise CQLError(f"meet and union take token patterns ([...] or \"...\") or (meet ...) / (union ...); "
                       f"found {got!r} at position {self.cur.pos + 1}")

    # sequence level
    def at_label(self) -> bool:
        return (self.cur.kind == "ident" or self.cur.kind == "num" and self.cur.value.isdigit()) and self.peek().kind == "op" and self.peek().value == ":"

    def alt(self):
        branches = [self.seq()]
        while self.accept("op", "|"):
            branches.append(self.seq())
        return branches[0] if len(branches) == 1 else AltNode(branches)

    def seq(self):
        items = []
        while self.cur.kind == "str" or self.is_op("[", "(") or self.at_label():
            items.append(self.repeat())
        if not items:
            got = self.cur.value or "end of query"
            raise CQLError(f"Expected a token like [lemma=\"...\"] or \"...\" but found {got!r} at position {self.cur.pos + 1}")
        return items[0] if len(items) == 1 else SeqNode(items)

    def repeat(self):
        item = self.atom()
        while True:
            if self.accept("op", "?"):
                item = RepNode(item, 0, 1)
            elif self.accept("op", "*"):
                item = RepNode(item, 0, None)
            elif self.accept("op", "+"):
                item = RepNode(item, 1, None)
            elif self.cur.kind == "op" and self.cur.value == "{":
                self.take()
                mn = int(self.take("num").value) if self.cur.kind == "num" else 0
                mx: int | None = mn
                if self.accept("op", ","):
                    mx = int(self.take("num").value) if self.cur.kind == "num" else None
                self.take("op", "}")
                if mn < 0 or (mx is not None and mx < mn):
                    raise CQLError(f"Bad repetition {{{mn},{mx}}}")
                item = RepNode(item, mn, mx)
            else:
                return item

    def atom(self):
        label = None
        if self.at_label():
            t = self.take()
            self.take("op", ":")
            label = t.value
            if label in self.SPECIAL or label == "_":
                raise CQLError(f"{label!r} is reserved and cannot be used as a label")
            if not (self.cur.kind == "str" or self.is_op("[")):
                raise CQLError(f"A label must be followed by a token pattern [...] or \"...\" "
                               f"(position {self.cur.pos + 1})")
            col = self.label_col.setdefault(label, len(self.label_col))
        if self.accept("op", "("):
            self.depth += 1
            node = self.alt()
            if self.word_at("within"):
                if self.depth != 1 or self.within_group is not None or self.in_struct:
                    raise CQLError(f"Unexpected 'within' at position {self.cur.pos + 1}")
                self.within_clauses(self.q)
                self.take("op", ")")
                self.depth -= 1
                self.within_group = node
                return node
            self.take("op", ")")
            self.depth -= 1
            return node
        self.cur_label = label
        try:
            if self.cur.kind == "str":
                val = self.take().value
                icase = self.flags()
                expr = Leaf(self.default_attr, "=", val, icase)
            else:
                self.take("op", "[")
                if self.accept("op", "]"):
                    expr = AnyTok()
                else:
                    expr = self.or_expr()
                    self.take("op", "]")
        finally:
            self.cur_label = None
        return TokenNode(expr, None if label is None else col)

    def flags(self) -> bool:
        icase = False
        while self.cur.kind == "flag":
            f = self.take().value
            if "c" in f:
                icase = True
        return icase

    # operands shared by token constraints and global conditions
    def check_attr(self, attr: str, t: Tok):
        if attr not in self.attrs:
            raise CQLError(f"Unknown attribute {attr!r} at position {t.pos + 1}; "
                           f"available: {', '.join(sorted(self.attrs))}")

    def ref(self, label: str, t: Tok, in_token: bool) -> str | None:
        """Validate a label name; return None for the current token."""
        if label == "_":
            if not in_token:
                raise CQLError(f"'_' (this token) is only allowed inside [...] (position {t.pos + 1})")
            return None
        if in_token and label == self.cur_label:
            raise CQLError(f"A token cannot refer to its own label {label!r}; use _ (position {t.pos + 1})")
        if in_token and label in self.SPECIAL:
            raise CQLError(f"{label!r} can only be used in a global condition (position {t.pos + 1})")
        self.refs.append((label, t))
        return label

    def lref(self, in_token: bool) -> LabelRef:
        t = self.take("lref")
        label, attr = t.value.split(".", 1)
        self.check_attr(attr, t)
        return LabelRef(self.ref(label, t, in_token), attr)

    def label_name(self, in_token: bool) -> str | None:
        t = self.cur
        if t.kind not in ("num", "ident") or t.value.startswith("-"):
            raise CQLError(f"Expected a label but found {t.value or 'end of query'!r} at position {t.pos + 1}")
        self.take()
        return self.ref(t.value, t, in_token)

    def func(self, in_token: bool):
        """f(...), distance(...), dist(...), distabs(...); the name is the current token."""
        name = self.take("ident").value
        self.take("op", "(")
        if name == "f":
            if self.cur.kind == "ident" and in_token:          # f(lemma): current token
                t = self.take()
                self.check_attr(t.value, t)
                r = LabelRef(None, t.value)
            else:
                r = self.lref(in_token)
            self.take("op", ")")
            return Freq(r)
        a = self.label_name(in_token)
        self.take("op", ",")
        b = self.label_name(in_token)
        self.take("op", ")")
        if None in (a, b):
            raise CQLError(f"{name}() needs two labels")
        return Dist(a, b, name == "distabs")

    def at_func(self) -> bool:
        return (self.cur.kind == "ident" and self.cur.value in ("f", "distance", "dist", "distabs")
                and self.peek().kind == "op" and self.peek().value == "(")

    def operand(self, in_token: bool):
        if self.cur.kind == "str":
            v = self.take().value
            return Str(v, self.flags())
        if self.cur.kind == "num":
            return Num(int(self.take().value))
        if self.cur.kind == "lref":
            return self.lref(in_token)
        if self.at_func():
            return self.func(in_token)
        if in_token and self.cur.kind == "ident":
            t = self.take()
            self.check_attr(t.value, t)
            return LabelRef(None, t.value)
        got = self.cur.value or "end of query"
        raise CQLError(f"Expected a value but found {got!r} at position {self.cur.pos + 1}")

    def comparison(self, in_token: bool):
        start = self.cur
        left = self.operand(in_token)
        if not self.is_op("=", "!=", "==", "!==", "<", "<=", ">", ">="):
            raise CQLError(f"Expected a comparison operator at position {self.cur.pos + 1}")
        op = self.take().value
        right = self.operand(in_token)
        if isinstance(left, (Str, Num)) and not isinstance(right, (Str, Num)):
            left, right = right, left
            op = {"<": ">", ">": "<", "<=": ">=", ">=": "<="}.get(op, op)
        numeric = (Freq, Dist, Num)
        if isinstance(left, numeric) or isinstance(right, numeric):
            if isinstance(left, Num):
                raise CQLError(f"Comparison of two constants (position {start.pos + 1})")
            if not (isinstance(left, numeric) and isinstance(right, numeric)):
                raise CQLError(f"f(), distance() and numbers compare only with numbers (position {start.pos + 1})")
            if op in ("==", "!=="):
                op = op[:-1] if op == "!==" else "="
        else:
            if op in ("==", "!=="):          # literal strings: \\ stands for one backslash
                for o in (left, right):
                    if isinstance(o, Str):
                        o.value = o.value.replace("\\\\", "\\")
            if op in ("<", "<=", ">", ">="):
                raise CQLError(f"{op} compares numbers only (position {start.pos + 1})")
            if not isinstance(left, LabelRef):
                raise CQLError(f"A comparison needs an attribute on one side (position {start.pos + 1})")
            if isinstance(right, Str) and left.label is None:   # fast path: [attr = "regex"]
                return Leaf(left.attr, op, right.value, right.icase)
        return Cmp(left, op, right)

    # token level
    def or_expr(self):
        e = self.and_expr()
        while self.accept("op", "|"):
            e = Or(e, self.and_expr())
        return e

    def and_expr(self):
        e = self.not_expr()
        while self.accept("op", "&"):
            e = And(e, self.not_expr())
        return e

    def not_expr(self):
        if self.accept("op", "!"):
            return Not(self.not_expr())
        if self.accept("op", "("):
            e = self.or_expr()
            self.take("op", ")")
            return e
        if self.cur.kind == "ident" and not self.at_func():
            # plain attribute test, with the historical error messages
            t = self.cur
            if t.value not in self.attrs:
                raise CQLError(f"Unknown attribute {t.value!r}; available: {', '.join(sorted(self.attrs))}")
            if not self.peek().kind == "op" or self.peek().value not in ("=", "!=", "==", "!=="):
                raise CQLError(f"Expected = or != after {t.value} at position {self.peek().pos + 1}")
        return self.comparison(in_token=True)

    # global conditions: -> lowest, then |, then &, then !
    def g_implies(self):
        a = self.g_or()
        if self.accept("op", "->"):
            return Implies(a, self.g_implies())
        return a

    def g_or(self):
        e = self.g_and()
        while self.accept("op", "|"):
            e = Or(e, self.g_and())
        return e

    def g_and(self):
        e = self.g_not()
        while self.accept("op", "&"):
            e = And(e, self.g_not())
        return e

    def g_not(self):
        if self.accept("op", "!"):
            return Not(self.g_not())
        if self.accept("op", "("):
            e = self.g_implies()
            self.take("op", ")")
            return e
        if self.cur.kind in ("num", "ident") and not self.at_func() and not (
                self.peek().kind == "op" and self.peek().value in ("=", "!=", "==", "!==", "<", "<=", ">", ">=")):
            return Defined(self.label_name(in_token=False))
        return self.comparison(in_token=False)


def parse(q: str, attrs: set[str], default_attr: str = "word") -> Query:
    try:
        return Parser(q, attrs, default_attr).parse()
    except RecursionError:
        raise CQLError("Too many nested parentheses") from None


# --------------------------------------------------------------------------- evaluation
class Matcher:
    """Evaluates a parsed Query against a Corpus (see corpus.py)."""

    TABLE_CACHE_SIZE = 512

    def __init__(self, corpus):
        self.c = corpus
        # Per-instance cache of lexicon truth tables. (functools.lru_cache on the method
        # would be shared by the class and keep every corpus alive after it is unloaded.)
        self._tables: OrderedDict[tuple, np.ndarray] = OrderedDict()
        self._tables_lock = threading.Lock()
        self._freqs: dict = {}   # attr -> corpus frequency of each lexicon id, for f()
        self._xlats: dict = {}   # (src, dst) attr -> lexicon id translation

    def _table(self, attr: str, op: str, value: str, icase: bool) -> np.ndarray:
        key = (attr, op, value, icase)
        with self._tables_lock:
            hit = self._tables.get(key)
            if hit is not None:
                self._tables.move_to_end(key)
                return hit
        hit = self._compute_table(attr, op, value, icase)
        hit.flags.writeable = False
        with self._tables_lock:
            self._tables[key] = hit
            while len(self._tables) > self.TABLE_CACHE_SIZE:
                self._tables.popitem(last=False)
        return hit

    def _compute_table(self, attr: str, op: str, value: str, icase: bool) -> np.ndarray:
        lexicon = self.c.lexicon(attr)
        if op in ("==", "!=="):
            if icase:
                v = value.lower()
                hit = np.fromiter((s.lower() == v for s in lexicon), bool, len(lexicon))
            else:
                hit = np.zeros(len(lexicon), bool)
                idx = self.c.lex_index(attr).get(value)
                if idx is not None:
                    hit[idx] = True
        elif not icase and not _REGEX_META.search(value):
            # a pattern without metacharacters fully matches only the identical string
            hit = np.zeros(len(lexicon), bool)
            idx = self.c.lex_index(attr).get(value)
            if idx is not None:
                hit[idx] = True
        else:
            try:
                rx = re.compile(value, re.IGNORECASE if icase else 0)
            except re.error as ex:
                raise CQLError(f"Invalid regular expression {value!r}: {ex}") from None
            hit = np.fromiter((rx.fullmatch(s) is not None for s in lexicon), bool, len(lexicon))
        if op in ("!=", "!=="):
            hit = ~hit
        return hit

    # ------------------------------------------------------------ expressions
    def eval_expr(self, e, pos: np.ndarray) -> np.ndarray:
        """Evaluate a token expression at positions `pos` (no labels set)."""
        return self._eval(e, _Ctx(pos, np.empty((len(pos), 0), np.int32), {}))

    def _eval(self, e, x: "_Ctx") -> np.ndarray:
        if isinstance(e, Leaf):
            return self._table(e.attr, e.op, e.value, e.icase)[self.c.attr(e.attr)[x.pos]]
        if isinstance(e, AnyTok):
            return np.ones(x.n, bool)
        if isinstance(e, Not):
            return ~self._eval(e.e, x)
        if isinstance(e, And):
            m = self._eval(e.a, x)
            if m.any():
                m[m] = self._eval(e.b, x.sub(m))
            return m
        if isinstance(e, Or):
            return self._eval(e.a, x) | self._eval(e.b, x)
        if isinstance(e, Implies):
            m = self._eval(e.a, x)
            out = ~m
            if m.any():
                out[m] = self._eval(e.b, x.sub(m))
            return out
        if isinstance(e, Defined):
            return x.lpos(e.label) >= 0
        if isinstance(e, Cmp):
            return self._cmp(e, x)
        raise TypeError(e)

    def _values(self, r: LabelRef, x: "_Ctx"):
        """Lexicon ids of r at each row, and whether its label is defined."""
        p = x.lpos(r.label)
        ok = p >= 0
        return self.c.attr(r.attr)[np.where(ok, p, 0)], ok

    def _number(self, v, x: "_Ctx"):
        if isinstance(v, Num):
            return np.full(x.n, v.value, np.int64), np.ones(x.n, bool)
        if isinstance(v, Freq):
            ids, ok = self._values(v.ref, x)
            return self._freq(v.ref.attr)[ids], ok
        pa, pb = x.lpos(v.a), x.lpos(v.b)
        d = pb.astype(np.int64) - pa
        return (np.abs(d) if v.absolute else d), (pa >= 0) & (pb >= 0)

    def _cmp(self, e: Cmp, x: "_Ctx") -> np.ndarray:
        if isinstance(e.left, LabelRef):
            ids, ok = self._values(e.left, x)
            if isinstance(e.right, Str):
                hit = self._table(e.left.attr, e.op, e.right.value, e.right.icase)[ids]
            else:
                ids2, ok2 = self._values(e.right, x)
                if e.right.attr != e.left.attr:
                    ids2 = self._xlat(e.right.attr, e.left.attr)[ids2]
                hit = ids == ids2
                if e.op in ("!=", "!=="):
                    hit = ~hit
                ok &= ok2
            return hit & ok
        a, oka = self._number(e.left, x)
        b, okb = self._number(e.right, x)
        hit = {"=": np.equal, "!=": np.not_equal, "<": np.less, "<=": np.less_equal,
               ">": np.greater, ">=": np.greater_equal}[e.op](a, b)
        return hit & oka & okb

    def _freq(self, attr: str) -> np.ndarray:
        f = self._freqs.get(attr)
        if f is None:
            f = self._freqs[attr] = np.bincount(self.c.attr(attr), minlength=len(self.c.lexicon(attr)))
        return f

    def _xlat(self, src: str, dst: str) -> np.ndarray:
        """Maps lexicon ids of `src` to ids of the same string in `dst` (-1 if absent)."""
        t = self._xlats.get((src, dst))
        if t is None:
            idx = self.c.lex_index(dst)
            t = np.fromiter((idx.get(v, -1) for v in self.c.lexicon(src)), np.int64, len(self.c.lexicon(src)))
            self._xlats[(src, dst)] = t
        return t

    # ------------------------------------------------------------ sequences
    @staticmethod
    def _dedup(s: np.ndarray, e: np.ndarray, L: np.ndarray | None = None):
        """Distinct (s, e, labels) rows, sorted. Sort-based: numpy >= 2.3's hash-based
        np.unique is several times slower on these int64 keys."""
        if L is not None and L.shape[1]:
            if len(s) < 2:
                return s, e, L
            order = np.lexsort(tuple(L[:, i] for i in reversed(range(L.shape[1]))) + (e, s))
            s, e, L = s[order], e[order], L[order]
            new = (s[1:] != s[:-1]) | (e[1:] != e[:-1]) | (L[1:] != L[:-1]).any(axis=1)
            keep = np.r_[True, new]
            return s[keep], e[keep], L[keep]
        if len(s) >= 2:
            key = _unique(s.astype(np.int64) << 32 | e.astype(np.int64))
            s, e = key >> 32, key & 0xFFFFFFFF
        return (s, e) if L is None else (s, e, L[:len(s)])

    def _step(self, node, s, e, L, within_s, cols):
        c = self.c
        if isinstance(node, TokenNode):
            ok = e < c.N
            s, e, L = s[ok], e[ok], L[ok]
            m = self._eval(node.expr, _Ctx(e, L, cols))
            s, e, L = s[m], e[m], L[m]
            same = c.doc_id[e] == c.doc_id[s]
            if within_s:
                same &= c.sent[e] == c.sent[s]
            s, e, L = s[same], e[same], L[same]
            if node.label is not None:
                L[:, node.label] = e
            return s, e + 1, L
        if isinstance(node, SeqNode):
            for it in node.items:
                s, e, L = self._step(it, s, e, L, within_s, cols)
                if not len(s):
                    break
            return s, e, L
        if isinstance(node, AltNode):
            parts = [self._step(b, s, e, L, within_s, cols) for b in node.branches]
            return self._dedup(*(np.concatenate([p[i] for p in parts]) for i in range(3)))
        if isinstance(node, RepNode):
            acc = []
            cur = (s, e, L)
            k = 0
            limit = node.mx if node.mx is not None else max(node.mn, MAX_REPEAT)
            while True:
                if k >= node.mn:
                    acc.append(cur)
                if k >= limit or not len(cur[0]):
                    break
                cur = self._step(node.item, *cur, within_s, cols)
                if not (isinstance(node.item, TokenNode) and not cols):
                    # a single unlabelled token maps distinct (s, e) rows to distinct rows
                    cur = self._dedup(*cur)
                k += 1
            if not acc:
                return s[:0], e[:0], L[:0]
            return self._dedup(*(np.concatenate([p[i] for p in acc]) for i in range(3)))
        raise TypeError(node)

    # ------------------------------------------------------------ candidate starts
    # A match is computed independently for each start position, so running the
    # matcher on any superset of the true match starts gives the same result as a
    # full scan. The planner derives such a superset from "anchors": token patterns
    # that every match must contain at a bounded offset from its start. If a token
    # matching expression E must occur at an offset in [lo, hi], every start lies in
    #   S(E, lo, hi) = { p - d : E holds at p, lo <= d <= hi }.
    # In a sequence every item is mandatory, so the starts lie in the intersection of
    # the sets of its items; for an alternation they lie in the union of the sets of
    # its branches; a repetition with min >= 1 contributes its first iteration;
    # optional parts contribute nothing but widen the offsets of what follows.
    # Unbounded repetitions are bounded by MAX_REPEAT here as in _step().

    ANCHOR_MAX_FRACTION = 0.25   # use anchors only if they leave <= 25 % of the starts
    INTERSECT_FACTOR = 4         # intersect another anchor if its set is <= 4x the current one

    def candidate_starts(self, q: Query, n_starts: int | None = None) -> np.ndarray | None:
        """Sorted int64 superset of the start positions of the matches of q, or None when
        no anchor is selective enough (then every start position must be tried)."""
        if isinstance(q.root, (StructNode, MeetNode, UnionNode)):
            return None          # evaluated over whole documents (see run)
        n_starts = self.c.N if n_starts is None else n_starts
        cons, _, _ = self._plan(q.root, 0, 0)
        scored = sorted(((c, k) for c in cons if (k := self._cost(c)) is not None),
                        key=lambda ck: ck[1])
        if not scored or scored[0][1] > self.ANCHOR_MAX_FRACTION * n_starts:
            return None
        cand = self._materialize(scored[0][0])
        for c, k in scored[1:]:
            if k > self.INTERSECT_FACTOR * max(len(cand), 1) or not len(cand):
                break
            cand = np.intersect1d(cand, self._materialize(c), assume_unique=True)
        return cand

    def _plan(self, node, lo: int, hi: int):
        """(constraints, min width, max width) of a node starting at an offset in [lo, hi].
        A constraint is ("tok", expr, lo, hi) or ("or", [constraints of each branch])."""
        if isinstance(node, TokenNode):
            return [("tok", node.expr, lo, hi)], 1, 1
        if isinstance(node, SeqNode):
            cons, wl, wh = [], 0, 0
            for it in node.items:
                c, a, b = self._plan(it, lo + wl, hi + wh)
                cons += c
                wl, wh = wl + a, wh + b
            return cons, wl, wh
        if isinstance(node, AltNode):
            plans = [self._plan(b, lo, hi) for b in node.branches]
            cons = [("or", [p[0] for p in plans])] if all(p[0] for p in plans) else []
            return cons, min(p[1] for p in plans), max(p[2] for p in plans)
        if isinstance(node, RepNode):
            c, a, b = self._plan(node.item, lo, hi)
            limit = node.mx if node.mx is not None else max(node.mn, MAX_REPEAT)
            return (c if node.mn >= 1 else []), node.mn * a, limit * b
        raise TypeError(node)

    def _cost(self, con) -> int | None:
        """Upper bound on the size of a constraint's start set (None: not computable)."""
        if con[0] == "tok":
            n = self._estimate(con[1])
            return None if n is None else n * (con[3] - con[2] + 1)
        total = 0
        for branch in con[1]:
            ks = [k for c in branch if (k := self._cost(c)) is not None]
            if not ks:
                return None
            total += min(ks)
        return total

    def _materialize(self, con) -> np.ndarray:
        if con[0] == "or":
            parts = [self._materialize(min(((c, k) for c in b if (k := self._cost(c)) is not None),
                                           key=lambda ck: ck[1])[0]) for b in con[1]]
            return _unique(np.concatenate(parts))
        _, expr, lo, hi = con
        p = self._positions(expr)
        if hi == lo:
            s = p - lo
        else:
            s = _unique(np.concatenate([p - d for d in range(lo, hi + 1)]))
        return s[s >= 0]

    @staticmethod
    def _label_free(e) -> bool:
        if isinstance(e, (Leaf, AnyTok)):
            return True
        if isinstance(e, Not):
            return Matcher._label_free(e.e)
        if isinstance(e, (And, Or)):
            return Matcher._label_free(e.a) and Matcher._label_free(e.b)
        if isinstance(e, Cmp):
            ops = (e.left, e.right)
            return not any(isinstance(o, Dist) or (isinstance(o, LabelRef) and o.label is not None)
                           or (isinstance(o, Freq) and o.ref.label is not None) for o in ops)
        return False

    def _counts(self, attr: str) -> np.ndarray:
        inv = getattr(self.c, "inv", None)
        return inv.counts(attr) if inv is not None and inv.has(attr) else self._freq(attr)

    def _estimate(self, e) -> int | None:
        """Upper bound on the number of positions where a token expression holds."""
        if isinstance(e, Leaf):
            return int(self._counts(e.attr)[self._table(e.attr, e.op, e.value, e.icase)].sum())
        if isinstance(e, And):
            ks = [k for k in (self._estimate(e.a), self._estimate(e.b)) if k is not None]
            return min(ks) if ks else None
        if isinstance(e, Or):
            a, b = self._estimate(e.a), self._estimate(e.b)
            return None if a is None or b is None else a + b
        return None

    def _positions(self, e) -> np.ndarray:
        """Sorted int64 positions where e holds (exact when e has no label references,
        a superset otherwise). Only called on expressions with an estimate."""
        if isinstance(e, Leaf):
            p = self._leaf_positions(e)
        elif isinstance(e, Or):
            p = _unique(np.concatenate([self._positions(e.a), self._positions(e.b)]))
        elif isinstance(e, And):
            a, b = self._estimate(e.a), self._estimate(e.b)
            p = self._positions(e.a if b is None or (a is not None and a <= b) else e.b)
        else:
            raise TypeError(e)
        if not isinstance(e, Leaf) and self._label_free(e) and len(p):
            p = p[self.eval_expr(e, p)]
        return p

    def _leaf_positions(self, e: Leaf) -> np.ndarray:
        table = self._table(e.attr, e.op, e.value, e.icase)
        inv = getattr(self.c, "inv", None)
        if inv is not None and inv.has(e.attr):
            ids = np.flatnonzero(table)
            # one file read per run of consecutive ids; beyond a few thousand reads
            # (e.g. a regex matching most of the lexicon) scanning the column is faster
            if len(ids) <= 1 or np.count_nonzero(np.diff(ids) != 1) < 4096:
                p = inv.positions(e.attr, ids)
                if p is not None:
                    return p
        return np.flatnonzero(table[self.c.attr(e.attr)]).astype(np.int64)

    def run(self, q: Query, start_positions: np.ndarray, return_labels: bool = False):
        """Matches as (starts, ends) with exclusive ends; with return_labels, also an
        (n, len(q.labels)) array of label positions (-1 = undefined)."""
        if isinstance(q.root, (StructNode, MeetNode, UnionNode)):
            # whole-query forms: evaluated over the documents of the start positions
            dm = self._docs_of(start_positions)
            if isinstance(q.root, StructNode):
                s, e = self._struct_spans(q.root, dm, q.labels)
            else:
                s = self._mu(q.root, dm)
                e = s + 1
            L = np.full((len(s), len(q.labels)), -1, np.int32)
            return (s, e, L) if return_labels else (s, e)
        cols = {name: i for i, name in enumerate(q.labels)}
        s = start_positions.astype(np.int64)
        if len(s) > 1 and not (s[1:] > s[:-1]).all():
            s = _unique(s)          # rows must be distinct (see the repetition step)
        L = np.full((len(s), len(cols)), -1, np.int32)
        s, e, L = self._step(q.root, s, s.copy(), L, q.within_s, cols)
        keep = e > s
        if q.not_within_s:
            keep &= self.c.sent[s] != self.c.sent[np.maximum(e - 1, s)]
        if q.span_filters and keep.any():
            dm = self._docs_of(start_positions)
            for neg, sq in q.span_filters:
                units = self._struct_units(sq, dm, q.labels)
                if sq.kind == "s":
                    unit = self.c.sent[s]
                    inside = unit == self.c.sent[np.maximum(e - 1, s)]
                else:
                    unit = self.c.doc_id[s]
                    inside = np.ones(len(s), bool)
                ok = inside & np.isin(unit, units)
                keep &= ~ok if neg else ok
        s, e, L = s[keep], e[keep], L[keep]
        if q.condition is not None and len(s):
            m = self._eval(q.condition, _Ctx(None, L, cols, s, e))
            s, e, L = s[m], e[m], L[m]
        if len(s):
            keys = tuple(L[:, i] for i in reversed(range(L.shape[1]))) + (e, s)
            order = np.lexsort(keys)
            s, e, L = s[order], e[order], L[order]
            last = np.r_[s[1:] != s[:-1], True]  # longest match per start
            s, e, L = s[last], e[last], L[last]
        return (s, e, L) if return_labels else (s, e)


    # ------------------------------------------------------------ structures, meet, union
    def _docs_of(self, starts: np.ndarray) -> np.ndarray:
        """Mask of the documents that hold at least one of the start positions."""
        return np.bincount(self.c.doc_id[starts], minlength=self.c.n_docs)[:self.c.n_docs] > 0

    def _sub(self, node, dm: np.ndarray, labels: list, within_s: bool = False):
        """Matches of a sub-query in the documents of dm."""
        c = self.c
        q = Query(node, within_s=within_s, labels=labels)
        starts = self.candidate_starts(q, int(c.doc_len[dm].sum()))
        starts = c.positions(dm) if starts is None else starts[dm[c.doc_id[starts]]]
        return self.run(q, starts)

    def _struct_units(self, sq: StructNode, dm: np.ndarray, labels: list) -> np.ndarray:
        """Sorted ids (sentence ids or document numbers) of the structures of sq in the
        documents of dm that satisfy all its containing / !containing clauses. A clause
        holds when a match of its query lies entirely inside the structure; the clause's
        query is run within sentences for <s/>, so that a shorter match inside the
        sentence is not hidden by a longer one that crosses its end."""
        c = self.c
        if sq.doc_filters:
            dm = dm & c.doc_mask(None, sq.doc_filters)
        docs = np.flatnonzero(dm & (c.doc_len > 0))
        if sq.kind == "doc":
            ids = docs.astype(np.int64)
        else:
            first = c.sent[c.doc_starts[docs]].astype(np.int64)
            last = c.sent[c.doc_starts[docs + 1] - 1].astype(np.int64)
            n = last - first + 1
            ids = np.repeat(first - np.r_[0, np.cumsum(n)[:-1]], n) + np.arange(int(n.sum()))
        for neg, node in sq.clauses:
            if not len(ids):
                break
            s, _ = self._sub(node, dm, labels, within_s=sq.kind == "s")
            got = c.sent[s] if sq.kind == "s" else c.doc_id[s]
            ids = ids[np.isin(ids, got) != neg]
        return ids

    def _struct_spans(self, sq: StructNode, dm: np.ndarray, labels: list):
        ids = self._struct_units(sq, dm, labels)
        c = self.c
        if sq.kind == "doc":
            return c.doc_starts[ids].astype(np.int64), c.doc_starts[ids + 1].astype(np.int64)
        return (np.searchsorted(c.sent, ids, "left").astype(np.int64),
                np.searchsorted(c.sent, ids, "right").astype(np.int64))

    def _mu(self, node, dm: np.ndarray) -> np.ndarray:
        """Sorted token positions of a meet / union / token pattern in the documents of dm.
        (meet A B lo hi) keeps the positions p of A with a position of B in
        [p + lo, p + hi] (bounds included, so offset 0 is p itself, as in CWB 3.5's
        meet_mu), clipped to p's document; (meet A B s|doc): B in p's sentence or document."""
        c = self.c
        if isinstance(node, TokenNode):
            return self._sub(node, dm, [])[0]
        if isinstance(node, UnionNode):
            return _unique(np.concatenate([self._mu(node.a, dm), self._mu(node.b, dm)]))
        a = self._mu(node.a, dm)
        if not len(a):
            return a
        b = self._mu(node.b, dm)
        if not len(b):
            return a[:0]
        d = c.doc_id[a]
        ds, de = c.doc_starts[d].astype(np.int64), c.doc_starts[d + 1].astype(np.int64) - 1
        if node.struct == "s":
            lo = np.searchsorted(c.sent, c.sent[a], "left")
            hi = np.searchsorted(c.sent, c.sent[a], "right") - 1
        elif node.struct == "doc":
            lo, hi = ds, de
        else:
            lo, hi = np.maximum(a + node.lo, ds), np.minimum(a + node.hi, de)
        n = np.searchsorted(b, hi, "right") - np.searchsorted(b, lo, "left")
        return a[n > 0]


def _unique(a: np.ndarray) -> np.ndarray:
    """Sorted distinct values (sort-based; see Matcher._dedup)."""
    a = np.sort(a)
    return a[np.r_[True, a[1:] != a[:-1]]] if len(a) > 1 else a


class _Ctx:
    """Rows being evaluated: current position, label positions, match bounds."""
    __slots__ = ("pos", "L", "cols", "s", "e", "n")

    def __init__(self, pos, L, cols, s=None, e=None):
        self.pos, self.L, self.cols, self.s, self.e = pos, L, cols, s, e
        self.n = len(L)

    def sub(self, m):
        f = lambda a: None if a is None else a[m]
        return _Ctx(f(self.pos), self.L[m], self.cols, f(self.s), f(self.e))

    def lpos(self, label):
        if label is None:
            return self.pos
        if label == "match":
            return self.s
        if label == "matchend":
            return self.e - 1
        return self.L[:, self.cols[label]]
