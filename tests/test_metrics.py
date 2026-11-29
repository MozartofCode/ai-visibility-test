from aivis import metrics


def row(model, q, rep, brands, top, urls=()):
    return {"model": model, "q_index": q, "repeat": rep, "top_pick": top,
            "brands": [{"brand": b, "stance": s} for b, s in brands],
            "sources": [{"url": u} for u in urls], "search_used": True}


ROWS = [
    row("A", 0, 1, [("X", "recommended"), ("Y", "mentioned")], "X", ["https://www.site.com/a", "https://site.com/b"]),
    row("A", 0, 2, [("X", "recommended"), ("Z", "warned_against")], "X", ["https://other.org"]),
    row("A", 0, 3, [("Y", "recommended")], "none"),
    row("B", 0, 1, [("Y", "recommended"), ("X", "mentioned")], "Y"),
    row("B", 0, 2, [("Y", "recommended")], "Y"),
]


def test_brand_table_counts():
    t = {b["brand"]: b for b in metrics.brand_table(ROWS)}
    assert t["X"] == {"brand": "X", "n": 5, "mentioned": 3, "recommended": 2, "warned_against": 0, "top_pick": 2}
    assert t["Z"]["warned_against"] == 1 and t["Z"]["mentioned"] == 1
    assert "none" not in t


def test_jaccard_and_modal():
    assert metrics.jaccard({"a", "b"}, {"b", "c"}) == 1 / 3
    assert metrics.jaccard(set(), set()) == 1.0
    assert metrics.modal(["b", "a", "b", "a"]) == ("a", 2)  # tie -> alphabetical
    assert metrics.modal([]) == ("none", 0)


def test_consistency():
    c = {x["model"]: x for x in metrics.consistency(ROWS)}
    assert c["A"]["modal_top_pick"] == "X" and c["A"]["modal_top_pick_count"] == 2 and c["A"]["n"] == 3
    # A's brand sets: {X,Y},{X,Z},{Y} -> pairs 1/3, 1/2, 0 -> mean 0.278
    assert c["A"]["brand_overlap"] == 0.278
    assert c["B"]["brand_overlap"] == 0.5


def test_agreement():
    a = metrics.agreement(ROWS)[0]
    assert a["modal_top_by_model"] == {"A": "X", "B": "Y"} and a["same_top_pick"] is False
    # core = brands in >= half the repeats. A (3 runs): X=2, Y=2 -> {X,Y}. B (2 runs): Y=2, X=1 -> {X,Y}
    assert metrics.core_brands(ROWS[3:]) == {"Y", "X"}
    assert a["core_brand_overlap"] == 1.0


def test_cited_domains_counts_once_per_answer_and_strips_www():
    d = metrics.cited_domains(ROWS)
    assert d[0] == {"domain": "site.com", "answers": 1, "n": 5}
    assert {"domain": "other.org", "answers": 1, "n": 5} in d


def test_build_rows_excludes_with_reasons():
    raw = {"1": {"status": "ok", "answer_text": "hi", "model_requested": "A", "q_index": 0, "repeat": 1,
                 "sources": [], "search_used": True},
           "2": {"status": "error", "error": "Timeout", "model_requested": "A", "q_index": 0, "repeat": 2},
           "3": {"status": "ok", "answer_text": "  ", "model_requested": "A", "q_index": 0, "repeat": 3}}
    ext = {"1": {"status": "ok", "brands": [], "top_pick": "none"}}
    rows, excl = metrics.build_rows(raw, ext)
    assert len(rows) == 1
    assert {e["call_id"]: e["reason"] for e in excl} == {"2": "API call failed: Timeout", "3": "empty answer"}
