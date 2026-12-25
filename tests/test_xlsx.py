# SPDX-License-Identifier: GPL-3.0-or-later
"""Excel exports: app/xlsx.py, the concordance (/api/kwic.xlsx) and coding projects
(/api/coding/<id>/export.xlsx). The workbooks are read back with openpyxl and compared with the
CSV exports, which hold the same lines."""
import csv
import importlib
import io
import os
import re

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app import __version__, xlsx
from corpus_factory import random_docs, write_index


def read(data: bytes):
    return load_workbook(io.BytesIO(data))


def values(ws):
    return [list(r) for r in ws.iter_rows(values_only=True)]


# ---------------------------------------------------------------- app/xlsx.py
def test_values_are_typed_and_text_stays_text():
    rows = [["=1+1", "+1", "-x", "@a", 3, 2.5, True, None, "", float("nan"), float("inf"), "a\x07b\x00c", "x" * 40000,
             "léxique — “ok” \U0001F600", "tab\tand\nline"]]
    cols = [xlsx.Column(f"c{i}") for i in range(len(rows[0]))]
    wb = read(xlsx.workbook([xlsx.Sheet("A sheet title longer than thirty-one characters", cols, rows)]))
    ws = wb.worksheets[0]
    assert ws.title == "A sheet title longer than thirty"[:31]
    head, row = values(ws)
    assert head == [c.name for c in cols]
    assert row[:6] == ["=1+1", "+1", "-x", "@a", 3, 2.5]
    cells = list(ws.iter_rows(min_row=2))[0]
    assert cells[0].data_type == "s"                      # stored as text, not as a formula
    assert cells[4].data_type == "n" and cells[5].data_type == "n"
    assert row[6] == "yes" and row[7] is None and row[8] is None
    assert row[9] == "nan" and row[10] == "inf"           # a sheet cannot hold NaN or infinities as numbers
    assert row[11] == "a�b�c"                     # characters XML 1.0 forbids
    assert len(row[12]) == xlsx.MAX_CELL and row[12].endswith("…")
    assert row[13] == "léxique — “ok” \U0001F600" and row[14] == "tab\tand\nline"


def test_layout_header_freeze_filter_widths_styles():
    cols = [xlsx.Column("n", 7), xlsx.Column("left", 60, "right"), xlsx.Column("node", 22, "center", True),
            xlsx.Column("right", 60)]
    rows = [[i, f"l{i}", f"n{i}", f"r{i}"] for i in range(1, 6)]
    ws = read(xlsx.workbook([xlsx.Sheet("S", cols, rows)])).worksheets[0]
    assert ws.freeze_panes == "A2" and ws.auto_filter.ref == "A1:D6"
    assert [ws.column_dimensions[c].width for c in "ABCD"] == [7, 60, 22, 60]
    assert all(c.font.b for c in ws[1])
    assert ws["B2"].alignment.horizontal == "right" and ws["C2"].alignment.horizontal == "center"
    assert ws["C3"].font.b and not ws["B3"].font.b and not ws["D3"].font.b
    assert ws["D6"].value == "r5" and ws.max_row == 6


def test_empty_sheet_and_parameters_sheet():
    wb = read(xlsx.workbook([xlsx.Sheet("Empty", [xlsx.Column("a")], []),
                             xlsx.parameters_sheet([("Query", "=x"), ("Hits", 12)])]))
    assert [ws.title for ws in wb.worksheets] == ["Empty", "Parameters"]
    assert values(wb["Empty"]) == [["a"]]
    assert values(wb["Parameters"]) == [["Parameter", "Value"], ["Query", "=x"], ["Hits", 12]]
    assert wb["Parameters"].freeze_panes is None


def test_too_many_rows(monkeypatch):
    monkeypatch.setattr(xlsx, "MAX_ROWS", 4)
    xlsx.workbook([xlsx.Sheet("S", [xlsx.Column("a")], [[1]] * 3)])
    from openpyxl.worksheet._writer import ALL_TEMP_FILES
    before = set(ALL_TEMP_FILES)
    with pytest.raises(ValueError, match="too many for one Excel sheet"):
        xlsx.workbook([xlsx.Sheet("S", [xlsx.Column("a")], [[1]] * 4)])
    assert set(ALL_TEMP_FILES) == before          # no temporary file left behind


