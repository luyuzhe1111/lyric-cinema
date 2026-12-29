"""Time-varying sand relief for tide.py --sand --carve. All arrays in plate coordinates."""
import cv2
import numpy as np
import OpenEXR
from sand import relief


def carve_layers(folder, config, final, reference, output):
    here = output / "writing"
    here.mkdir()
    xs = config["x"]
    last = np.zeros_like(final, dtype=bool)
    for b in range(1, config["hold"] + 1):
        with OpenEXR.File(str(folder / f"ink_{b:04}.exr")) as exr:
            alpha = exr.channels()["RGBA"].pixels[:,:,3].astype(np.float32)
        if (alpha.shape != final.shape or not np.isfinite(alpha).all() or
                alpha.min() < 0 or alpha.max() > 1):
            raise ValueError(f"Invalid alpha B{b}")
        marks = alpha > .38
        if (last & ~marks).any() or (marks & (final <= .38)).any():
            raise ValueError(f"Stroke retracts or moves at B{b}. Check path keys and sample seed.")
        if marks.any():
            gain, _ = relief(alpha, **config["sand"]["relief"])
        else:
            gain = np.ones_like(final)
        if b == config["hold"] and not np.array_equal(gain, reference):
            raise ValueError("Last light map must equal the static one")
        used = np.abs(gain-1) > .002
        if used[:,:xs[0]].any() or used[:,xs[-1]+1:].any():
            raise ValueError(f"Relief outside measured strip B{b}")
        encoded = np.rint(np.clip(gain/4,0,1)*65535).astype(np.uint16)
        if not cv2.imwrite(str(here / f"gain_{b:04}.png"), encoded):
            raise OSError("Failed to write animated gain")
        last = marks
        yield alpha, gain
