"""Link the private detail-row adapter into the supported official LiLite images."""

import hashlib
import struct


# Pin each supported official executable before extending its load commands.
LAYOUTS = {
    # executable SHA-256: (official build, row slot, end of text segment, end of GOT, detail row call)
    "b217fcb431d38175cc262a22370c38ea871ac5b792a74f51963dd0383a23ddeb":
        (75, 0x3310100, 0x3314000, 0x34CCD28, 0xEC1214),  # 1.0.50 (75)
    "faf9c7caf23c52c9d6e2ebd79ff1d44b57940b56be2de07e8d83b4668db7dd56":
        (77, 0x34B8100, 0x34BC000, 0x367DCE0, 0xF91288),  # 1.0.52 (77)
    "dbabca87931af4f6282bb5bb07d51d8115adf97c10f2dc13cfdd6f6c4e9a85f4":
        (78, 0x3568100, 0x356C000, 0x3732958, 0xFE6F78),  # 1.0.53 (78)
    "944d920c627a1f731de3ef1a9e3f5c4eca2f920d47e55a317be3d425685e6429":
        (79, 0x3594100, 0x3598000, 0x3760658, 0xFF38B0),  # 1.0.54 (79)
    "395ed93b7bd22406a6de0cbd8f0282575e1a522df20f4c0f5d2dbd537d2ff780":
        (80, 0x35d4600, 0x35d8000, 0x37a2720, 0x1012384),  # 1.0.55 (80)
}
IMPORTS = (b"_LiLite150WriteOnlineView\0", b"_LiLite150BeginCardCover\0")
NAVIGATION_IMPORTS = (b"_LiLite152WriteHomeHeader\0", b"_LiLite152BeginDockReturn\0",
                      b"_LiLite152DockAlreadyRevealed\0", b"_LiLite152OriginMotionPage\0",
                      b"_LiLite152AdaptiveCapture\0", b"_LiLite152AdaptiveLoad\0", b"_LiLite152AdaptivePoll\0",
                      b"_LiLite152AVMaster\0", b"_LiLite152WriteQualityMenu\0", b"_LiLite152ManualQuality\0",
                      b"_LiLite152MoreQuality\0")
FRAMEWORK = b"@executable_path/Frameworks/LiLiteViewers.framework/LiLiteViewers\0"


def align(value, alignment):
    return (value + alignment - 1) & -alignment


def u32(data, offset):
    return struct.unpack_from("<I", data, offset)[0]


def put32(data, offset, value):
    struct.pack_into("<I", data, offset, value)


