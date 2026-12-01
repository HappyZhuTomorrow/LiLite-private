"""Package the private viewer-count revision of the official unsigned LiLite 1.0.50."""

import argparse
import hashlib
import plistlib
import sys
from copy import copy
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from link_detail import link_detail

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from patch_mpv_now_playing_1_0_50 import EXECUTABLE, INSTRUCTIONS, OFFICIAL_IPA_SHA256


REVISION = "06"
APP = "Payload/PiliNative.app"
FRAMEWORK = "LiLiteViewers"
FRAMEWORK_PATH = f"{APP}/Frameworks/{FRAMEWORK}.framework"
ADAPTERS_SHA256 = "a31a3361b78358b473b9050b962cd85f2cb4eae269251c94152686918f203a44"
CARD_CLOSE = (
    # Both a Back tap and the start of an interactive pop stage this scene.
    (0x12E1A84, "f40300aa", "67ba8094"),  # bl LiLite150StageCardCover
)
AUDIO_RESUME = (
    # Append a zero-initialized, per-player flag to this build's MPContext.
    # The existing talloc parent, allocation name and all public offsets stay intact.
    (0x282CCD0, "01a08052", "01a18052"),  # sizeof(MPContext) + 8
    (0x282CCD4, "4e620194", "7f620194"),  # ta_zalloc_size(NULL, expanded_size)
    # Supply the first rebind's seek target on the original mpv serial queue.
    # The worker retains the original target in d11 for its recovery path.
    (0xFBDA3C, "601dab4e", "d5498d94"),  # bl LiLite150AudioResume
    # First video frame is ready. Align its successor against continuous audio.
    (0x2831C38, "48008052", "92792b94"),  # bl LiLite150ResumeClock
    # A user seek, a file change or two failed video rebinds ends this handoff.
    (0x2830720, "7f620a39", "287f2b94"),  # bl LiLite150ResetResume
    (0xFBDA88, "75c06694", "564a8d94"),  # bl LiLite150FinishResumeRetry
)

# The About panel shows the mainline release followed by our private revision.
# Its other consumers (including the upstream update check) keep the official
# bundle version and build. The two strings below are Swift inline strings.
ABOUT = (
    (0x12946A8, "60058052", "c0058052"),  # "." between the mainline and revision
    (0x12946D4,
     "60c888d240a8aef2c08dccf280adecf2c1aa8cd2416eaef221edcdf2c1edfdf2",
     "80298dd28029adf280aeccf240aaecf2c12e8dd2612eadf2e1cdcdf201c0fdf2"),  # LiLiteRevision
    # Version & Updates, both OS availability paths. Read our displayed
    # version literal instead of the upstream comparator's cached version.
    (0x13D750C, "882501f008e13891", "c8f900b008010691"),
    (0x13D7618, "882501f008e13891", "c8f900b008010691"),
)


def private_executable(original: bytes, row: bytes) -> bytes:
    if hashlib.sha256(row).hexdigest() != ADAPTERS_SHA256:
        raise ValueError("Unexpected compiled 1.0.50 player adapters")
    # An inline Swift String (up to 15 UTF-8 bytes) at VM address 0x103310180.
    display = f"1.0.50.{REVISION}".encode("ascii")
    if len(display) > 15:
        raise ValueError("The private display version must fit in a Swift small string")
    literal = display.ljust(15, b"\0") + bytes([0xE0 | len(display)])
    adapters = bytearray(row)
    adapters[128:144] = literal
    binary = bytearray(link_detail(original, adapters))
    for offset, expected_hex, replacement_hex in (*INSTRUCTIONS, *ABOUT, *AUDIO_RESUME, *CARD_CLOSE):
        expected, replacement = bytes.fromhex(expected_hex), bytes.fromhex(replacement_hex)
        if len(expected) != len(replacement) or binary[offset:offset + len(expected)] != expected:
            raise ValueError(f"Unexpected official instruction at {offset:#x}")
        binary[offset:offset + len(expected)] = replacement
    return bytes(binary)


def framework_entry(path, timestamp, executable=False):
    entry = ZipInfo(f"{FRAMEWORK_PATH}/{path}", timestamp)
    entry.create_system = 3
    entry.external_attr = (0o100755 if executable else 0o100644) << 16
    entry.compress_type = ZIP_DEFLATED
    return entry


def package(source: Path, row: Path, framework: Path, output: Path):
    write_package(source, row, framework, output, version="1.0.50", build="75", revision=REVISION,
                  official_digest=OFFICIAL_IPA_SHA256, patch_executable=private_executable)


def write_package(source, row, framework, output, *, version, build, revision,
                  official_digest, patch_executable):
    if output.resolve() in {source.resolve(), row.resolve(), framework.resolve()}:
        raise ValueError("Choose a separate output IPA")
    if hashlib.sha256(source.read_bytes()).hexdigest() != official_digest:
        raise ValueError(f"Expected the official LiLite {version} ({build}) release")

    with ZipFile(source) as original:
        info = plistlib.loads(original.read(f"{APP}/Info.plist"))
        if (info["CFBundleShortVersionString"], info["CFBundleVersion"]) != (version, build):
            raise ValueError("Unexpected mainline release or build")
        info["LiLiteRevision"] = revision
        modifications = {
            EXECUTABLE: patch_executable(original.read(EXECUTABLE), row.read_bytes()),
            f"{APP}/Info.plist": plistlib.dumps(info, fmt=plistlib.FMT_BINARY, sort_keys=False),
        }
        bundle = {
            "CFBundleIdentifier": "com.liuliuya.PiliNative.LiLiteViewers",
            "CFBundleName": FRAMEWORK, "CFBundleExecutable": FRAMEWORK,
            "CFBundlePackageType": "FMWK", "CFBundleInfoDictionaryVersion": "6.0",
            "CFBundleShortVersionString": info["CFBundleShortVersionString"],
            "CFBundleVersion": info["CFBundleVersion"],
            "CFBundleSupportedPlatforms": ["iPhoneOS"], "MinimumOSVersion": "17.0",
        }
        stamp = original.getinfo(EXECUTABLE).date_time
        with ZipFile(output, "x") as ipa:
            ipa.comment = original.comment
            for entry in original.infolist():
                data = modifications[entry.filename] if entry.filename in modifications else original.read(entry)
                ipa.writestr(copy(entry), data)
            ipa.writestr(framework_entry(FRAMEWORK, stamp, executable=True), framework.read_bytes())
            ipa.writestr(framework_entry("Info.plist", stamp), plistlib.dumps(bundle, fmt=plistlib.FMT_BINARY))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "row", "framework", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    package(args.source, args.row, args.framework, args.output)
