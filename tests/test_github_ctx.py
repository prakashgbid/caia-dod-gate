"""GitHub context extraction — ticket key regex + label passthrough."""

from app.github_ctx import context_from_github, extract_ticket_key


def test_extract_from_title():
    assert extract_ticket_key({"title": "STOL-999: do the thing"}) == "STOL-999"


def test_extract_from_branch():
    assert extract_ticket_key({"title": "misc", "head": {"ref": "feat/STOL-42-widget"}}) == "STOL-42"


def test_extract_missing():
    assert extract_ticket_key({"title": "cleanup", "head": {"ref": "cleanup"}}) is None


def test_context_from_github_passes_labels_and_paths():
    ctx = context_from_github(
        {"title": "STOL-7: x", "labels": [{"name": "api"}, "security"], "head": {"ref": "x"}},
        changed_files=["apps/api/main.py"],
    )
    assert ctx.key == "STOL-7"
    assert set(ctx.labels) >= {"api", "security"}
    assert ctx.changed_paths == ["apps/api/main.py"]
