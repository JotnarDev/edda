"""silence.ape and silence.dsf: no free encoder writes them, so only the headers mutagen reads, and empty sound."""
import struct
from pathlib import Path

here = Path(__file__).parent

ape = b"MAC " + struct.pack("<H", 3990) + bytes(50) + struct.pack("<IIIHHI", 73728, 44100, 1, 16, 2, 44100)
(here / "silence.ape").write_bytes(ape + bytes(256))

sound = bytes(8192)
fmt = b"fmt " + struct.pack("<QIIIIIIQII", 52, 1, 0, 2, 2, 2822400, 1, 32768, 4096, 0)
data = b"data" + struct.pack("<Q", 12 + len(sound)) + sound
dsf = b"DSD " + struct.pack("<QQQ", 28, 28 + len(fmt) + len(data), 0) + fmt + data
(here / "silence.dsf").write_bytes(dsf)
