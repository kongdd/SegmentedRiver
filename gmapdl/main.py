from pathlib import Path

from .coordinates import extent_from_tiles, getExtent
from .download import download_tiles
from .output import stitch_from_tiles, stitch_tiles
from .tiles import get_line_tile_stats, get_urls, get_url


def estimate_line_download(vector_path, zoom, buffer_m=0, avg_tile_kb=30):
    """Estimate download volume before downloading line-overlap tiles."""
    if avg_tile_kb <= 0:
        raise ValueError('avg_tile_kb must be positive')

    total, tiles = get_line_tile_stats(vector_path, zoom, buffer_m)
    selected = len(tiles)
    reduced = total - selected
    reduction = reduced / total * 100 if total else 0
    # ponytail: fixed mean avoids trial downloads; pass a measured value for another source/style.
    plan = {
        'zoom': zoom,
        'tiles': tiles,
        'extent_tiles': total,
        'selected_tiles': selected,
        'reduced_tiles': reduced,
        'reduction_percent': reduction,
        'extent_mb': total * avg_tile_kb / 1024,
        'estimated_mb': selected * avg_tile_kb / 1024,
    }
    print(f'完整范围：{total:,} tiles，约 {plan["extent_mb"]:.1f} MB')
    print(f'河流叠加：{selected:,} tiles，约 {plan["estimated_mb"]:.1f} MB')
    print(f'减少：{reduced:,} tiles（{reduction:.1f}%）')
    return plan


def download_line_tiles(plan, output_dir, style='s', server='Google China', jobs=16):
    """Download a plan returned by :func:`estimate_line_download`."""
    tiles = plan['tiles']
    zoom = plan['zoom']
    if not tiles:
        raise ValueError('No tiles intersect the line layer')

    entries = [(get_url(server, x, y, zoom, style), x, y) for x, y in tiles]
    download_tiles(entries, output_dir, zoom, jobs=jobs)
    xs = [x for x, _ in tiles]
    ys = [y for _, y in tiles]
    extent = extent_from_tiles(min(xs), min(ys), max(xs), max(ys), zoom, server)
    tif = Path(output_dir).with_suffix('.tif')
    stitch_from_tiles(output_dir, tiles, zoom, extent, tif)


def main(bounds, zoom, file_path, style='s', server='Google China', jobs=16):
    """Download a map extent and save it as GeoTIFF.

    ``bounds`` is ``[xmin, xmax, ymin, ymax]`` in WGS-84 coordinates.
    """
    xmin, xmax, ymin, ymax = bounds
    tile_dir = Path(file_path).with_suffix('')
    entries = get_urls(xmin, ymax, xmax, ymin, zoom, server, style)
    download_tiles(entries, tile_dir, zoom, jobs=jobs)
    stitch_tiles(
        tile_dir, xmin, ymax, xmax, ymin, zoom,
        getExtent(xmin, ymax, xmax, ymin, zoom, server), file_path,
    )