def link_detail(original: bytes, adapter: bytes, *, player_navigation=False) -> bytes:
    layout = LAYOUTS.get(hashlib.sha256(original).hexdigest())
    if layout is None:
        raise ValueError("Expected a supported official unsigned LiLite executable")
    build, row, text_end, got, call_site = layout
    if player_navigation and build == 75:
        raise ValueError("The player navigation controls require a supported navigation layout")
    bindings = IMPORTS + NAVIGATION_IMPORTS if player_navigation else IMPORTS
    if build in (78, 79, 80):
        # Builds 78 through 80 pass an mpv playlist-entry output pointer during initial load.
        bindings = tuple(b"_LiLite153AdaptiveLoad\0" if name == b"_LiLite152AdaptiveLoad\0" else name
                         for name in bindings)
    if not adapter or len(adapter) % 4 or len(adapter) > text_end - row:
        raise ValueError("Invalid detail-row adapter size")
    if any(original[row:row + len(adapter)]) or any(original[got:got + 8 * len(bindings)]):
        raise ValueError("Unexpected contents in reserved detail-row space")

    command_count, command_bytes = struct.unpack_from("<II", original, 16)
    commands = []
    pos = 32
    for _ in range(command_count):
        size = u32(original, pos + 4)
        commands.append(bytearray(original[pos:pos + size]))
        pos += size
    segments = {bytes(c[8:24]).rstrip(b"\0"): c for c in commands if u32(c, 0) == 0x19}
    by_type = {u32(c, 0): c for c in commands}
    fixups = by_type[0x80000034]  # LC_DYLD_CHAINED_FIXUPS
    symbols = by_type[2]          # LC_SYMTAB
    dynamic = by_type[11]         # LC_DYSYMTAB

    # Append to the existing __TEXT segment without moving any mapped section.
    text = segments[b"__TEXT"]
    text_sections = u32(text, 64)
    text.extend(struct.pack("<16s16sQQ8I", b"__llviewer_row", b"__TEXT",
                            0x100000000 + row, len(adapter), row, 8, 0, 0,
                            0x80000400, 0, 0, 0))
    put32(text, 4, len(text))
    put32(text, 64, text_sections + 1)
    const = segments[b"__DATA_CONST"]
    got_header = len(const) - 80
    if const[got_header:got_header + 16].rstrip(b"\0") != b"__got":
        raise ValueError("Expected the final __DATA_CONST section to be __got")
    got_address, got_size = struct.unpack_from("<QQ", const, got_header + 32)
    if got_address + got_size != 0x100000000 + got:
        raise ValueError("Unexpected end of __got")
    struct.pack_into("<Q", const, got_header + 40, got_size + 8 * len(bindings))

    # Rebuild the chained import table in its original position at the start
    # of __LINKEDIT. Existing indices and string offsets are relative to their
    # tables, so appending entries preserves every original import.
    fx_offset, fx_size = struct.unpack_from("<II", fixups, 8)
    fx = bytearray(original[fx_offset:fx_offset + fx_size])
    version, _, imports, names, count, fmt, compressed = struct.unpack_from("<7I", fx)
    if (version, fmt, compressed) != (0, 1, 0) or imports + count * 4 != names:
        raise ValueError("Unexpected chained import layout")
    dylibs = {0xC, 0x80000018, 0x8000001F, 0x80000023, 0x20}
    ordinal = 1 + sum(u32(c, 0) in dylibs for c in commands)
    # Build 79 adds LinkPresentation to its list of system frameworks.
    if ordinal != (82 if build in (79, 80) else 81):
        raise ValueError("Unexpected framework ordinal")
    records = bytearray()
    for name in bindings:
        records.extend(struct.pack("<I", ordinal | ((len(fx) - names) << 9)))
        fx.extend(name)
    fx[names:names] = records
    fx.extend(bytes(align(len(fx), 8) - len(fx)))
    put32(fx, 12, names + len(records))
    put32(fx, 16, count + len(bindings))
    put32(fixups, 12, len(fx))
    growth = len(fx) - fx_size

    # Keep the export trie, function starts and data-in-code at the same
    # relative positions after the resized fixups block.
    for kind in (0x80000033, 0x26, 0x29):
        cmd = by_type[kind]
        put32(cmd, 8, u32(cmd, 8) + growth)
    sym_offset, sym_count, str_offset, str_size = struct.unpack_from("<4I", symbols, 8)
    ind_offset, ind_count = struct.unpack_from("<II", dynamic, 56)
    if (sym_offset + sym_count * 16 != ind_offset or
            u32(const, got_header + 68) + got_size // 8 != ind_count or
            str_offset + str_size != len(original)):
        raise ValueError("Unexpected symbol table layout")
    # Only __mh_execute_header is section-defined in this stripped binary
    # (section 1). All data symbols after our new __TEXT section are undefined.
    # Check this before keeping their original section ordinals.
    for _, kind, section, _, _ in struct.iter_unpack("<IBBHQ", original[sym_offset:ind_offset]):
        if section > text_sections:
            raise ValueError(f"Existing nlist requires a section-number change ({kind}, {section})")
    result = bytearray(original[:fx_offset])
    result.extend(fx)
    result.extend(original[fx_offset + fx_size:ind_offset])
    # N_UNDF|N_EXT, non-lazy reference, two-level framework ordinal.
    string_cursor = str_size
    for name in bindings:
        result.extend(struct.pack("<IBBHQ", string_cursor, 1, 0, ordinal << 8, 0))
        string_cursor += len(name)
    put32(symbols, 8, sym_offset + growth)
    put32(symbols, 12, sym_count + len(bindings))
    put32(dynamic, 28, u32(dynamic, 28) + len(bindings))  # nundefsym
    put32(dynamic, 56, len(result))
    put32(dynamic, 60, ind_count + len(bindings))
    result.extend(original[ind_offset:ind_offset + 4 * ind_count])
    for index in range(len(bindings)):
        result.extend(struct.pack("<I", sym_count + index))
    result.extend(bytes(align(len(result), 8) - len(result)))
    new_str_offset = len(result)
    result.extend(original[str_offset:])
    result.extend(b"".join(bindings))
    result.extend(bytes(align(len(result), 8) - len(result)))
    put32(symbols, 16, new_str_offset)
    put32(symbols, 20, len(result) - new_str_offset)
    linkedit = segments[b"__LINKEDIT"]
    file_offset, = struct.unpack_from("<Q", linkedit, 40)
    file_size = len(result) - file_offset
    struct.pack_into("<Q", linkedit, 48, file_size)
    struct.pack_into("<Q", linkedit, 32, align(file_size, 0x4000))

    # Extend the last existing DYLD_CHAINED_PTR_64_OFFSET chain.
    # The next field counts 4-byte strides; the import ordinal indexes fx.
    last, = struct.unpack_from("<Q", result, got - 8)
    if last >> 63 != 1 or (last >> 51) & 0xFFF:
        raise ValueError("Expected the final existing got bind to terminate its chain")
    struct.pack_into("<Q", result, got - 8, last | (2 << 51))
    for index in range(len(bindings)):
        next_slot = 2 if index + 1 < len(bindings) else 0
        struct.pack_into("<Q", result, got + 8 * index,
                         (1 << 63) | (next_slot << 51) | (count + index))
    dylib_size = align(24 + len(FRAMEWORK), 8)
    commands.append(struct.pack("<6I", 0xC, dylib_size, 24, 0, 0x10000, 0x10000)
                    + FRAMEWORK.ljust(dylib_size - 24, b"\0"))
    new_commands = b"".join(commands)
    if any(original[32 + command_bytes:32 + len(new_commands)]):
        raise ValueError("Insufficient Mach-O header padding")
    struct.pack_into("<II", result, 16, command_count + 1, len(new_commands))
    result[32:32 + len(new_commands)] = new_commands
    initialize_trailing = "3f5701f9" if build in (78, 79, 80) else "5f5701f9"
    if result[call_site:call_site + 4] != bytes.fromhex(initialize_trailing):
        raise ValueError("Unexpected ArchiveMetadata.trailing initialization")
    put32(result, call_site, 0x94000000 | ((row - call_site) // 4))
    result[row:row + len(adapter)] = adapter
    return bytes(result)
