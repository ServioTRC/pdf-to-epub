"""Pruebas de la CLI (tarea 10; §5.22 y §8 de design.md)."""

from __future__ import annotations

from pathlib import Path

import pytest

from pdf2epub import cli
from pdf2epub.cli import main
from pdf2epub.validate import ValidationResult
from pdf_factory import make_broken_pdf, make_comic_pdf, make_encrypted_pdf, make_text_pdf

_DEFAULT_ARGS = ["--size", "300x460", "--jobs", "1", "--no-validate"]


def _run(args: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    """Llama a ``main`` y devuelve (código, stdout, stderr)."""
    code = main(args)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--version"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "pdf2epub 0.1.0" in captured.out


def test_convert_comic(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pdf = make_comic_pdf(tmp_path / "comic.pdf", n_pages=6)
    out_dir = tmp_path / "out"
    code, out, _err = _run(
        [str(pdf), "-o", str(out_dir), *_DEFAULT_ARGS],
        capsys,
    )
    assert code == 0
    assert (out_dir / "comic.epub").exists()
    assert "OK" in out
    assert "fijo" in out


def test_repeat_without_overwrite_is_skipped(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pdf = make_comic_pdf(tmp_path / "comic.pdf", n_pages=6)
    out_dir = tmp_path / "out"
    _run([str(pdf), "-o", str(out_dir), *_DEFAULT_ARGS], capsys)

    code, out, _err = _run([str(pdf), "-o", str(out_dir), *_DEFAULT_ARGS], capsys)
    assert code == 0
    assert "OMITIDO" in out


def test_overwrite_rewrites_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pdf = make_comic_pdf(tmp_path / "comic.pdf", n_pages=6)
    out_dir = tmp_path / "out"
    _run([str(pdf), "-o", str(out_dir), *_DEFAULT_ARGS], capsys)
    epub = out_dir / "comic.epub"
    mtime_before = epub.stat().st_mtime_ns

    code, out, _err = _run([str(pdf), "-o", str(out_dir), "--overwrite", *_DEFAULT_ARGS], capsys)
    assert code == 0
    assert epub.stat().st_mtime_ns != mtime_before
    assert "OK" in out


def test_existing_part_is_skipped_or_overwritten(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pdf = make_comic_pdf(tmp_path / "comic.pdf", n_pages=6)
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    (out_dir / "comic_parte1de2.epub").write_bytes(b"x")

    code, out, _err = _run([str(pdf), "-o", str(out_dir), *_DEFAULT_ARGS], capsys)
    assert code == 0
    assert "OMITIDO" in out
    assert (out_dir / "comic_parte1de2.epub").exists()
    assert not (out_dir / "comic.epub").exists()

    code, out, _err = _run([str(pdf), "-o", str(out_dir), "--overwrite", *_DEFAULT_ARGS], capsys)
    assert code == 0
    assert not (out_dir / "comic_parte1de2.epub").exists()
    assert (out_dir / "comic.epub").exists()


def test_broken_pdf_reports_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pdf = make_broken_pdf(tmp_path / "roto.pdf")
    code, out, _err = _run([str(pdf), *_DEFAULT_ARGS], capsys)
    assert code == 1
    assert "ERROR" in out
    assert "no es un PDF válido" in out


def test_encrypted_pdf_reports_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pdf = make_encrypted_pdf(tmp_path / "cifrado.pdf")
    code, out, _err = _run([str(pdf), *_DEFAULT_ARGS], capsys)
    assert code == 1
    assert "contraseña" in out


def test_nonexistent_path_reports_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _err = _run([str(tmp_path / "no_existe.pdf"), *_DEFAULT_ARGS], capsys)
    assert code == 1
    assert "no existe" in out


def test_folder_with_two_comics_and_a_txt(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make_comic_pdf(tmp_path / "a.pdf", n_pages=2)
    make_comic_pdf(tmp_path / "MAYUS.PDF", n_pages=2)
    (tmp_path / "nota.txt").write_text("no es un pdf")
    out_dir = tmp_path / "out"

    code, out, _err = _run([str(tmp_path), "-o", str(out_dir), *_DEFAULT_ARGS], capsys)
    assert code == 0
    assert (out_dir / "a.epub").exists()
    assert (out_dir / "MAYUS.epub").exists()


def test_recursive_finds_pdf_in_subfolder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sub = tmp_path / "sub"
    sub.mkdir()
    make_comic_pdf(sub / "b.pdf", n_pages=2)
    out_dir = tmp_path / "out"

    code, out, _err = _run(
        [str(tmp_path), "--recursive", "-o", str(out_dir), *_DEFAULT_ARGS], capsys
    )
    assert code == 0
    assert (out_dir / "b.epub").exists()


def test_inspect_shows_mode_and_stats(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pdf = make_comic_pdf(tmp_path / "comic.pdf", n_pages=6)
    out_dir = tmp_path / "out"

    code, out, _err = _run([str(pdf), "-o", str(out_dir), "--inspect", *_DEFAULT_ARGS], capsys)
    assert code == 0
    assert "modo: fijo" in out
    assert "imagen a página completa: 100%" in out
    assert not out_dir.exists() or not any(out_dir.glob("*.epub"))


def test_inspect_forced_layout(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pdf = make_comic_pdf(tmp_path / "comic.pdf", n_pages=6)
    code, out, _err = _run([str(pdf), "--inspect", "--layout", "reflow", *_DEFAULT_ARGS], capsys)
    assert code == 0
    assert "(forzado)" in out


@pytest.mark.parametrize(
    "extra_args",
    [
        ["--quality", "10"],
        ["--max-part-mb", "5"],
        ["--jobs", "0"],
        ["--size", "abc"],
        ["--language", "123"],
    ],
)
def test_invalid_options_exit_with_code_2(
    tmp_path: Path, extra_args: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    pdf = make_comic_pdf(tmp_path / "comic.pdf", n_pages=2)
    with pytest.raises(SystemExit) as exc_info:
        main([str(pdf), *extra_args])
    assert exc_info.value.code == 2


def test_pages_out_of_range_reports_resolve_pages_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pdf = make_comic_pdf(tmp_path / "comic.pdf", n_pages=6)
    code, out, _err = _run([str(pdf), "--pages", "99", *_DEFAULT_ARGS], capsys)
    assert code == 1
    assert "ERROR" in out
    assert "99" in out


def test_epubcheck_unavailable_warns_once_for_two_pdfs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    make_comic_pdf(tmp_path / "a.pdf", n_pages=2)
    make_comic_pdf(tmp_path / "b.pdf", n_pages=2)
    out_dir = tmp_path / "out"

    monkeypatch.setattr(cli, "epubcheck_available", lambda: False)

    code, out, err = _run(
        [str(tmp_path), "-o", str(out_dir), "--size", "300x460", "--jobs", "1"], capsys
    )
    assert code == 0
    combined = out + err
    assert combined.count("epubcheck no está disponible") == 1


@pytest.mark.epubcheck
def test_epubcheck_runs_and_passes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pdf = make_comic_pdf(tmp_path / "comic.pdf", n_pages=2)
    out_dir = tmp_path / "out"

    code, out, err = _run(
        [str(pdf), "-o", str(out_dir), "--size", "300x460", "--jobs", "1"], capsys
    )
    assert code == 0
    combined = out + err
    assert "epubcheck: sin errores ni avisos" in combined


def test_overwrite_with_failing_pages_keeps_existing_epub(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pdf = make_comic_pdf(tmp_path / "comic.pdf", n_pages=6)
    out_dir = tmp_path / "out"
    _run([str(pdf), "-o", str(out_dir), *_DEFAULT_ARGS], capsys)
    assert (out_dir / "comic.epub").exists()

    code, out, _err = _run(
        [str(pdf), "-o", str(out_dir), "--overwrite", "--pages", "99", *_DEFAULT_ARGS], capsys
    )
    assert code == 1
    assert "ERROR" in out
    assert (out_dir / "comic.epub").exists()


def test_existing_outputs_filters_similar_names(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    (out_dir / "historia.epub").write_bytes(b"x")
    (out_dir / "historia_parte1de2.epub").write_bytes(b"x")
    (out_dir / "historia_partes_de_la_guerra.epub").write_bytes(b"x")

    result = cli.existing_outputs(out_dir, "historia")
    assert {p.name for p in result} == {"historia.epub", "historia_parte1de2.epub"}


def test_directory_in_place_of_output_does_not_stop_batch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make_comic_pdf(tmp_path / "dos.pdf", n_pages=2)
    make_comic_pdf(tmp_path / "uno.pdf", n_pages=2)
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    (out_dir / "dos.epub").mkdir()

    code, out, _err = _run(
        [
            str(tmp_path / "dos.pdf"),
            str(tmp_path / "uno.pdf"),
            "-o",
            str(out_dir),
            "--overwrite",
            *_DEFAULT_ARGS,
        ],
        capsys,
    )
    assert code == 1
    assert (out_dir / "uno.epub").exists()
    assert "Resumen" in out


def test_epubcheck_only_warnings_keeps_ok_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pdf = make_comic_pdf(tmp_path / "comic.pdf", n_pages=2)
    out_dir = tmp_path / "out"

    monkeypatch.setattr(
        cli,
        "run_epubcheck",
        lambda path, timeout=900: ValidationResult(0, 0, 3, ("WARNING(X) a: b",)),
    )

    code, out, err = _run(
        [str(pdf), "-o", str(out_dir), "--size", "300x460", "--jobs", "1"], capsys
    )
    assert code == 0
    combined = out + err
    assert "epubcheck: 0 errores, 3 avisos" in combined
    assert "OK" in out


def test_epubcheck_fatal_sets_error_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pdf = make_comic_pdf(tmp_path / "comic.pdf", n_pages=2)
    out_dir = tmp_path / "out"

    monkeypatch.setattr(
        cli,
        "run_epubcheck",
        lambda path, timeout=900: ValidationResult(1, 0, 0, ("FATAL(X) a: b",)),
    )

    code, out, err = _run(
        [str(pdf), "-o", str(out_dir), "--size", "300x460", "--jobs", "1"], capsys
    )
    assert code == 1
    combined = out + err
    assert "1 errores" in combined
    assert "ERROR" in out


def test_same_output_path_from_two_pdfs_is_an_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    make_comic_pdf(tmp_path / "a" / "comic.pdf", n_pages=2)
    make_comic_pdf(tmp_path / "b" / "comic.pdf", n_pages=2)
    out_dir = tmp_path / "out"

    code, out, _err = _run(
        [str(tmp_path), "--recursive", "-o", str(out_dir), *_DEFAULT_ARGS], capsys
    )
    assert code == 1
    assert "mismo EPUB" in out


def test_quality_not_a_number_exits_with_code_2(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["dummy.pdf", "--quality", "abc"])
    assert exc_info.value.code == 2
    captured = capsys.readouterr()
    assert "no es un número entero" in captured.err


# --- modo fluido (tarea 15) --------------------------------------------------------------


def test_convert_text_pdf_uses_reflow(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pdf = make_text_pdf(tmp_path / "libro.pdf")
    out_dir = tmp_path / "out"
    code, out, _err = _run([str(pdf), "-o", str(out_dir), *_DEFAULT_ARGS], capsys)
    assert code == 0
    assert (out_dir / "libro.epub").exists()
    assert "fluido" in out


def test_text_pdf_with_forced_fixed_layout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pdf = make_text_pdf(tmp_path / "libro.pdf")
    out_dir = tmp_path / "out"
    code, out, _err = _run(
        [str(pdf), "-o", str(out_dir), "--layout", "fixed", *_DEFAULT_ARGS], capsys
    )
    assert code == 0
    assert (out_dir / "libro.epub").exists()
    assert "fijo" in out


def test_reflow_warns_when_epub_exceeds_max_part_size(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pdf = make_text_pdf(tmp_path / "libro.pdf")
    out_dir = tmp_path / "out"

    def _fake_convert_reflow(pdf_path, out_path, options, meta, progress):
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(b"0" * 11_000_000)
        return [out_path]

    monkeypatch.setattr(cli, "convert_reflow", _fake_convert_reflow)

    code, out, err = _run(
        [
            str(pdf),
            "-o",
            str(out_dir),
            "--layout",
            "reflow",
            "--max-part-mb",
            "10",
            "--no-validate",
            "--jobs",
            "1",
        ],
        capsys,
    )
    assert code == 0
    combined = out + err
    assert "AVISO: el EPUB pesa 11 MB; Send to Kindle admite hasta 10 MB." in combined


def test_reflow_no_warning_when_under_max_part_size(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pdf = make_text_pdf(tmp_path / "libro.pdf")
    out_dir = tmp_path / "out"

    def _fake_convert_reflow(pdf_path, out_path, options, meta, progress):
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(b"0" * 1_000)
        return [out_path]

    monkeypatch.setattr(cli, "convert_reflow", _fake_convert_reflow)

    code, out, err = _run(
        [
            str(pdf),
            "-o",
            str(out_dir),
            "--layout",
            "reflow",
            "--max-part-mb",
            "10",
            "--no-validate",
            "--jobs",
            "1",
        ],
        capsys,
    )
    assert code == 0
    combined = out + err
    assert "AVISO" not in combined


@pytest.mark.epubcheck
def test_reflow_epubcheck_via_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pdf = make_text_pdf(tmp_path / "libro.pdf")
    out_dir = tmp_path / "out"

    code, out, err = _run(
        [str(pdf), "-o", str(out_dir), "--size", "300x460", "--jobs", "1"], capsys
    )
    assert code == 0
    combined = out + err
    assert "epubcheck: sin errores ni avisos" in combined
