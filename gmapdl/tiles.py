from math import floor
from pathlib import Path

from ._osgeo import gdal, ogr, osr
from .coordinates import WEB_MERCATOR_LIMIT, pixls_to_mercator, wgs_to_tile


MAP_URLS = {
    'Google': 'http://mts0.googleapis.com/vt?lyrs={style}&x={x}&y={y}&z={z}',
    'Google China': 'http://mt2.google.cn/vt/lyrs={style}&hl=zh-CN&gl=CN&src=app&x={x}&y={y}&z={z}',
}


def get_url(source, x, y, zoom, style):
    try:
        template = MAP_URLS[source]
    except KeyError as error:
        raise ValueError(f'Unknown map source: {source}') from error
    return template.format(x=x, y=y, z=zoom, style=style)


def get_urls(x1, y1, x2, y2, zoom, source, style):
    pos1x, pos1y = wgs_to_tile(x1, y1, zoom)
    pos2x, pos2y = wgs_to_tile(x2, y2, zoom)
    width = pos2x - pos1x + 1
    height = pos2y - pos1y + 1
    print(f'Total tiles number: {width} X {height}')
    return [
        (get_url(source, x, y, zoom, style), x, y)
        for y in range(pos1y, pos1y + height)
        for x in range(pos1x, pos1x + width)
    ]


def tile_polygon(x, y, zoom):
    bounds = pixls_to_mercator({'LT': (x, y), 'RB': (x, y), 'z': zoom})
    ring = ogr.Geometry(ogr.wkbLinearRing)
    for point in (bounds['LT'], bounds['RT'], bounds['RB'], bounds['LB'], bounds['LT']):
        ring.AddPoint_2D(*point)
    polygon = ogr.Geometry(ogr.wkbPolygon)
    polygon.AddGeometry(ring)
    return polygon


def _tile_range(envelope, zoom):
    xmin, xmax, ymin, ymax = envelope
    limit = 2**zoom
    tile_width = WEB_MERCATOR_LIMIT * 2 / limit
    x0 = max(0, floor((xmin + WEB_MERCATOR_LIMIT) / tile_width))
    x1 = min(limit - 1, floor((xmax + WEB_MERCATOR_LIMIT) / tile_width))
    y0 = max(0, floor((WEB_MERCATOR_LIMIT - ymax) / tile_width))
    y1 = min(limit - 1, floor((WEB_MERCATOR_LIMIT - ymin) / tile_width))
    return x0, x1, y0, y1


def get_line_tile_stats(vector_path, zoom, buffer_m=0):
    """Return full-extent tile count and tiles intersecting a line layer."""
    if not isinstance(zoom, int) or not 0 <= zoom <= 22:
        raise ValueError('zoom must be an integer between 0 and 22')
    if buffer_m < 0:
        raise ValueError('buffer_m must be non-negative')
    if not Path(vector_path).is_file():
        raise FileNotFoundError(vector_path)

    dataset = gdal.OpenEx(str(vector_path), gdal.OF_VECTOR)
    layer = dataset.GetLayer(0)
    source_crs = layer.GetSpatialRef()
    if source_crs is None:
        raise ValueError('The line layer has no coordinate reference system')

    source_crs = source_crs.Clone()
    source_crs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    web_mercator = osr.SpatialReference()
    web_mercator.ImportFromEPSG(3857)
    web_mercator.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    transform = osr.CoordinateTransformation(source_crs, web_mercator)

    extent = None
    tiles = set()
    for feature in layer:
        geometry = feature.GetGeometryRef()
        if geometry is None or geometry.IsEmpty():
            continue
        geometry = geometry.Clone()
        geometry.Transform(transform)
        if buffer_m:
            geometry = geometry.Buffer(buffer_m)

        envelope = geometry.GetEnvelope()
        if extent is None:
            extent = list(envelope)
        else:
            extent = [min(extent[0], envelope[0]), max(extent[1], envelope[1]),
                      min(extent[2], envelope[2]), max(extent[3], envelope[3])]
        x0, x1, y0, y1 = _tile_range(envelope, zoom)
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                if geometry.Intersects(tile_polygon(x, y, zoom)):
                    tiles.add((x, y))

    if extent is None:
        return 0, []
    x0, x1, y0, y1 = _tile_range(extent, zoom)
    total = (x1 - x0 + 1) * (y1 - y0 + 1)
    return total, sorted(tiles, key=lambda tile: (tile[1], tile[0]))


def get_line_tiles(vector_path, zoom, buffer_m=0):
    """Return tiles intersecting a vector line layer."""
    return get_line_tile_stats(vector_path, zoom, buffer_m)[1]
