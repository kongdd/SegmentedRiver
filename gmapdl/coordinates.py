import math
from math import atan, exp, floor, log, pi, tan


WEB_MERCATOR_LIMIT = 20037508.3427892


def wgs_to_mercator(x, y):
    """Convert WGS-84 coordinates to Web Mercator."""
    y = max(-85.0511287798, min(85.0511287798, y))
    x2 = x * 20037508.34 / 180
    y2 = log(tan((90 + y) * pi / 360)) / (pi / 180)
    return x2, y2 * 20037508.34 / 180


def mercator_to_wgs(x, y):
    """Convert Web Mercator coordinates to WGS-84."""
    x2 = x / 20037508.34 * 180
    y2 = y / 20037508.34 * 180
    y2 = 180 / pi * (2 * atan(exp(y2 * pi / 180)) - pi / 2)
    return x2, y2


def transformLat(x, y):
    ret = -100 + 2 * x + 3 * y + 0.2 * y**2 + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
    ret += (20 * math.sin(6 * x * pi) + 20 * math.sin(2 * x * pi)) * 2 / 3
    ret += (20 * math.sin(y * pi) + 40 * math.sin(y / 3 * pi)) * 2 / 3
    ret += (160 * math.sin(y / 12 * pi) + 320 * math.sin(y * pi / 30)) * 2 / 3
    return ret


def transformLon(x, y):
    ret = 300 + x + 2 * y + 0.1 * x**2 + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
    ret += (20 * math.sin(6 * x * pi) + 20 * math.sin(2 * x * pi)) * 2 / 3
    ret += (20 * math.sin(x * pi) + 40 * math.sin(x / 3 * pi)) * 2 / 3
    ret += (150 * math.sin(x / 12 * pi) + 300 * math.sin(x / 30 * pi)) * 2 / 3
    return ret


def delta(lat, lon):
    """Return the GCJ-02 offset based on the Krasovsky 1940 ellipsoid."""
    a = 6378245.0
    ee = 0.00669342162296594323
    dlat = transformLat(lon - 105, lat - 35)
    dlon = transformLon(lon - 105, lat - 35)
    radlat = lat / 180 * pi
    magic = 1 - ee * math.sin(radlat) ** 2
    sqrt_magic = math.sqrt(magic)
    dlat = dlat * 180 / ((a * (1 - ee)) / (magic * sqrt_magic) * pi)
    dlon = dlon * 180 / (a / sqrt_magic * math.cos(radlat) * pi)
    return {'lat': dlat, 'lon': dlon}


def outOfChina(lat, lon):
    return lon < 72.004 or lon > 137.8347 or lat < 0.8293 or lat > 55.8271


def gcj_to_wgs(gcjLon, gcjLat):
    if outOfChina(gcjLat, gcjLon):
        return gcjLon, gcjLat
    offset = delta(gcjLat, gcjLon)
    return gcjLon - offset['lon'], gcjLat - offset['lat']


def wgs_to_gcj(wgsLon, wgsLat):
    if outOfChina(wgsLat, wgsLon):
        return wgsLon, wgsLat
    offset = delta(wgsLat, wgsLon)
    return wgsLon + offset['lon'], wgsLat + offset['lat']


def wgs_to_tile(lon, lat, zoom):
    """Return Google-style tile coordinates for a WGS-84 point."""
    if not isinstance(lon, (int, float)) or not isinstance(lat, (int, float)):
        raise TypeError('lon and lat must be int or float')
    if not isinstance(zoom, int) or not 0 <= zoom <= 22:
        raise TypeError('zoom must be an integer between 0 and 22')

    x = (lon + 180) / 360
    lat = max(-85.0511287798, min(85.0511287798, lat))
    y = log(tan((90 + lat) * pi / 360)) / (pi / 180)
    y = 1 - (y / 180 + 1) / 2
    size = 2**zoom
    return floor(x * size), floor(y * size)


def pixls_to_mercator(bounds):
    """Return Web Mercator coordinates for a tile rectangle."""
    x1, y1 = bounds['LT']
    x2, y2 = bounds['RB']
    size = 2**bounds['z']
    left = x1 / size * WEB_MERCATOR_LIMIT * 2 - WEB_MERCATOR_LIMIT
    top = -(y1 / size * WEB_MERCATOR_LIMIT * 2) + WEB_MERCATOR_LIMIT
    right = (x2 + 1) / size * WEB_MERCATOR_LIMIT * 2 - WEB_MERCATOR_LIMIT
    bottom = -((y2 + 1) / size * WEB_MERCATOR_LIMIT * 2) + WEB_MERCATOR_LIMIT
    return {
        'LT': (left, top),
        'RB': (right, bottom),
        'LB': (left, bottom),
        'RT': (right, top),
    }


def tile_to_pixls(bounds):
    """Return pixel coordinates for a tile rectangle."""
    width = (bounds['RT'][0] - bounds['LT'][0] + 1) * 256
    height = (bounds['LB'][1] - bounds['LT'][1] + 1) * 256
    return {'LT': (0, 0), 'RT': (width, 0), 'LB': (0, -height), 'RB': (width, -height)}


def extent_from_tiles(x0, y0, x1, y1, zoom, source='Google China'):
    """Return the WGS-84 extent of a tile rectangle given tile indices."""
    frame = pixls_to_mercator({'LT': (x0, y0), 'RB': (x1, y1), 'z': zoom})
    frame = {corner: mercator_to_wgs(*point) for corner, point in frame.items()}
    if source == 'Google China':
        return {corner: gcj_to_wgs(*point) for corner, point in frame.items()}
    if source == 'Google':
        return frame
    raise ValueError('Unknown map source')


def getExtent(x1, y1, x2, y2, zoom, source='Google China'):
    """Return the WGS-84 extent of a tile rectangle."""
    pos1x, pos1y = wgs_to_tile(x1, y1, zoom)
    pos2x, pos2y = wgs_to_tile(x2, y2, zoom)
    return extent_from_tiles(pos1x, pos1y, pos2x, pos2y, zoom, source)
