"""Write a zip whose names are marked as UTF-8.

Windows tar stores Chinese names in the system code page. Other computers
then unpack a garbled folder. The UTF-8 flag keeps 豆包体生成器 readable.
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path


def main() -> None:
    source = Path(sys.argv[1])
    destination = Path(sys.argv[2])
    if destination.exists():
        destination.unlink()
    folder = source.name
    files = sorted(path for path in source.rglob("*") if path.is_file())
    with zipfile.ZipFile(destination, "w") as archive:
        for path in files:
            arcname = (Path(folder) / path.relative_to(source)).as_posix()
            info = zipfile.ZipInfo.from_file(path, arcname=arcname)
            info.flag_bits |= 0x800
            with path.open("rb") as handle:
                payload = handle.read()
            archive.writestr(info, payload, compress_type=zipfile.ZIP_DEFLATED)


if __name__ == "__main__":
    main()
