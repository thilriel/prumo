"""File system I/O service with encoding and line-ending detection/preservation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil

ENCODING_TO_PYTHON: dict[str, str] = {
    "UTF-8": "utf-8",
    "UTF-8 BOM": "utf-8-sig",
    "UTF-16 LE": "utf-16-le",
    "UTF-16 BE": "utf-16-be",
    "Latin-1": "latin-1",
}

EOL_TO_CHARS: dict[str, str] = {
    "LF": "\n",
    "CRLF": "\r\n",
    "CR": "\r",
}


@dataclass(frozen=True)
class FileReadResult:
    content: str
    encoding: str
    line_ending: str


def detect_line_ending(text: str) -> str:
    """Detect the dominant line ending from decoded raw text."""
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    cr = text.count("\r") - crlf
    if crlf > 0 and crlf >= lf and crlf >= cr:
        return "CRLF"
    if cr > 0 and cr > lf:
        return "CR"
    return "LF"


def decode_bytes(raw: bytes) -> tuple[str, str]:
    """Decode raw file bytes and return (text, human_encoding_name)."""
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", errors="replace"), "UTF-8 BOM"
    if raw.startswith(b"\xff\xfe"):
        return raw[2:].decode("utf-16-le", errors="replace"), "UTF-16 LE"
    if raw.startswith(b"\xfe\xff"):
        return raw[2:].decode("utf-16-be", errors="replace"), "UTF-16 BE"
    try:
        return raw.decode("utf-8"), "UTF-8"
    except UnicodeDecodeError:
        return raw.decode("latin-1"), "Latin-1"


class FileService:
    """Handles reading and writing text files safely with encoding and EOL awareness."""

    @staticmethod
    def read_file(path: Path) -> FileReadResult:
        raw = path.read_bytes()
        decoded, encoding = decode_bytes(raw)
        eol = detect_line_ending(decoded)
        # Normalize to \n for QPlainTextEdit internal representation
        normalized = decoded.replace("\r\n", "\n").replace("\r", "\n")
        return FileReadResult(content=normalized, encoding=encoding, line_ending=eol)

    @staticmethod
    def read_text(path: Path) -> str:
        return FileService.read_file(path).content

    @staticmethod
    def write_file(
        path: Path,
        content: str,
        encoding: str = "UTF-8",
        line_ending: str = "LF",
        trim_trailing_whitespace: bool = False,
        insert_final_newline: bool = False,
    ) -> None:
        normalized = content.replace("\r\n", "\n").replace("\r", "\n")

        if trim_trailing_whitespace:
            lines = normalized.split("\n")
            normalized = "\n".join(line.rstrip(" \t") for line in lines)

        if insert_final_newline and normalized and not normalized.endswith("\n"):
            normalized += "\n"

        eol_chars = EOL_TO_CHARS.get(line_ending, "\n")
        output_text = normalized.replace("\n", eol_chars)

        py_encoding = ENCODING_TO_PYTHON.get(encoding, "utf-8")
        if encoding == "UTF-16 LE":
            raw = b"\xff\xfe" + output_text.encode("utf-16-le")
        elif encoding == "UTF-16 BE":
            raw = b"\xfe\xff" + output_text.encode("utf-16-be")
        else:
            raw = output_text.encode(py_encoding)

        path.write_bytes(raw)

    @staticmethod
    def write_text(path: Path, content: str) -> None:
        FileService.write_file(path, content)

    @staticmethod
    def rename_path(source: Path, new_name: str) -> Path:
        cleaned = new_name.strip()
        if not cleaned or "/" in cleaned or "\\" in cleaned:
            raise ValueError("Invalid name.")
        destination = source.parent / cleaned
        if destination.exists() and destination.resolve() != source.resolve():
            raise FileExistsError(f"'{cleaned}' already exists.")
        source.rename(destination)
        return destination

    @staticmethod
    def move_path(source: Path, target_dir: Path) -> Path:
        src_resolved = source.resolve()
        dst_dir_resolved = target_dir.resolve()
        if not dst_dir_resolved.is_dir():
            raise NotADirectoryError(f"'{target_dir}' is not a directory.")
        if src_resolved.parent == dst_dir_resolved:
            return src_resolved
        if src_resolved.is_dir() and (
            dst_dir_resolved == src_resolved or src_resolved in dst_dir_resolved.parents
        ):
            raise ValueError("Cannot move a folder into itself.")
        destination = dst_dir_resolved / src_resolved.name
        if destination.exists():
            raise FileExistsError(
                f"'{src_resolved.name}' already exists in '{dst_dir_resolved.name}'."
            )
        shutil.move(str(src_resolved), str(destination))
        return destination

    @staticmethod
    def delete_path(target: Path) -> None:
        if target.is_dir() and not target.is_symlink():
            shutil.rmtree(target)
        elif target.exists() or target.is_symlink():
            target.unlink()
