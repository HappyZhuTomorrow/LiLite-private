"""Trace 1.0.50's actual foreground restore and user seek commands at libmpv's boundary.

Pass the main executable or an unsigned IPA. Use --original to check the pre-fix trace.
iOS notifications, Swift runtime services and the audio clock are fixtures, not live devices.
"""

import argparse
from dataclasses import dataclass
from pathlib import Path
import struct
from zipfile import is_zipfile, ZipFile

from unicorn import Uc, UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM
from unicorn import arm64_const as arm


BASE = 0x100000000
HEAP = 0x50000000
PLAYER, PICTURE, CORE, METADATA = (HEAP + n for n in (0x1000, 0x2000, 0x3000, 0x4000))
SWIFT_STRING, WEAK, STACK, RETURN = (HEAP + n for n in (0x5000, 0x7000, 0xA000, 0xC000))
HANDLE = HEAP + 0xD000
CONTEXT = HEAP + 0x10000
X = [getattr(arm, f"UC_ARM64_REG_X{i}") for i in range(31)]
D = [getattr(arm, f"UC_ARM64_REG_D{i}") for i in range(32)]

# Supply resolved offsets of the app's private fields like the Swift runtime on iOS.
IVARS = {
    0x10358BF18: 0x20,  # MPVPlayer.inactive
    0x10358BF20: 0x21,  # video kept through previous lifecycle event
    0x10388AAF8: 0x22,  # MPVPlayer.audioOnly
    0x10358BF08: 0x28,  # MPVPlayer.picture
    0x10358BD10: 0x10, 0x10358BCF0: 0x11, 0x10358BD08: 0x12,  # PiP flags
    0x10358B200: 0x30, 0x10358B1F8: 0x50,  # MPVCore.stopped and snapshot
}
SNAPSHOT = CORE + IVARS[0x10358B1F8]
HOST_TIME = 99.0
START_PTS = 30.0
RETURN_TIME = HOST_TIME + 0.125


@dataclass(frozen=True)
class Playback:
    speed: float = 1
    paused: bool = False
    buffering: bool = False
    ended: bool = False
    loaded: bool = True
    listen: bool = False
    was_kept: bool = False
    pip: bool = False
    core_idle: bool | None = False
    audio_pts: float | None = START_PTS
    auto_failures: int = 0


