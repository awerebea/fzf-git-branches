"""The picker's sort and reverse keys: re-sorting without leaving it."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import Stub, commit_file, fgb, git, new_app, run


def header(stub: Stub, call: int) -> list[str]:
    args = stub.calls()[call]["args"]
    return fgb.ANSI_ESCAPE.sub("", str(args[args.index("--header") + 1])).split("\n")


def tokens(stub: Stub, call: int) -> list[str]:
    rows = fgb.ANSI_ESCAPE.sub("", stub.calls()[call]["stdin"]).splitlines()
    return [row.split(" ", 1)[0] for row in rows]


@pytest.fixture
def dated(plain: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """plain with zeta, the newest branch, by bob, and alpha, by carol."""
    for name, author, date in (
        ("alpha", "carol", "2024-03-01T00:00:00+00:00"),
        ("zeta", "bob", "2024-06-01T00:00:00+00:00"),
    ):
        monkeypatch.setenv("GIT_COMMITTER_NAME", author)
        monkeypatch.setenv("GIT_COMMITTER_DATE", date)
        git("checkout", "-q", "-b", name, "main", cwd=plain)
        commit_file(plain, name)
    git("checkout", "-q", "main", cwd=plain)
    monkeypatch.setenv("GIT_COMMITTER_NAME", "test")
    monkeypatch.chdir(plain)
    monkeypatch.setattr(fgb, "unicode_ok", lambda stream: True)
    return plain


def test_sort_and_reverse_keys(
    dated: Path, stub: Stub, capfd: pytest.CaptureFixture[str]
) -> None:
    stub.pick(key="alt-s", query="a")
    stub.pick(key="alt-r", query="a")
    stub.pick(key="alt-s", query="al")
    stub.pick(key="alt-s")
    assert run(capfd, "branch", "manage")[0] == 0
    calls = stub.calls()
    assert len(calls) == 5
    # Newest first by default
    assert header(stub, 0)[0].startswith("Manage Git Branches (by date): ")
    assert header(stub, 0)[1] == "View: alt-s:sort, alt-r:reverse"
    assert header(stub, 0)[3].endswith("DATE \u25bc")
    assert tokens(stub, 0)[0] == "[zeta]"
    # The query is kept across the restarts
    assert "--query=a" in calls[1]["args"]
    assert "--query=al" in calls[3]["args"]
    assert header(stub, 1)[0].startswith("Manage Git Branches (by branch name): ")
    assert header(stub, 1)[3].startswith("BRANCH \u25b2 ")
    assert tokens(stub, 1) == ["[alpha]", "[locked]", "[main]", "[spaced]", "[zeta]"]
    assert "(by branch name, reversed)" in header(stub, 2)[0]
    assert header(stub, 2)[3].startswith("BRANCH \u25bc ")
    assert tokens(stub, 2) == ["[zeta]", "[spaced]", "[main]", "[locked]", "[alpha]"]
    # The next column keeps the reversal: author Z-A
    assert "(by author, reversed)" in header(stub, 3)[0]
    assert "AUTHOR \u25bc" in header(stub, 3)[3]
    assert tokens(stub, 3)[3:] == ["[alpha]", "[zeta]"]
    # Back to the date, reversed: oldest first
    assert header(stub, 4)[3].endswith("DATE \u25b2")
    assert tokens(stub, 4)[-1] == "[zeta]"


def test_columns_line_up_with_the_mark(
    dated: Path, stub: Stub, capfd: pytest.CaptureFixture[str]
) -> None:
    stub.pick(key="alt-s")
    stub.pick(key="alt-s")
    run(capfd, "branch", "manage")
    for call in range(3):
        titles = header(stub, call)[3]
        row = fgb.ANSI_ESCAPE.sub("", stub.calls()[call]["stdin"]).splitlines()[0]
        after = row[row.index("]") + 1 :]
        assert titles.index("AUTHOR") == len(row) - len(after.lstrip())
        assert titles.index("DATE") == row.index("(")


def test_configured_order(
    dated: Path,
    stub: Stub,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    # The last key is the primary one, as in git
    monkeypatch.setenv("FGB_SORT_ORDER", "refname,-committername")
    stub.pick(key="alt-r")
    stub.pick(key="alt-s")
    run(capfd, "branch", "manage")
    # Not one of the columns: shown as configured, and nothing is marked
    assert "(by refname,-committername): " in header(stub, 0)[0]
    assert "\u25bc" not in header(stub, 0)[3]
    assert "\u25b2" not in header(stub, 0)[3]
    assert tokens(stub, 0)[:2] == ["[locked]", "[main]"]
    assert "(by refname,-committername, reversed): " in header(stub, 1)[0]
    assert tokens(stub, 1)[:3] == ["[zeta]", "[alpha]", "[spaced]"]
    # The sort key goes on with the first column
    assert "(by date, reversed): " in header(stub, 2)[0]


@pytest.mark.parametrize(
    ("order", "described"),
    [
        ("-committerdate", "by date"),
        ("committerdate", "by date, reversed"),
        ("refname", "by branch name"),
        ("-committername", "by author, reversed"),
        ("-authordate", "by -authordate"),
    ],
)
def test_order_matching_a_column(
    order: str, described: str, plain: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(plain)
    assert new_app(sort_order=order).describe_order() == described


def test_column_keys_follow_the_formats(
    plain: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(plain)
    app = new_app(date_format="authordate:short", author_format="%(authoremail:trim) x")
    assert app.column_keys("date") == ["-authordate"]
    assert app.column_keys("author") == ["authoremail"]
    assert app.column_keys("branch") == ["refname"]
    assert new_app(sort_order="-authordate", date_format="authordate").sort_column == (
        "date"
    )


def test_ascii_marks_and_custom_keys(
    dated: Path,
    stub: Stub,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(fgb, "unicode_ok", lambda stream: False)
    monkeypatch.setenv("FGB_BINDKEY_SORT", "ctrl-s")
    monkeypatch.setenv("FGB_BINDKEY_REVERSE", "ctrl-r")
    stub.pick(key="ctrl-s")
    run(capfd, "branch", "manage")
    assert (
        "--expect=ctrl-d,ctrl-alt-d,ctrl-o,alt-n,ctrl-s,ctrl-r"
        in (stub.calls()[0]["args"])
    )
    assert header(stub, 0)[1] == "View: ctrl-s:sort, ctrl-r:reverse"
    assert header(stub, 0)[3].endswith("DATE v")
    assert header(stub, 1)[3].startswith("BRANCH ^ ")


def test_worktree_pickers_resort(
    plain: Path,
    tmp_path: Path,
    stub: Stub,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(plain)
    git("branch", "free", cwd=plain)
    stub.pick(key="alt-s")
    stub.pick(key="alt-r")
    stub.pick("[spaced]")
    cwd_file = tmp_path / "cwd"
    code, _, _ = run(capfd, "--cwd-file", str(cwd_file), "worktree", "manage")
    assert code == 0
    assert cwd_file.read_text() == fgb.os.path.realpath(tmp_path / "with space" / "wt")
    assert tokens(stub, 1) == ["[locked]", "[main]", "[spaced]"]
    assert tokens(stub, 2) == ["[spaced]", "[main]", "[locked]"]
    # add still leaves out the branches that have a worktree
    stub.pick(key="alt-s")
    run(capfd, "worktree", "add")
    assert tokens(stub, 3) == tokens(stub, 4) == ["[free]"]


def test_info_level_reports_the_order(
    dated: Path, stub: Stub, capfd: pytest.CaptureFixture[str]
) -> None:
    stub.pick(key="alt-s")
    err = run(capfd, "-L", "info", "branch", "manage")[2]
    assert "Sorting by branch name: --sort=refname" in err


def test_help_lists_the_view_keys(capfd: pytest.CaptureFixture[str]) -> None:
    out = run(capfd, "worktree", "total", "--help")[1]
    assert (
        "alt-s          sort by the next column: date, branch name, worktree, author"
        in out
    )
    assert "alt-r          reverse the sort order" in out


@pytest.fixture
def worktrees(plain: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """plain with two branches without a worktree and a detached worktree
    whose path sorts last."""
    git("branch", "free", cwd=plain)
    git("branch", "aaa", cwd=plain)
    git("worktree", "add", "-q", "--detach", str(tmp_path / "zz-det"), cwd=plain)
    monkeypatch.chdir(plain)
    monkeypatch.setattr(fgb, "unicode_ok", lambda stream: True)
    return plain


def test_sort_by_worktree(
    worktrees: Path, stub: Stub, capfd: pytest.CaptureFixture[str]
) -> None:
    head = git("rev-parse", "--short=7", "HEAD", cwd=worktrees)
    for _ in range(2):
        stub.pick(key="alt-s")
    stub.pick(key="alt-r")
    stub.pick(key="alt-s")
    run(capfd, "worktree", "total")
    # The worktree comes after the branch name, before the author
    assert "by worktree)" in header(stub, 2)[0]
    assert header(stub, 2)[3].split()[:3] == ["BRANCH", "WT", "\u25b2"]
    # Paths A-Z (plain, plain-wt-locked, with space/wt, zz-det); the
    # detached worktree is sorted too; branches without one come last
    placed = ["[main]", "[locked]", "[spaced]", f"{{{head}}}"]
    assert tokens(stub, 2) == [*placed, "[aaa]", "[free]"]
    # Reversed: paths Z-A, and those without a worktree still last
    assert "by worktree, reversed)" in header(stub, 3)[0]
    assert header(stub, 3)[3].split()[:3] == ["BRANCH", "WT", "\u25bc"]
    assert tokens(stub, 3)[:4] == placed[::-1]
    assert sorted(tokens(stub, 3)[4:]) == ["[aaa]", "[free]"]
    assert "by author, reversed)" in header(stub, 4)[0]
    # Out of the worktree order, the detached worktree is back on top
    assert tokens(stub, 4)[0] == f"{{{head}}}"


def test_worktree_column_only_where_shown(
    worktrees: Path, stub: Stub, capfd: pytest.CaptureFixture[str]
) -> None:
    stub.pick(key="alt-s")
    stub.pick(key="alt-s")
    run(capfd, "worktree", "manage")
    assert "by worktree)" in header(stub, 2)[0]
    for command in (["branch", "manage"], ["worktree", "add"]):
        stub.pick(key="alt-s")
        stub.pick(key="alt-s")
        run(capfd, *command)
        assert "(by author)" in header(stub, -1)[0]


def test_sort_by_the_worktree_flag(
    worktrees: Path,
    stub: Stub,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    # Too narrow for the paths: the column is only a + flag, still sorted by
    # the path it hides
    monkeypatch.setenv("COLUMNS", "60")
    head = git("rev-parse", "--short=7", "HEAD", cwd=worktrees)
    stub.pick(key="alt-s")
    stub.pick(key="alt-s")
    stub.pick(key="alt-r")
    run(capfd, "worktree", "total")
    titles = header(stub, 2)[3]
    assert titles.split()[:3] == ["BRANCH", "W", "\u25b2"]
    rows = fgb.ANSI_ESCAPE.sub("", stub.calls()[2]["stdin"]).splitlines()
    assert [row.split(" ", 1)[0] for row in rows][:3] == [
        "[main]",
        "[locked]",
        "[spaced]",
    ]
    # The flag lines up with its title, and so does the next column
    assert rows[0][titles.index("W")] == "+"
    assert rows[-1][titles.index("W")] == " "
    assert titles.index("AUTHOR") == rows[0].index("test")
    assert header(stub, 3)[3].split()[:3] == ["BRANCH", "W", "\u25bc"]
    assert [
        row.split(" ", 1)[0]
        for row in fgb.ANSI_ESCAPE.sub("", stub.calls()[3]["stdin"]).splitlines()
    ][:4] == [f"{{{head}}}", "[spaced]", "[locked]", "[main]"]
