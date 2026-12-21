"""The info, info mode and print keys: their fzf bindings, and what the sh
scripts of those bindings print for each state of the preview window."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from conftest import Stub, fgb, run

COLORLESS = {"NO_COLOR": "1"}


def binds(args: list[str]) -> dict[str, str]:
    """The --bind options of fzf arguments, by key."""
    found = {}
    for arg in args:
        if arg.startswith("--bind="):
            key, _, action = arg.removeprefix("--bind=").partition(":")
            found[key] = action
    return found


def picker_binds(
    capfd: pytest.CaptureFixture[str], stub: Stub, *argv: str
) -> dict[str, str]:
    """The bindings of the picker `argv` opens."""
    run(capfd, *argv)
    return binds(stub.calls()[-1]["args"])


def transform(action: str, label: str = "", lines: str = "") -> str:
    """What a transform binding prints, as fzf would run it: with the
    escaped placeholders unescaped, and the preview window's label and
    height (empty when it is hidden) in the environment."""
    assert action.startswith("transform:")
    command = action.removeprefix("transform:").replace("\\{", "{")
    env = {"PATH": "/usr/bin:/bin"}
    if label:
        env["FZF_PREVIEW_LABEL"] = label
    if lines:
        env["FZF_PREVIEW_LINES"] = lines
    result = subprocess.run(
        ["sh", "-c", command], env=env, capture_output=True, text=True, check=True
    )
    return result.stdout.rstrip("\n")


def label_of(actions: str) -> str:
    """The label a change-preview-label in fzf actions sets."""
    start = actions.index("change-preview-label") + len("change-preview-label")
    opening = actions[start]
    closing = {"(": ")", "[": "]", "{": "}", "<": ">"}.get(opening, opening)
    return actions[start + 1 : actions.index(closing, start + 1)]


@pytest.fixture
def picker(plain: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """plain as the current directory, without colors, so that the labels
    are plain text."""
    monkeypatch.chdir(plain)
    monkeypatch.setenv("NO_COLOR", "1")
    return plain


def test_keys_and_labels(
    picker: Path, stub: Stub, capfd: pytest.CaptureFixture[str]
) -> None:
    bound = picker_binds(capfd, stub, "branch", "manage")
    # The info keys act in fzf: none of them ends it
    args = stub.calls()[0]["args"]
    expect = next(arg for arg in args if arg.startswith("--expect="))
    for key in ("ctrl-o", "alt-p", "alt-z"):
        assert key not in expect
    # The info mode key is hinted only in the info window's label
    header = args[args.index("--header") + 1]
    assert "ctrl-o:info, alt-p:print, alt-n:fork" in header
    assert "alt-z" not in header
    # Opened beside the list, with the preview shown before
    opened = transform(bound["ctrl-o"], lines="20")
    assert opened.startswith("change-preview(")
    assert " _info {1})+" in opened
    assert label_of(opened) == (
        " ctrl-o/esc/q close  alt-z fullscreen  alt-p print & quit "
    )
    assert "hide-input" not in opened
    # On the right, whatever the picker's preview window options are
    assert "change-preview-window(right,50%,wrap)+show-preview+" in opened
    # Switched to fullscreen: over the whole picker, scroll keys hinted
    full = transform(bound["alt-z"], label_of(opened))
    assert full.startswith("change-preview-window(up,99%,wrap)+show-preview+")
    assert full.endswith("+hide-input+hide-header")
    assert label_of(full) == (
        " ctrl-o/esc/q close  alt-z beside  alt-p print & quit  shift-up/down scroll "
    )
    # And back beside the list
    side = transform(bound["alt-z"], label_of(full))
    assert side.startswith("change-preview-window(right,50%,wrap)+show-preview+")
    assert side.endswith("+show-input+show-header")
    assert label_of(side) == label_of(opened)


def test_closing_restores_the_preview(
    picker: Path, stub: Stub, capfd: pytest.CaptureFixture[str]
) -> None:
    bound = picker_binds(capfd, stub, "branch", "manage")
    shown = label_of(transform(bound["ctrl-o"], lines="20"))
    hidden = label_of(transform(bound["ctrl-o"]))
    # The preview was hidden before: the label says so with a trailing space
    assert hidden == f"{shown} "
    full_shown = label_of(transform(bound["alt-z"], shown))
    full_hidden = label_of(transform(bound["alt-z"], hidden))
    assert full_hidden == f"{full_shown} "
    # The picker's own window options: fzf inherits them for an empty value
    graph = (
        f"change-preview({fgb.preview_command()})+change-preview-label()"
        "+change-preview-window()"
    )
    for key in ("ctrl-o", "esc", "q"):
        # The graph comes back, shown or hidden again as it was
        assert transform(bound[key], shown) == f"{graph}+show-preview"
        assert transform(bound[key], hidden) == f"{graph}+hide-preview"
        # From fullscreen, with the window options, the prompt and the header
        back = f"{graph}+show-input+show-header"
        assert transform(bound[key], full_shown) == f"{back}+show-preview"
        assert transform(bound[key], full_hidden) == f"{back}+hide-preview"
    # While the info is not shown, esc and q act as usual, the mode key not
    assert transform(bound["esc"], " Mine ") == "abort"
    assert transform(bound["q"]) == "put(q)"
    assert transform(bound["alt-z"], " Mine ", "20") == ""


def test_info_opens_in_the_mode_used_last(
    picker: Path,
    stub: Stub,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    # The mode is remembered in a file of the picker's session, which the
    # mode key creates and removes; --info-mode sets the first one. The
    # directory is kept here, as it is while the picker runs, in tmp_path
    monkeypatch.setattr(fgb.tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(fgb.shutil, "rmtree", lambda path, **_: None)

    def fullscreen_opens(*argv: str) -> list[bool]:
        """Whether the info key opens fullscreen: first, then after each of
        two switches of the mode key."""
        bound = picker_binds(capfd, stub, *argv)
        opens = []
        for _ in range(3):
            opened = transform(bound["ctrl-o"], lines="20")
            opens.append("hide-input" in opened)
            transform(bound["alt-z"], label_of(opened))
        return opens

    assert fullscreen_opens("branch", "manage") == [False, True, False]
    assert fullscreen_opens("branch", "manage", "-i", "fullscreen") == [
        True,
        False,
        True,
    ]


def test_session_state_is_removed(
    picker: Path,
    stub: Stub,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(fgb.tempfile, "tempdir", str(tmp_path / "tmp"))
    (tmp_path / "tmp").mkdir()
    run(capfd, "branch", "manage", "-i", "fullscreen")
    assert list((tmp_path / "tmp").iterdir()) == []


def test_labels_leave_out_unbound_keys(
    picker: Path,
    stub: Stub,
    isolated: Path,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    # q bound by the user: not a closer, and not bound by fgb
    (isolated / ".config").mkdir()
    (isolated / ".config" / "fgbrc").write_text("FGB_FZF_OPTS=--bind=q:abort\n")
    monkeypatch.setenv("FGB_BINDKEY_INFO", "alt-i")
    monkeypatch.setenv("FGB_BINDKEY_INFO_MODE", "ctrl-f")
    bound = picker_binds(capfd, stub, "worktree", "manage")
    assert bound["q"] == "abort"
    label = label_of(transform(bound["alt-i"], lines="20"))
    assert label == " alt-i/esc close  ctrl-f fullscreen  alt-p print & quit "


def test_colored_labels(
    plain: Path,
    stub: Stub,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    # Colored as the header hints; the bindings compare them exactly
    monkeypatch.chdir(plain)
    bound = picker_binds(capfd, stub, "--color=always", "branch", "manage")
    label = label_of(transform(bound["ctrl-o"], lines="20"))
    assert label.startswith(
        " \033[1;33mctrl-o/esc/q\033[0m \033[2mclose\033[0m  \033[1;33malt-z\033[0m"
    )
    assert transform(bound["esc"], label).endswith("+show-preview")


def test_restores_the_users_preview(
    picker: Path,
    stub: Stub,
    isolated: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    (isolated / ".config").mkdir()
    fgbrc = isolated / ".config" / "fgbrc"
    fgbrc.write_text("FGB_FZF_OPTS=--preview 'cat {}' --preview-label=' Log '\n")
    bound = picker_binds(capfd, stub, "branch", "manage")
    shown = label_of(transform(bound["ctrl-o"], lines="20"))
    assert transform(bound["esc"], shown) == (
        "change-preview(cat {})+change-preview-label( Log )"
        "+change-preview-window()+show-preview"
    )
    # Without a preview of its own, the preview is emptied and hidden
    fgbrc.write_text("FGB_FZF_OPTS=--ansi\n")
    bound = picker_binds(capfd, stub, "branch", "manage")
    hidden = label_of(transform(bound["ctrl-o"]))
    assert transform(bound["esc"], hidden) == (
        "change-preview()+change-preview-label()+change-preview-window()+hide-preview"
    )


def test_fzf_without_fullscreen(
    picker: Path,
    stub: Stub,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    # Before fzf 0.59 (hide-input): beside the list only, no mode key
    monkeypatch.setenv("FGB_STUB_VERSION", "0.58.0")
    err = run(capfd, "-L", "info", "branch", "manage", "-i", "fullscreen")[2]
    assert "The info-mode key needs fzf 0.59.0; it is not bound" in err
    assert "The fullscreen info needs fzf 0.59.0; showing it beside" in err
    bound = binds(stub.calls()[0]["args"])
    assert "alt-z" not in bound
    opened = transform(bound["ctrl-o"], lines="20")
    assert "change-preview-window(right,50%,wrap)+show-preview+" in opened
    assert "show-input" not in opened
    label = label_of(opened)
    assert label == " ctrl-o/esc/q close  alt-p print & quit "
    assert transform(bound["esc"], label) == (
        f"change-preview({fgb.preview_command()})+change-preview-label()"
        "+change-preview-window()+show-preview"
    )


def test_fzf_without_info(
    picker: Path,
    stub: Stub,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    # Before fzf 0.49 ($FZF_PREVIEW_LABEL): no info key; before 0.38
    # (become): no print key either; neither is listed
    monkeypatch.setenv("FGB_STUB_VERSION", "0.48.0")
    err = run(capfd, "-L", "info", "branch", "manage")[2]
    assert "The info key needs fzf 0.49.0; it is not bound" in err
    args = stub.calls()[0]["args"]
    assert "alt-p" in binds(args)
    assert "ctrl-o" not in binds(args)
    assert "ctrl-o:info" not in args[args.index("--header") + 1]
    monkeypatch.setenv("FGB_STUB_VERSION", "0.37.0")
    err = run(capfd, "-L", "info", "branch", "manage")[2]
    assert "The print key needs fzf 0.38.0; it is not bound" in err
    args = stub.calls()[1]["args"]
    assert "alt-p" not in binds(args)
    assert "alt-p:print" not in args[args.index("--header") + 1]


def test_print_key(
    picker: Path,
    stub: Stub,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    # The info of the row under the cursor, in both modes; fzf fills in the
    # row when it runs the command in its place
    for mode in ("preview", "fullscreen"):
        action = picker_binds(capfd, stub, "branch", "manage", "-i", mode)["alt-p"]
        assert action == fgb.print_action(fgb.info_command())
        assert action.startswith("become(printf '%s\\n' @@fgb-print@@; ")
        assert action.endswith(" _info {1})")
    monkeypatch.setenv("FGB_BINDKEY_PRINT", "ctrl-p")
    assert "ctrl-p" in picker_binds(capfd, stub, "worktree", "add")


def test_print_key_prints_the_info(
    plain: Path,
    stub: Stub,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    # fzf became the info command: its output, after the mark line, is
    # printed and fgb quits
    monkeypatch.chdir(plain)
    stub.respond("@@fgb-print@@\n\033[33mbranch\033[0m : main\n")
    assert run(capfd, "branch", "manage") == (0, "branch : main\n", "")
    assert len(stub.calls()) == 1
    stub.respond("@@fgb-print@@\n\033[33mbranch\033[0m : main\n")
    out = run(capfd, "--color=always", "branch", "manage")[1]
    assert out == "\033[33mbranch\033[0m : main\n"


def test_info_command(
    plain: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(plain)
    # fzf reads it from a pipe: its colors follow the picker's
    assert " --color=always _info {1}" in fgb.info_command()
    code, out, _ = run(capfd, "--color=always", "_info", "[main]")
    assert code == 0
    assert "\033[1;33mmain\033[0m" in out
    out = run(capfd, "_info", "[main]")[1]
    assert out.startswith("branch        : main\n")
    assert "message       : add base" in out
    # No row under the cursor (nothing matches the query): nothing to show
    assert run(capfd, "_info", "") == (0, "", "")


def test_help_lists_the_keys(capfd: pytest.CaptureFixture[str]) -> None:
    out = run(capfd, "branch", "manage", "--help")[1]
    assert "alt-z          switch the shown information" in out
    assert "-i, --info-mode MODE" in out
    out = run(capfd, "--help")[1]
    assert "FGB_BINDKEY_INFO_MODE" in out
