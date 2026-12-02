"""Assemble the playback and navigation sections with the selected host's bindings."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def assemble(output, row, sections, bindings, sources):
    repository = Path(__file__).resolve().parents[2]
    with TemporaryDirectory() as temporary:
        temp = Path(temporary)
        objects = []
        for source in sources:
            obj = temp / source.with_suffix(".o").name
            subprocess.run(["aarch64-linux-gnu-as", "--defsym", "LILITE_DETAIL_ROW_X25=1",
                            "-I", repository, source, "-o", obj], check=True)
            objects.append(obj)
        elf = temp / "adapters.elf"
        starts = [f"--section-start={key}={address:#x}" for key, address in sections.items()]
        symbols = [f"--defsym={key}={address:#x}" for key, address in bindings.items()]
        subprocess.run(["aarch64-linux-gnu-ld", "-e", "_LiLite150DetailRow", f"-Ttext={row:#x}",
                        *starts, *symbols, *objects, "-o", elf], check=True)
        output.parent.mkdir(parents=True, exist_ok=True)
        keep = [f"--only-section={section}" for section in (".text", *sections)]
        subprocess.run(["aarch64-linux-gnu-objcopy", "-O", "binary", *keep, elf, output], check=True)