# ---------------------------------------------------------------- endpoints
@pytest.fixture(scope="module")
def setup(tmp_path_factory):
    data = tmp_path_factory.mktemp("data")
    docs = random_docs()
    for i, d in enumerate(docs):     # an id attribute (missing in some documents, sometimes text an exporter
        # could mistake for a formula or with a control character), and attributes the export leaves out
        d["meta"] = {**d["meta"], "score": str(i * 1.5) if i % 2 else str(i), "note": "x"}
        if i % 7:
            d["meta"]["id"] = "=SUM(A1)" if i % 5 == 0 else f"d{i}\x07" if i % 3 == 0 else f"d{i}"
    write_index(data / "corpora" / "rand", docs, "Random corpus")
    os.environ["CORPUS_DATA"] = str(data)
    os.environ.pop("CORPUS_PASSWORD", None)
    import app.main as main
    main = importlib.reload(main)
    with TestClient(main.app) as c:
        yield c, main


Q = {"query": "fear", "qtype": "simple"}


def xlsx_of(client, path, body=None):
    r = client.post(path, json=body) if body is not None else client.get(path)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == xlsx.MIME
    assert r.content[:2] == b"PK"
    return read(r.content)


def csv_rows(client, body):
    r = client.post("/api/kwic.csv", json=body)
    assert r.status_code == 200, r.text
    return [row for row in csv.reader(io.StringIO(r.content.decode("utf-8-sig"))) if not row[0].startswith("# ")]


def params(wb):
    return {k: v for k, v in values(wb["Parameters"])[1:]}


def same_lines(sheet, csv_rows_):
    """The sheet holds the CSV's columns and lines in the same order, the line number as a number."""
    head, *rows = values(sheet)
    assert head == csv_rows_[0] == ["line", "file", "id", "left", "node", "right"]
    assert len(rows) == len(csv_rows_) - 1
    for k, (row, c) in enumerate(zip(rows, csv_rows_[1:]), 1):
        assert row[0] == k and c[0] == str(k)
        assert ["" if v is None else v for v in row[1:]] == [xlsx.clean(x) for x in c[1:]]
    return head, rows


@pytest.mark.parametrize("extra", [{}, {"sort": "left1", "sort_attr": "lemma", "ctx": 3},
                                   {"sort": "random"}, {"sort": "right2", "sort_attr": "lc"},
                                   {"filter": {"mode": "neg", "attr": "lemma", "value": "the|a", "left": 2, "right": 2}},
                                   {"sample": {"n": 7, "seed": 3, "per_doc": 1}},
                                   {"sample": {"seed": 5, "cochran": {"margin": 0.1}}}])
def test_concordance_matches_csv(setup, extra):
    client, _ = setup
    body = {**Q, **extra}
    wb = xlsx_of(client, "/api/kwic.xlsx", body)
    assert wb.sheetnames == ["Concordance", "Parameters"]
    head, rows = same_lines(wb["Concordance"], csv_rows(client, body))
    assert rows
    total = client.post("/api/kwic", json=body).json()["total"]
    p = params(wb)
    assert p["Lines exported"] == len(rows) == total
    assert p["CQL"] == client.post("/api/kwic", json=body).json()["cql"] and p["Query"] == "fear"
    assert p["Corpus"] == "Random corpus (rand)" and p["Subcorpus"] == "Whole corpus"
    hits = client.post("/api/kwic", json=Q).json()["total"]
    assert p["Hits"] == hits
    if "filter" in extra:
        assert p["Hits kept by the filter"] < hits and p["Filter"].startswith("remove lines with lemma matching /the|a/")
    else:
        assert "Hits kept by the filter" not in p and p["Filter"] == "none"
    if "sample" in extra:
        assert p["Sample"].startswith(f"random sample: {len(rows)} lines of {hits} hits")
        assert ("Cochran (1977)" in p["Sample"]) == ("cochran" in extra["sample"])
    else:
        assert p["Sample"] == "none (all lines)"
    assert p["Context"].startswith(f"{extra.get('ctx', 8)} tokens")
    assert re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d UTC[+-]\d{4}", p["Exported"])
    assert p["Software"] == f"Lexidion Lab {__version__}"


def test_concordance_columns_ids_and_formulas_as_text(setup):
    client, main = setup
    c = main.registry.get(None)
    ws = xlsx_of(client, "/api/kwic.xlsx", {**Q, "sort": "none"})["Concordance"]
    head, *rows = values(ws)
    assert head == ["line", "file", "id", "left", "node", "right"]
    # the lines of the KWIC view, in corpus order, with each document's file name and id attribute
    want = client.post("/api/kwic", json={**Q, "page_size": 1000}).json()["lines"]
    assert len(rows) == len(want)
    for k, (row, ln) in enumerate(zip(rows, want), 1):
        m = c.docs[ln["doc"]]
        assert row[:3] == [k, m["file"], xlsx.clean(m["id"]) if "id" in m else None]
        assert row[4] == "".join(t[0] + (" " if t[-1] and j < len(ln["node"]) - 1 else "")
                                 for j, t in enumerate(ln["node"]))
    ids = [ws.cell(r, 3) for r in range(2, ws.max_row + 1)]
    assert {x.data_type for x in ids if x.value is not None} == {"s"} and ws.cell(2, 1).data_type == "n"
    assert "=SUM(A1)" in {x.value for x in ids} and None in {x.value for x in ids}
    assert any(x.value and x.value.endswith("\ufffd") for x in ids)


