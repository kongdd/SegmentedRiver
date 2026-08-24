"""Download only tiles that intersect the river layer."""

import time

from gmapdl import estimate_line_download
from gmapdl.download import download_tiles
from gmapdl.tiles import get_url

RIVER = '/mnt/z/ShapeFiles/十堰/十堰UrbanBasin_25w_v2019_hydl_adjust.shp'


if __name__ == '__main__':
    start_time = time.time()
    zoom = 21
    plan = estimate_line_download(RIVER, zoom)
    dest = f'data/十堰_river_z{zoom}'
    entries = [(get_url('Google', x, y, zoom, 's'), x, y) for x, y in plan['tiles']]
    download_tiles(entries, dest, zoom)
    print(f'lasted a total of {time.time() - start_time:.2f} seconds')
