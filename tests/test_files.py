import pytest

from lumen_remote.files import FileAccess, OutsideRoot


@pytest.fixture
def tree(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.txt").write_text("hi")
    (tmp_path / "b.txt").write_text("hello")
    return tmp_path


def test_listing_sorted_folders_first(tree):
    fa = FileAccess(str(tree))
    data = fa.listing("")
    names = [e["name"] for e in data["entries"]]
    assert names == ["docs", "b.txt"]
    assert data["entries"][0]["dir"] and not data["entries"][1]["dir"]
    assert data["drives"] == []


def test_cannot_escape_root(tree):
    fa = FileAccess(str(tree / "docs"))
    with pytest.raises(OutsideRoot):
        fa.listing(str(tree))
    with pytest.raises(OutsideRoot):
        fa.resolve(str(tree / "docs" / ".." / "b.txt"))


def test_parent_hidden_at_root(tree):
    fa = FileAccess(str(tree))
    assert fa.listing("")["parent"] == ""
    assert fa.listing(str(tree / "docs"))["parent"] == str(tree)


def test_unrestricted_root(tree):
    fa = FileAccess("")
    assert fa.listing(str(tree))["path"] == str(tree)


@pytest.mark.parametrize("bad", ["", ".", "..", "a/b", "a\\b", "x:y", "con", "nul.txt", "a" * 300, "q?"])
def test_bad_upload_names(tree, bad):
    fa = FileAccess(str(tree))
    with pytest.raises((ValueError, OutsideRoot)):
        fa.upload_target(str(tree), bad)


def test_good_upload_name(tree):
    fa = FileAccess(str(tree))
    assert fa.upload_target(str(tree / "docs"), "new file.txt") == tree / "docs" / "new file.txt"
