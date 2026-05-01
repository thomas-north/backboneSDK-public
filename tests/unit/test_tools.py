import pytest

from backbonesdk.core.tools import ToolError, read_file, write_file, list_directory, grep_files


# --- read_file ---

def test_read_file_existing(tmp_path):
    f = tmp_path / "hello.txt"
    f.write_text("hello world")
    result = read_file(f, repo_root=tmp_path)
    assert result.ok
    assert result.output == "hello world"


def test_read_file_missing(tmp_path):
    with pytest.raises(ToolError, match="not found"):
        read_file(tmp_path / "nope.txt", repo_root=tmp_path)


def test_read_file_outside_root(tmp_path):
    outside = tmp_path.parent / "secret.txt"
    with pytest.raises(ToolError, match="outside repo root"):
        read_file(outside, repo_root=tmp_path)


# --- write_file ---

def test_write_file_creates(tmp_path):
    f = tmp_path / "out.txt"
    result = write_file(f, "content", repo_root=tmp_path)
    assert result.ok
    assert f.read_text() == "content"


def test_write_file_creates_parent_dirs(tmp_path):
    f = tmp_path / "a" / "b" / "out.txt"
    result = write_file(f, "nested", repo_root=tmp_path)
    assert result.ok
    assert f.read_text() == "nested"


def test_write_file_overwrites(tmp_path):
    f = tmp_path / "out.txt"
    f.write_text("old")
    write_file(f, "new", repo_root=tmp_path)
    assert f.read_text() == "new"


def test_write_file_outside_root(tmp_path):
    outside = tmp_path.parent / "evil.txt"
    with pytest.raises(ToolError, match="outside repo root"):
        write_file(outside, "bad", repo_root=tmp_path)


# --- list_directory ---

def test_list_directory_all_files(tmp_path):
    (tmp_path / "a.py").write_text("")
    (tmp_path / "b.txt").write_text("")
    result = list_directory(tmp_path, repo_root=tmp_path)
    assert result.ok
    names = result.output.splitlines()
    assert "a.py" in names
    assert "b.txt" in names


def test_list_directory_with_glob_pattern(tmp_path):
    (tmp_path / "a.py").write_text("")
    (tmp_path / "b.txt").write_text("")
    result = list_directory(tmp_path, repo_root=tmp_path, pattern="*.py")
    names = result.output.splitlines()
    assert "a.py" in names
    assert "b.txt" not in names


def test_list_directory_missing(tmp_path):
    with pytest.raises(ToolError, match="not found"):
        list_directory(tmp_path / "nope", repo_root=tmp_path)


def test_list_directory_outside_root(tmp_path):
    outside = tmp_path.parent
    with pytest.raises(ToolError, match="outside repo root"):
        list_directory(outside, repo_root=tmp_path)


# --- grep_files ---

def test_grep_files_finds_match(tmp_path):
    (tmp_path / "foo.py").write_text("def hello():\n    pass\n")
    result = grep_files(tmp_path, repo_root=tmp_path, pattern="def hello")
    assert result.ok
    assert "foo.py" in result.output
    assert "def hello" in result.output


def test_grep_files_no_match(tmp_path):
    (tmp_path / "foo.py").write_text("x = 1\n")
    result = grep_files(tmp_path, repo_root=tmp_path, pattern="MISSING")
    assert result.ok
    assert result.output == ""


def test_grep_files_multiple_files(tmp_path):
    (tmp_path / "a.py").write_text("needle here\n")
    (tmp_path / "b.py").write_text("nothing\n")
    result = grep_files(tmp_path, repo_root=tmp_path, pattern="needle")
    assert "a.py" in result.output
    assert "b.py" not in result.output


def test_grep_files_invalid_regex(tmp_path):
    with pytest.raises(ToolError, match="Invalid regex"):
        grep_files(tmp_path, repo_root=tmp_path, pattern="[invalid")


def test_grep_files_glob_filter(tmp_path):
    (tmp_path / "a.py").write_text("match\n")
    (tmp_path / "b.txt").write_text("match\n")
    result = grep_files(tmp_path, repo_root=tmp_path, pattern="match", glob="**/*.py")
    assert "a.py" in result.output
    assert "b.txt" not in result.output


def test_grep_files_outside_root(tmp_path):
    outside = tmp_path.parent
    with pytest.raises(ToolError, match="outside repo root"):
        grep_files(outside, repo_root=tmp_path, pattern="x")
