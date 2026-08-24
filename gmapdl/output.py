from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from xml.sax.saxutils import escape

from ._osgeo import gdal, osr
from .coordinates import wgs_to_tile


def _grid(x1, y1, x2, y2, zoom):
    x0, y0 = wgs_to_tile(x1, y1, zoom)
    x1t, y1t = wgs_to_tile(x2, y2, zoom)
    return x0, y0, x1t - x0 + 1, y1t - y0 + 1


def _progress(complete, _message, _data):
    print(f'\rTiles stitching: {complete:.1%}', end='', flush=True)
    return 1


def _driver_prefix(path):
    magic = Path(path).read_bytes()[:4]
    if magic.startswith(b'\xff\xd8'):
        return 'JPEG'
    if magic.startswith(b'\x89PNG'):
        return 'PNG'
    raise ValueError(f'Unknown tile format: {path}')


def write_mosaic_vrt(tile_dir, zoom, tiles, geotransform, vrt_path):
    """Write a VRT that places existing ``z/x/y`` tiles on their bbox grid."""
    if not tiles:
        raise ValueError('No tiles to mosaic')
    xs = [x for x, _ in tiles]
    ys = [y for _, y in tiles]
    x0, y0 = min(xs), min(ys)
    nx, ny = max(xs) - x0 + 1, max(ys) - y0 + 1

    root = Path(tile_dir).resolve()
    sources = []
    for x, y in tiles:
        path = root / str(zoom) / str(x) / str(y)
        if not path.is_file():
            raise FileNotFoundError(path)
        sources.append((x, y, path))
    _driver_prefix(sources[0][2])

    gt = ','.join(map(repr, geotransform))
    width, height = nx * 256, ny * 256
    with Path(vrt_path).open('w', encoding='utf-8') as fh:
        fh.write(
            f'<VRTDataset rasterXSize="{width}" rasterYSize="{height}">\n'
            f'  <SRS>EPSG:4326</SRS>\n'
            f'  <GeoTransform>{gt}</GeoTransform>\n'
        )
        for band, color in ((1, 'Red'), (2, 'Green'), (3, 'Blue')):
            fh.write(
                f'  <VRTRasterBand dataType="Byte" band="{band}">\n'
                f'    <ColorInterp>{color}</ColorInterp>\n'
            )
            for x, y, path in sources:
                src = escape(str(path))
                fh.write(
                    '    <SimpleSource>\n'
                    f'      <SourceFilename relativeToVRT="0">{src}</SourceFilename>\n'
                    f'      <SourceBand>{band}</SourceBand>\n'
                    '      <SrcRect xOff="0" yOff="0" xSize="256" ySize="256"/>\n'
                    f'      <DstRect xOff="{(x - x0) * 256}" yOff="{(y - y0) * 256}" '
                    'xSize="256" ySize="256"/>\n'
                    '    </SimpleSource>\n'
                )
            fh.write('  </VRTRasterBand>\n')
        fh.write('</VRTDataset>\n')
    print(f'Wrote VRT ({len(tiles)}/{nx * ny} tiles): {vrt_path}')


def _read_tile(path):
    src = gdal.Open(str(path))
    arr = src.ReadAsArray()
    src = None
    return arr


def _materialize(tile_dir, tiles, zoom, geotransform, file_path, threads=8):
    xs = [x for x, _ in tiles]
    ys = [y for _, y in tiles]
    x0, y0 = min(xs), min(ys)
    width = (max(xs) - x0 + 1) * 256
    height = (max(ys) - y0 + 1) * 256
    root = Path(tile_dir)

    gdal.SetConfigOption('GDAL_NUM_THREADS', str(threads))
    ds = gdal.GetDriverByName('GTiff').Create(
        str(file_path), width, height, 3, gdal.GDT_Byte,
        ['TILED=YES', 'BIGTIFF=YES', 'COMPRESS=LZW', 'PREDICTOR=2',
         f'NUM_THREADS={threads}'],
    )
    ds.SetGeoTransform(geotransform)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(4326)
    ds.SetSpatialRef(srs)
    for band in range(1, 4):
        ds.GetRasterBand(band).Fill(255)

    jobs = [(x, y, root / str(zoom) / str(x) / str(y)) for x, y in tiles]
    done = 0
    with ThreadPoolExecutor(max_workers=threads) as pool:
        futs = {pool.submit(_read_tile, path): (x, y) for x, y, path in jobs}
        for fut in as_completed(futs):
            x, y = futs[fut]
            arr = fut.result()
            for band in range(3):
                ds.GetRasterBand(band + 1).WriteArray(arr[band], (x - x0) * 256, (y - y0) * 256)
            done += 1
            _progress(done / len(jobs), None, None)
    ds = None
    print('\nImage saved')


def stitch_from_tiles(tile_dir, tiles, zoom, extent, file_path, threads=8):
    """Mosaic a (possibly sparse) tile list via VRT + tiled GeoTIFF."""
    xs = [x for x, _ in tiles]
    ys = [y for _, y in tiles]
    nx = max(xs) - min(xs) + 1
    ny = max(ys) - min(ys) + 1
    geotransform = (
        extent['LT'][0],
        (extent['RB'][0] - extent['LT'][0]) / (nx * 256),
        0,
        extent['LT'][1],
        0,
        (extent['RB'][1] - extent['LT'][1]) / (ny * 256),
    )
    tile_dir = Path(tile_dir)
    write_mosaic_vrt(tile_dir, zoom, tiles, geotransform, tile_dir / 'mosaic.vrt')
    _materialize(tile_dir, tiles, zoom, geotransform, file_path, threads)


def stitch_tiles(tile_dir, x1, y1, x2, y2, zoom, extent, file_path, threads=8):
    """Build a VRT then write a full extent to GeoTIFF."""
    x0, y0, nx, ny = _grid(x1, y1, x2, y2, zoom)
    tiles = [(x0 + i, y0 + j) for j in range(ny) for i in range(nx)]
    stitch_from_tiles(tile_dir, tiles, zoom, extent, file_path, threads)


if __name__ == '__main__':
    from tempfile import TemporaryDirectory

    import numpy as np

    with TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        mem = gdal.GetDriverByName('MEM').Create('', 256, 256, 3, gdal.GDT_Byte)
        for band in range(1, 4):
            mem.GetRasterBand(band).WriteArray(np.full((256, 256), band * 10, np.uint8))
        tiles = ((0, 0), (1, 0), (0, 1))
        for x, y in tiles:
            path = tmp / '1' / str(x) / str(y)
            path.parent.mkdir(parents=True, exist_ok=True)
            gdal.Translate(str(path), mem, format='JPEG')
        mem = None
        extent = {'LT': (0.0, 0.0), 'RB': (512.0, -512.0)}
        stitch_from_tiles(tmp, tiles, 1, extent, tmp / 'out.tif', threads=2)
        ds = gdal.Open(str(tmp / 'out.tif'))
        assert ds.RasterXSize == 512 and ds.RasterYSize == 512
        assert ds.GetRasterBand(1).ReadAsArray(0, 0, 1, 1)[0, 0] == 10
        assert ds.GetRasterBand(1).ReadAsArray(256, 256, 1, 1)[0, 0] == 255
        ds = None
    print('ok')