def test_concordance_line_limit_and_subcorpus(setup, monkeypatch):
    client, main = setup
    monkeypatch.setattr(main, "KWIC_LIMIT", 5)
    p = params(xlsx_of(client, "/api/kwic.xlsx", Q))
    assert p["Lines exported"] == 5 < p["Hits"] and p["Line limit"].startswith("5 ")
    sid = client.post("/api/subcorpora", json={"name": "Speaker A", "filters": {"speaker": ["A"]}}).json()["id"]
    monkeypatch.setattr(main, "KWIC_LIMIT", 200_000)
    wb = xlsx_of(client, "/api/kwic.xlsx", {**Q, "subcorpus": sid})
    assert params(wb)["Subcorpus"] == "Speaker A"
    head, *rows = values(wb["Concordance"])
    speaker = {d["file"]: d["speaker"] for d in main.registry.get(None).docs}
    assert rows and {speaker[r[head.index("file")]] for r in rows} == {"A"}
    client.delete(f"/api/subcorpora/{sid}")


def test_concordance_errors_are_json(setup):
    client, _ = setup
    r = client.post("/api/kwic.xlsx", json={"query": '[lemma="fear"', "qtype": "cql"})
    assert r.status_code == 400 and r.headers["content-type"].startswith("application/json")
    r = client.post("/api/kwic.xlsx", json={**Q, "sample": {"seed": 1, "cochran": {"margin": 2}}})
    assert r.status_code == 400


def test_no_hits(setup):
    client, _ = setup
    wb = xlsx_of(client, "/api/kwic.xlsx", {"query": "zzzzz", "qtype": "simple"})
    assert len(values(wb["Concordance"])) == 1 and params(wb)["Hits"] == 0 and params(wb)["Lines exported"] == 0


def test_coding_project_matches_csv(setup):
    client, _ = setup
    dims = [{"name": "Sense", "categories": [{"name": "emotion"}, {"name": "other"}]},
            {"name": "Agent", "categories": [{"name": "human"}, {"name": "=state"}]}]
    pr = client.post("/api/coding", json={**Q, "name": "fear / test", "sample_size": 12, "seed": 3,
                                          "dimensions": dims}).json()
    pid = pr["id"]
    view = client.get(f"/api/coding/{pid}").json()
    d0, d1 = view["dimensions"]
    first = view["view"][0]["i"]
    client.post(f"/api/coding/{pid}/code", json={"coder": "A", "line": first, "dim": d0["id"],
                                                 "cat": d0["categories"][0]["id"]})
    client.post(f"/api/coding/{pid}/code", json={"coder": "A", "line": first, "dim": d1["id"],
                                                 "cat": d1["categories"][1]["id"]})
    client.post(f"/api/coding/{pid}/code", json={"coder": "A", "line": first, "note": "=ambiguous"})
    r = client.get(f"/api/coding/{pid}/export.xlsx")
    assert r.status_code == 200 and 'filename="fear_test.xlsx"' in r.headers["content-disposition"]
    wb = read(r.content)
    assert wb.sheetnames == ["Coding", "Parameters"]
    text = client.get(f"/api/coding/{pid}/export.csv").content.decode("utf-8-sig")
    c_rows = [row for row in csv.reader(io.StringIO(text))][1:]
    head, *rows = values(wb["Coding"])
    assert head == c_rows[0] and len(rows) == len(c_rows) - 1 == 12
    for row, c in zip(rows, c_rows[1:]):
        got = ["" if v is None else repr(v) if isinstance(v, float) else str(v) for v in row]
        want = [repr(float(x)) if h == "score" and "." in x else xlsx.clean(x) for h, x in zip(head, c)]
        assert got == want
    coded = rows[[r[0] for r in rows].index(first + 1)]
    assert coded[head.index("A:Sense")] == "emotion" and coded[head.index("A:Agent")] == "=state"
    assert coded[head.index("A:note")] == "=ambiguous"
    ws = wb["Coding"]
    assert ws.cell(2, head.index("score") + 1).data_type == "n"
    p = params(wb)
    assert p["Project"] == "fear / test" and p["CQL"] == pr["cql"] and p["Hits"] == pr["total_hits"]
    assert p["Sample"].startswith(f"12 lines drawn from {pr['total_hits']} hits | seed 3")
    assert p["Coding scheme"] == "Sense: emotion, other | Agent: human, =state" and p["Coders"] == "A"
    client.delete(f"/api/coding/{pid}")