class Trace:
    # The fixture data model is shared across builds. Each build's entry points,
    # imported services and resolved ivar locations refer to its own executable.
    ivars = IVARS
    guard_pointer = 0x1034C2AE8
    noop_services = (0x10296D890, 0x10296CEB8, 0x102980AC0, 0x10296CFA8,
                     0x10296CF24, 0x10296DC98, 0x10296DC08)
    release_retry_string = 0x10296DC5C
    load_core = 0x10296E04C
    snapshot_metadata = 0x100FC2E94
    read_uptime = 0x10298AC20
    bridge_string = 0x102969CC0
    get_property = 0x102810F60
    set_property = 0x102810F38
    format_timestamp = 0x10296D548
    mpv_command = 0x1028108F0
    playback_rate = (0x100FCCE98, 0x100FCCEEC)
    restore_flags = (0x100FCD434, 0x100FCD4D4)
    seek_decision = (0x100FCD5F4, 0x100FCD604)
    rebind_worker = 0x100FBD8D8
    scrub_command = 0x100FBF8E4
    scrub_submit = 0x100FBE5D0

    def __init__(self, image):
        self.vm = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        # Include zero-fill past the file for dynamically resolved global offsets.
        mapped = max(len(image), max(self.ivars) - BASE + 8)
        self.vm.mem_map(BASE, (mapped + 4095) & ~4095)
        self.vm.mem_write(BASE, image)
        self.vm.mem_map(HEAP, 0x20000)
        for address, offset in self.ivars.items():
            self.write64(address, offset)
        # A minimal snapshot field-offset table (speed, paused, buffering, loaded, ended).
        for member, offset in [(0x20, 0x10), (0x24, 0x20), (0x28, 0x21), (0x40, 0x22), (0x44, 0x23)]:
            self.vm.mem_write(METADATA + member, struct.pack("<i", offset))
        self.write64(CORE + 0x18, HANDLE)
        self.write64(HANDLE + 0x48, CONTEXT)
        self.write64(self.guard_pointer, HEAP)  # resolved stack-guard pointer
        self.vm.mem_write(SWIFT_STRING + 0x20, b"videotoolbox\0")
        self.events = []
        self.vm.hook_add(UC_HOOK_CODE, self.runtime_call)

    def write64(self, address, value):
        self.vm.mem_write(address, struct.pack("<Q", value))

    def read64(self, address):
        return struct.unpack("<Q", self.vm.mem_read(address, 8))[0]

    def string(self, address):
        return bytes(self.vm.mem_read(address, 100)).split(b"\0", 1)[0].decode()

    def set_double(self, index, value):
        self.vm.reg_write(D[index], struct.unpack("<Q", struct.pack("<d", value))[0])

    def get_double(self, index):
        return struct.unpack("<d", struct.pack("<Q", self.vm.reg_read(D[index])))[0]

    def run(self, start, end):
        self.vm.emu_start(start, end, count=600)
        assert self.vm.reg_read(arm.UC_ARM64_REG_PC) == end, hex(start)

    def runtime_call(self, vm, address, size, _):
        read, write = vm.reg_read, vm.reg_write
        if address in self.noop_services:
            pass  # Swift access/retains/releases and ProcessInfo singleton
        elif address == self.release_retry_string:  # release_x19 at the end of the original retry
            assert read(X[19]) == SWIFT_STRING
            self.retry_releases += 1
        elif address == self.load_core:
            write(X[0], CORE)  # weak load of MPVCore
        elif address == self.snapshot_metadata:
            write(X[0], METADATA)
        elif address == self.read_uptime:
            self.set_double(0, RETURN_TIME)
        elif address == self.bridge_string:
            write(X[0], SWIFT_STRING)
        elif address == self.get_property:
            assert read(X[0]) == self.handle
            prop = self.string(read(X[1]))
            self.queries.append(prop)
            if prop == "core-idle":
                assert read(X[2]) == 3  # MPV_FORMAT_FLAG
                value, fmt = self.case.core_idle, "<i"
            else:
                assert prop == "audio-pts" and read(X[2]) == 5  # MPV_FORMAT_DOUBLE
                value, fmt = self.case.audio_pts, "<d"
            if value is not None:
                vm.mem_write(read(X[3]), struct.pack(fmt, value))
            # Expose a restore that relies on libmpv preserving caller-saved arguments.
            for register in X[1:18] + D[:8]:
                write(register, 0xDEADBEEF)
            write(X[0], 0 if value is not None else 0xFFFFFFF6)
        elif address == self.set_property:
            assert read(X[0]) == self.handle
            event = ("set", self.string(read(X[1])), self.string(read(X[2])))
            fail = event == ("set", "vid", "auto") and self.events.count(event) < self.case.auto_failures
            self.events.append(event)
            write(X[0], 0xFFFFFFF6 if fail else 0)
        elif address == self.format_timestamp:  # snprintf of the target timestamp
            number = struct.unpack("<d", vm.mem_read(read(arm.UC_ARM64_REG_SP), 8))[0]
            result = f"{number:.6f}".encode()
            vm.mem_write(read(X[0]), result + b"\0")
            write(X[0], len(result))
        elif address == self.mpv_command:
            assert read(X[0]) == self.handle
            argv = read(X[1])
            self.events.append(tuple(self.string(self.read64(argv + 8*i)) for i in range(3)))
            assert self.read64(argv + 24) == 0
            write(X[0], 0)
        else:
            return
        write(arm.UC_ARM64_REG_PC, read(X[30]))

    def restore(self, case, handle=HANDLE):
        self.events.clear()
        self.retry_releases = 0
        self.queries = []
        self.case = case
        self.handle = handle
        self.write64(CORE + 0x18, handle)
        vm = self.vm
        vm.reg_write(arm.UC_ARM64_REG_SP, STACK - 0x200)
        vm.reg_write(X[29], STACK)
        self.write64(STACK - 0xF8, PLAYER)
        self.write64(PLAYER + 0x28, PICTURE)
        vm.mem_write(PLAYER + 0x20, bytes([1, case.was_kept, case.listen]))
        vm.mem_write(PICTURE + 0x10, bytes([case.pip, 0, 0]))
        vm.mem_write(SNAPSHOT + 0x10, struct.pack("<d", case.speed))
        vm.mem_write(SNAPSHOT + 0x20, bytes([case.paused, case.buffering, case.loaded, case.ended]))

        # Resolve the effective playback rate and the foreground "needs seek" flag.
        for index, value in [(0, METADATA), (28, METADATA), (27, SNAPSHOT), (26, PLAYER)]:
            vm.reg_write(X[index], value)
        self.run(*self.playback_rate)
        self.run(*self.restore_flags)
        self.run(*self.seek_decision)
        seek = vm.reg_read(X[25]) & 1
        rate = self.get_double(10)

        # Transfer the real closure's captured arguments to its serial-queue entry.
        for index, value in enumerate([WEAK, seek, 0, 0, int(not case.listen)]):
            vm.reg_write(X[index], value)
        self.set_double(0, START_PTS)
        self.set_double(1, HOST_TIME)
        self.set_double(2, rate)
        vm.reg_write(X[30], RETURN)
        self.run(self.rebind_worker, RETURN)
        return self.events.copy(), rate

    def check_user_seek(self):
        # The separate user scrub handler materializes an array of three Swift
        # small Strings and passes it to MPVCore's ordinary command runner.
        self.vm.reg_write(X[0], SWIFT_STRING)
        self.vm.reg_write(X[19], SWIFT_STRING)
        start = self.scrub_command
        self.run(start, start + 0x10)
        target = b"51.25".ljust(15, b"\0") + b"\xe5"
        self.vm.mem_write(SWIFT_STRING + 0x30, target)  # String(seconds)
        self.run(start + 0x1c, start + 0x4c)
        assert self.vm.reg_read(X[0]) == SWIFT_STRING
        args = []
        for offset in (0x20, 0x30, 0x40):
            string = self.vm.mem_read(SWIFT_STRING + offset, 16)
            args.append(bytes(string[:string[15] & 15]).decode())
        assert args == ["seek", "51.25", "absolute+exact"], args
        branch = 0x94000000 | (((self.scrub_submit - (start + 0x4c)) // 4) & 0x03ffffff)
        assert self.vm.mem_read(start + 0x4c, 4) == struct.pack("<I", branch)


def image_bytes(path):
    if is_zipfile(path):
        with ZipFile(path) as archive:
            return archive.read("Payload/PiliNative.app/PiliNative")
    return path.read_bytes()


def check_foreground(trace, original):
    # Each row specifies whether the stock and fixed builds should seek and which
    # live state the fixed build must inspect before choosing the no-seek path.
    both = ["core-idle", "audio-pts"]
    cases = [
        ("half speed", Playback(speed=0.5), True, False, both),
        ("normal speed", Playback(), True, False, both),
        ("double speed", Playback(speed=2), True, False, both),
        ("audio clock at start", Playback(audio_pts=0.0), True, False, both),
        ("zero rate", Playback(speed=0), True, True, []),
        ("paused", Playback(paused=True), True, True, []),
        ("buffering", Playback(buffering=True), True, True, []),
        ("ended", Playback(ended=True), True, True, []),
        ("unloaded item", Playback(loaded=False), False, False, []),
        ("picture-in-picture", Playback(was_kept=True, pip=True), False, False, []),
        ("PiP started during transition", Playback(pip=True), False, False, []),
        ("stopped PiP", Playback(was_kept=True), False, False, []),
        ("listen-only", Playback(listen=True), False, False, []),
        ("engine became idle", Playback(core_idle=True), True, True, ["core-idle"]),
        ("unavailable idle state", Playback(core_idle=None), True, True, ["core-idle"]),
        ("no audio clock", Playback(audio_pts=None), True, True, both),
        ("invalid negative clock", Playback(audio_pts=-1.0), True, True, both),
        ("invalid infinite clock", Playback(audio_pts=float("inf")), True, True, both),
        ("invalid negative infinite clock", Playback(audio_pts=-float("inf")), True, True, both),
        ("invalid NaN clock", Playback(audio_pts=float("nan")), True, True, both),
        ("retry video selection", Playback(auto_failures=1), False, False, both),
        ("video retry also failed", Playback(auto_failures=2), False, False, both),
    ]
    for name, case, before, after, queries in cases:
        events, rate = trace.restore(case)
        wanted = [("set", "hwdec", "videotoolbox"), ("set", "vid", "no")]
        if not case.listen:
            wanted.append(("set", "vid", "auto"))
        if case.auto_failures:
            wanted += wanted.copy()
        expect_seek = before if original else after
        if expect_seek:
            target = START_PTS + (RETURN_TIME - HOST_TIME) * rate
            wanted.append(("seek", f"{target:.6f}", "absolute+exact"))
        assert events == wanted, (name, events, wanted)
        assert trace.retry_releases == int(case.auto_failures > 0), name
        assert trace.queries == ([] if original else queries), (name, trace.queries)
    trace.check_user_seek()
    print(f"{len(cases)} foreground audio scenarios and explicit user seek passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--original", action="store_true")
    args = parser.parse_args()
    check_foreground(Trace(image_bytes(args.image)), args.original)
