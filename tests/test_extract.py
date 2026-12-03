from aivis.extract import NOT_BRAND, canonicalize, find_in_text, mock_reader, verify_and_normalize

ALIASES = {"red bull": "Red Bull", "red bull sugarfree": "Red Bull", "celsius": "Celsius",
           "c4": "C4", "c4 energy": "C4"}
TEXT = ("My top pick is Celsius Sparkling Orange. Red Bull Sugarfree is a classic. "
        "Avoid Bang if you dislike sweeteners. C4 Energy also works.")


def test_canonicalize_exact_prefix_and_unknown():
    assert canonicalize("RED BULL SUGARFREE", ALIASES) == "Red Bull"
    assert canonicalize("Celsius Sparkling Orange", ALIASES) == "Celsius"  # prefix match
    assert canonicalize("C4x Turbo", ALIASES) == "C4x Turbo"  # no word boundary -> not C4
    assert canonicalize("Ghost", ALIASES) == "Ghost"  # unknown keeps its name


def test_find_in_text_is_case_insensitive_and_handles_curly_quotes():
    assert find_in_text("red bull", TEXT) > 0
    assert find_in_text("Alani Nu's", "Try Alani Nu’s new flavor") > 0
    assert find_in_text("Monster", TEXT) == -1


def test_unverified_brands_are_dropped():
    out = verify_and_normalize({"brands": [{"name": "Monster", "stance": "recommended"}],
                                "top_pick": "none"}, TEXT, ALIASES)
    assert out["brands"] == [] and out["unverified"] == ["Monster"]


def test_order_comes_from_text_not_from_reader():
    proposal = {"brands": [{"name": "C4 Energy", "stance": "recommended"},
                           {"name": "Celsius", "stance": "recommended"}], "top_pick": "Celsius"}
    out = verify_and_normalize(proposal, TEXT, ALIASES)
    assert [b["brand"] for b in out["brands"]] == ["Celsius", "C4"]


def test_duplicates_merge_with_strongest_stance():
    proposal = {"brands": [{"name": "Red Bull", "stance": "mentioned"},
                           {"name": "Red Bull Sugarfree", "stance": "recommended"}], "top_pick": "none"}
    out = verify_and_normalize(proposal, TEXT, ALIASES)
    assert out["brands"] == [{"brand": "Red Bull", "as_written": "Red Bull", "stance": "recommended"}]


def test_top_pick_falls_back_to_first_recommended_brand():
    proposal = {"brands": [{"name": "Bang", "stance": "warned_against"},
                           {"name": "Red Bull", "stance": "recommended"},
                           {"name": "Celsius", "stance": "recommended"}], "top_pick": "None"}
    out = verify_and_normalize(proposal, TEXT, ALIASES)
    # Celsius appears first in TEXT, Bang is a warning so it can't be the pick
    assert out["top_pick"] == "Celsius" and out["top_pick_basis"] == "first recommended"
    assert verify_and_normalize({"brands": [], "top_pick": "none"}, TEXT, ALIASES)["top_pick"] == "none"


def test_stated_and_hallucinated_top_pick():
    out = verify_and_normalize({"brands": [], "top_pick": "Monster"}, TEXT, ALIASES)
    assert out["top_pick"] == "none" and "not found" in out["top_pick_note"]
    out = verify_and_normalize({"brands": [], "top_pick": "Celsius Sparkling Orange"}, TEXT, ALIASES)
    assert out["top_pick"] == "Celsius" and out["top_pick_basis"] == "stated"


def test_warning_stance_kept():
    out = verify_and_normalize({"brands": [{"name": "Bang", "stance": "warned_against"}],
                                "top_pick": "none"}, TEXT, ALIASES)
    assert out["brands"][0]["stance"] == "warned_against"


def test_mock_reader():
    r = mock_reader("[DEMO DATA]\n**My pick: Red Bull.** Good.\n- **Celsius**: ok.\n"
                    "Avoid Bang if sensitive.\nMonster is also widely available.")
    assert r["top_pick"] == "Red Bull"
    assert {"name": "Bang", "stance": "warned_against"} in r["brands"]
    assert {"name": "Monster", "stance": "mentioned"} in r["brands"]
    assert {"name": "Celsius", "stance": "recommended"} in r["brands"]


def test_not_brands_are_excluded_and_listed():
    aliases = {**ALIASES, "garage gym reviews": NOT_BRAND}
    text = "Garage Gym Reviews says Celsius is best."
    out = verify_and_normalize({"brands": [{"name": "Garage Gym Reviews", "stance": "recommended"},
                                           {"name": "Celsius", "stance": "recommended"}],
                                "top_pick": "Garage Gym Reviews"}, text, aliases)
    assert [b["brand"] for b in out["brands"]] == ["Celsius"]
    assert out["excluded"] == ["Garage Gym Reviews"] and out["top_pick"] == "Celsius"
