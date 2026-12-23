"""BeerSmith ingredient library uploaded from the Stock page: the .bsmx files
themselves (Grain, Hops, Yeast, Misc) or a BeerSmith backup .zip holding them."""

import base64
import binascii
import io
import zipfile

from sqlalchemy.orm import Session

from brewing_api.application.beersmith_catalog import MARKERS, import_beersmith_catalog
from brewing_api.application.errors import DomainError
from brewing_api.domain.identity.models import User

MAX_FILE = 25 * 1024 * 1024
MAX_UNZIPPED = 120 * 1024 * 1024


def _text(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def _library_files(files: list) -> dict[str, str]:
    """Recognise each file by its contents, so renamed files still work."""
    found: dict[str, str] = {}
    candidates: list[str] = []
    for item in files:
        try:
            raw = base64.b64decode(item.content_base64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise DomainError(f"{item.name} could not be read.") from exc
        if len(raw) > MAX_FILE:
            raise DomainError(f"{item.name} is larger than 25 MB.")
        if raw[:2] == b"PK":
            try:
                archive = zipfile.ZipFile(io.BytesIO(raw))
            except zipfile.BadZipFile as exc:
                raise DomainError(f"{item.name} is not a readable zip file.") from exc
            members = [m for m in archive.infolist() if m.filename.lower().endswith(".bsmx")]
            if sum(m.file_size for m in members) > MAX_UNZIPPED:
                raise DomainError(f"{item.name} unpacks to more than 120 MB.")
            for member in members:
                if member.file_size > MAX_FILE:
                    continue
                base = member.filename.replace("\\", "/").rsplit("/", 1)[-1]
                named = next((n for n in MARKERS if n.lower() == base.lower()), None)
                if named:
                    # A backup names its files; take those as they are.
                    text = _text(archive.read(member))
                    if "<!DOCTYPE" in text or "<!ENTITY" in text:
                        raise DomainError(f"{base} declares a DOCTYPE or entities.")
                    found.setdefault(named, text)
            # Other files in a backup (recipes, cloud copies) are never read.
        else:
            candidates.append(_text(raw))
    for text in candidates:
        if "<!DOCTYPE" in text or "<!ENTITY" in text:
            raise DomainError("A file declares a DOCTYPE or entities, which isn't allowed.")
        for filename, marker in MARKERS.items():
            # A recipe file names grains too; a library file is mostly that one kind.
            if marker in text and filename not in found and "<F_R_NAME>" not in text:
                found[filename] = text
                break
    if not found:
        raise DomainError(
            "No BeerSmith ingredient files found. Pick Grain.bsmx, Hops.bsmx, Yeast.bsmx "
            "and Misc.bsmx, or a BeerSmith backup .zip."
        )
    return found


def import_library_upload(db: Session, user: User, files: list) -> dict:
    texts = _library_files(files)
    report = import_beersmith_catalog(db, user, None, texts=texts)
    return {
        "files": sorted(texts),
        "ingredients_created": report.ingredients_created,
        "ingredients_described": report.ingredients_described,
        "opening_lots": report.opening_lots,
        "inventory_updated": report.inventory_updated,
        "inventory_cleared": report.inventory_cleared,
        "inventory_value": report.inventory_value,
        "warnings": report.warnings,
    }
