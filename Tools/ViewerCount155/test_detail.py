"""Validate build 80's viewer-count row and private version displays."""
import argparse
from pathlib import Path
import plistlib
import runpy
import struct
from zipfile import ZipFile

from detail import ABOUT, CALL_ORIGINAL, CALL_SITE, ROW, VERSION_LITERAL

# Exercise the same optional-CID and ASLR cases as the earlier host with this
# compiler's row register and detail metadata slot.
shared = runpy.run_path(str(Path(__file__).resolve().parents[1] / "ViewerCount152" / "test_detail.py"))
fields, BASE, APP = (shared[name] for name in ("fields", "BASE", "APP"))


def check_adapter(code):
    shared["check_adapter"](code, row_register=25, metadata_slot=0x90)


def check_host(ipa, original):
    with ZipFile(ipa) as bundle:
        info = plistlib.loads(bundle.read(APP + "Info.plist"))
        host = bundle.read(APP + "PiliNative")
    assert (info["CFBundleShortVersionString"], info["CFBundleVersion"]) == ("1.0.55", "80")
    video = fields(host, 0x2E2E128, "Video")
    metadata = 0x361D168
    assert struct.unpack_from("<Q", host, metadata)[0] == 0x200
    assert struct.unpack_from("<I", host, metadata + 8)[0] == 0x2E2E128
    offsets = struct.unpack_from(f"<{len(video)}I", host, metadata + 16)
    assert (offsets[video.index("bvid")], offsets[video.index("cid")]) == (0x180, 0x270)
    assert fields(host, 0x2E34258, "ArchiveMetadata")[4] == "trailing"
    index = fields(host, 0x2E356BC, "DetailView").index("__cid")
    assert 16 + index * 4 == 0xA8
    # This same native builder calls the State<Int64?> getter using that field entry.
    assert host[0x1012880:0x10128B4].hex() == (
        "768a40f9684a40f9759240f95803003714a980b92040019000003b91e1dd00d021800291f8d1bf9768c20491d402148b6edc6d94")
    for address, old, new in ABOUT:
        expected = bytes.fromhex(old if original else new)
        assert host[address:address + len(expected)] == expected
    site = host[CALL_SITE:CALL_SITE + 4]
    if original:
        assert site == CALL_ORIGINAL
    else:
        instruction, = struct.unpack("<I", site)
        assert instruction == (0x94000000 | ((ROW - BASE - CALL_SITE) // 4))
        version = "1.0.55.03"
        assert info["LiLiteRevision"] == version.rsplit(".", 1)[1]
        literal = VERSION_LITERAL - BASE
        assert host[literal:literal + 16] == version.encode("ascii").ljust(15, b"\0") + b"\xe9"
        check_adapter(host[ROW - BASE:literal])
    print("Verified 1.0.55 video metadata, detail selection, About and both version display routes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--original", action="store_true")
    mode.add_argument("--adapter", action="store_true")
    args = parser.parse_args()
    if args.adapter:
        check_adapter(args.file.read_bytes()[:VERSION_LITERAL - ROW])
    else:
        check_host(args.file, args.original)
