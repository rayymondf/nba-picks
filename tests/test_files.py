import pytest

from nba_picks.files import replacing


def test_a_file_is_replaced_only_when_the_new_one_is_complete(tmp_path):
    path = tmp_path / "new folder" / "settings.json"
    with replacing(path) as draft:
        draft.write_text("first")
    with pytest.raises(KeyboardInterrupt), replacing(path) as draft:
        draft.write_text("hal")
        raise KeyboardInterrupt
    assert path.read_text() == "first"
    with replacing(path) as draft:
        draft.write_text("second")
    assert path.read_text() == "second"
    assert [each.name for each in path.parent.iterdir()] == ["settings.json"]
