"""A logical cell still sets the size and anchor. Three ink pixels now fit along each axis."""
import numpy as np
from PIL import Image

DETAIL = 3


def display_size(image, pixel_size):
    """Scale the native artwork once, keeping hard color boundaries at fractional zooms."""
    size = tuple(length // DETAIL * pixel_size for length in image.size)
    if size == image.size:
        return image.copy()
    return image.resize(size, Image.Resampling.NEAREST)


def refine_grid(grid):
    """Reconstruct continuous diagonals in pose and glyph masks using only existing palette indices.

    Each coarse center stays fixed. Extend a matching pair of neighbors into its shared corner
    unless the opposite edges agree. Flat areas, thin lines and isolated pixels keep their color.
    """
    padded = np.pad(grid, 1, mode="edge")
    up, down = padded[:-2, 1:-1], padded[2:, 1:-1]
    left, right = padded[1:-1, :-2], padded[1:-1, 2:]
    junction = (up != down) & (left != right)
    result = grid.repeat(DETAIL, 0).repeat(DETAIL, 1)
    for row, vertical in ((0, up), (2, down)):
        for column, horizontal in ((0, left), (2, right)):
            match = junction & (vertical == horizontal)
            result[row::DETAIL, column::DETAIL][match] = vertical[match]
            opposite_row = padded[2-row:2-row+grid.shape[0], column:column+grid.shape[1]]
            opposite_column = padded[row:row+grid.shape[0], 2-column:2-column+grid.shape[1]]
            np.copyto(result[1::DETAIL, column::DETAIL], vertical, where=match & (grid != opposite_row))
            np.copyto(result[row::DETAIL, 1::DETAIL], horizontal, where=match & (grid != opposite_column))
    return result
