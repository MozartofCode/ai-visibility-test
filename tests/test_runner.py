from aivis.runner import is_account_error, is_retryable, plan_calls

CFG = {"questions": ["q1", "q2"], "repeats": 3, "seed": 1,
       "active_models": [{"provider": "openai", "model": "m1"}, {"provider": "anthropic", "model": "m2"}]}


def test_plan_is_complete_unique_and_reproducibly_shuffled():
    a, b = plan_calls(CFG), plan_calls(CFG)
    ids = [c["call_id"] for c in a]
    assert len(ids) == 12 == len(set(ids))
    assert ids == [c["call_id"] for c in b]  # same seed, same order
    assert ids != sorted(ids)


def test_retryable():
    class RateLimitError(Exception): pass
    class E(Exception): status_code = 401
    assert is_retryable(RateLimitError()) and not is_retryable(E())


def test_account_error():
    class E(Exception): status_code = 400
    assert is_account_error(E("Your credit balance is too low"))
    assert not is_account_error(E("bad request"))
