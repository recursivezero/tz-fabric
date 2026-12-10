"""Use SigLIP color prompts to refine visual neighbors for single-color images."""

import numpy as np
from PIL import Image

# Hue centers on Pillow's circular 0–255 HSV scale.
COLORS = ("red", "orange", "yellow", "green", "turquoise", "blue", "purple", "pink")
HUES = np.array([0, 21, 42, 85, 128, 170, 196, 228])
_COLOR_VECTORS: dict[tuple[type, str], np.ndarray] = {}


def dominant_color(image: Image.Image) -> int | None:
    preview = image.copy()
    preview.thumbnail((128, 128))
    pixels = np.asarray(preview.convert("HSV")).reshape(-1, 3)
    vivid = (pixels[:, 1] >= 85) & (pixels[:, 2] >= 45)
    if vivid.sum() < 0.2 * len(pixels):
        return None

    distance = np.abs(pixels[vivid, :1] - HUES)
    bins = np.minimum(distance, 256 - distance).argmin(axis=1)
    counts = np.bincount(bins, minlength=len(COLORS))
    color = int(counts.argmax())
    return color if counts[color] >= 0.65 * len(bins) else None


def _color_vectors(table):
    model = table.embedding_functions["vector"].function
    key = (type(model), model.model_dump_json())
    if key in _COLOR_VECTORS:
        return _COLOR_VECTORS[key]

    vectors = np.asarray(
        [
            model.compute_query_embeddings(
                f"the dominant color of the fabric is {color}"
            )[0]
            for color in COLORS
        ],
        dtype=np.float32,
    )
    normalized = vectors / np.maximum(
        np.linalg.norm(vectors, axis=1, keepdims=True), 1e-8
    )
    _COLOR_VECTORS[key] = normalized
    return normalized


def rank_color_matches(table, rows, color: int):
    """Prefer the query color and drop confidently incompatible colors."""
    if not rows:
        return rows

    vectors = np.asarray([row["vector"] for row in rows], dtype=np.float32)
    vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-8)
    scores = vectors @ _color_vectors(table).T
    same_color, other_matches = [], []
    for row, score in zip(rows, scores):
        best = int(score.argmax())
        hue_gap = abs(int(HUES[best]) - int(HUES[color]))
        hue_gap = min(hue_gap, 256 - hue_gap)
        if best == color:
            same_color.append(row)
        elif hue_gap < 32 or score[best] - score[color] < 0.025:
            # Neighboring hues and ambiguous candidates retain their vector order.
            other_matches.append(row)
    return same_color + other_matches
