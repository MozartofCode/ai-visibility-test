import pytest
import yaml

from aivis import app

FORM = {"category": "coffee", "focus_brand": "Lumen", "questions": ["Best coffee?", " ", "Best espresso?"],
        "models": ["gpt-6.2-sol"], "repeats": 99, "country": "XX", "max_spend_usd": 3}


def test_form_to_cfg_cleans_and_clamps():
    cfg = app.form_to_cfg(FORM)
    assert cfg["study_name"] == "coffee" and cfg["questions"] == ["Best coffee?", "Best espresso?"]
    assert cfg["repeats"] == 10 and cfg["location"]["country"] == "US"  # fixed for every study
    assert [m["model"] for m in cfg["models"] if m["enabled"]] == ["gpt-6.2-sol"]


@pytest.mark.parametrize("bad", [{"questions": []}, {"category": ""}, {"models": []}])
def test_form_to_cfg_rejects_incomplete(bad):
    with pytest.raises(ValueError):
        app.form_to_cfg({**FORM, **bad})


def test_new_questions_get_a_new_study_name(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.yaml").write_text(yaml.safe_dump(yaml.safe_load(open(app.Path(__file__).parent.parent / "config.yaml"))))
    (tmp_path / "studies").mkdir()
    cfg = app.form_to_cfg(FORM)
    app.save_study(cfg)
    (tmp_path / "data" / "coffee" / "real").mkdir(parents=True)
    (tmp_path / "data" / "coffee" / "real" / "raw.jsonl").write_text("")
    assert app.save_study(app.form_to_cfg({**FORM, "questions": ["Different?"]})) == "coffee-2"
    assert app.save_study(app.form_to_cfg(FORM)) == "coffee"  # same questions: same study (resume)
