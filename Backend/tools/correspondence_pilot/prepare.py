"""Finds each attachment in the archive, decrypts it and reads whatever text it already has (free, no API)."""

import hashlib
import io
import os
import re
import shutil
import sys
import zipfile
from collections import Counter

from common import ARCHIVE, OUT, ROOT, load, save

sys.path.insert(0, str(ROOT))
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes  # noqa: E402
from PIL import Image, ImageSequence  # noqa: E402

from app.features.documents.ingestion.parser import parse_document_pages  # noqa: E402

KEY = bytes.fromhex((OUT / "file.key").read_text().strip())
FILES = OUT / "files"
SUPPORTED = {".pdf", ".docx", ".pptx", ".xlsx", ".doc", ".xls", ".txt"}
_ID = re.compile(r"\[(\d+-\d+-\d+-\d+)\]")


def norm(path: str) -> str | None:
    path = re.sub("/+", "/", path.replace("\\", "/").lower().replace("ي", "ی").replace("ك", "ک"))
    start = path.find("entityuploadedfiles/")
    return path[start + 20:] if start >= 0 else None


def zip_name(info: zipfile.ZipInfo) -> str:
    if info.flag_bits & 0x800:
        return info.filename
    raw = info.filename.encode("cp437")
    for encoding in ("utf-8", "cp720", "cp1256"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            pass
    return info.filename


def build_index(archive: zipfile.ZipFile):
    full, stem, by_id = {}, {}, {}
    for info in archive.infolist():
        key = None if info.is_dir() else norm(zip_name(info))
        if key:
            full[key] = info
            stem.setdefault(os.path.splitext(key)[0], info)
            if match := _ID.search(key.rsplit("/", 1)[-1]):
                by_id[(key.rsplit("/", 1)[0], match.group(1))] = info

    folders: dict[str, list] = {}
    for key, info in full.items():
        folder, _, name = key.rpartition("/")
        folders.setdefault(folder, []).append((name, info))

    def fuzzy(key: str, size: int):
        """The archiver wrote the Persian-only letters as "_": same folder, matching name pattern, compatible size."""
        folder, _, name = key.rpartition("/")
        wanted = re.sub("[پچژگ]", "_", name)
        hits = [i for n, i in folders.get(folder, []) if re.sub("[پچژگ]", "_", n) in (wanted, os.path.splitext(wanted)[0])
                and 0 <= i.file_size - size <= 600]
        return hits[0] if len(hits) == 1 else None

    def find(path: str, size: int):
        key = norm(path)
        if not key:
            return None
        match = _ID.search(key.rsplit("/", 1)[-1])
        return full.get(key) or stem.get(os.path.splitext(key)[0]) or stem.get(key) or (
            match and by_id.get((key.rsplit("/", 1)[0], match.group(1)))) or fuzzy(key, size)

    return find


def decrypt(data: bytes) -> tuple[bytes, str]:
    """Farzin87 container -> (content, extension)."""
    if data[:8] != b"Farzin87":
        return data, ""
    decryptor = Cipher(algorithms.AES(KEY), modes.CBC(data[8:24])).decryptor()
    body = data[24:]
    plain = decryptor.update(body[: len(body) // 16 * 16]) + decryptor.finalize()
    if plain and 1 <= plain[-1] <= 16:
        plain = plain[: -plain[-1]]
    header = re.match(rb"r:[^|]*\|[^|]*\|([^|]*)\|[^|]*\|>", plain[:2000])
    if not header:
        raise ValueError("unknown header after decryption")
    return plain[header.end():], header.group(1).decode("utf-8", "replace").lower()


def main() -> None:
    shutil.rmtree(FILES, ignore_errors=True)
    FILES.mkdir(parents=True)
    docs = []
    with zipfile.ZipFile(ARCHIVE) as archive:
        find = build_index(archive)
        for record in load("files.json"):
            doc = {"file_id": record["file_id"], "letter": record["id"], "kind": record["kind"], "pages": []}
            docs.append(doc)
            info = find(record.get("path") or "", record.get("size") or 0)
            if info is None:
                doc["status"] = "missing"
                continue
            try:
                data, ext = decrypt(archive.read(info))
                ext = ext or os.path.splitext(record["path"])[1].lower()
                doc["ext"], doc["sha"] = ext, hashlib.sha256(data).hexdigest()
                folder = FILES / str(record["file_id"])
                folder.mkdir()
                if data[:4] in (b"II*\0", b"MM\0*") or data[:3] == b"\xff\xd8\xff" or data[:4] == b"\x89PNG":
                    with Image.open(io.BytesIO(data)) as image:
                        for number, frame in enumerate(ImageSequence.Iterator(image), 1):
                            target = folder / f"p{number}.png"
                            frame.convert("RGB").save(target)
                            doc["pages"].append({"page": number, "text": "", "image": str(target.relative_to(OUT))})
                elif (data[:4] == b"%PDF" and (ext := ".pdf")) or ext in SUPPORTED:
                    source = folder / f"source{ext}"
                    source.write_bytes(data)
                    for page in parse_document_pages(str(source)):
                        entry = {"page": page.page_number, "text": "" if page.needs_ocr else page.text}
                        if page.needs_ocr and ext == ".pdf":
                            entry["pdf"] = str(source.relative_to(OUT))
                        doc["pages"].append(entry)
                else:
                    doc["status"] = "unsupported"
                    continue
                doc["status"] = "ok"
            except Exception as exc:  # noqa: BLE001 - one bad file must not stop the pilot
                doc["status"], doc["error"] = "failed", f"{type(exc).__name__}: {exc}"[:200]
    save("docs.json", docs)
    print(Counter(d["status"] for d in docs))
    print("ext", Counter(d.get("ext") for d in docs).most_common(10))
    for kind in (5, 4):
        pages = [p for d in docs if d["kind"] == kind for p in d["pages"]]
        need = sum(1 for p in pages if "image" in p or "pdf" in p)
        print("kind", kind, "files", sum(d["kind"] == kind for d in docs), "pages", len(pages), "need_ocr", need)


main()
