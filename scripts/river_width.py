"""Wetted width along a centerline from z/x/y tiles."""

import argparse
import csv
import json
import sys
from collections import OrderedDict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gmapdl._osgeo import gdal, ogr, osr
from gmapdl.coordinates import WEB_MERCATOR_LIMIT, mercator_to_wgs, wgs_to_mercator

UTM = 32649


def _srs(epsg):
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(epsg)
    srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return srs


def _ct(src, dst):
    return osr.CoordinateTransformation(
        src if isinstance(src, osr.SpatialReference) else _srs(src),
        dst if isinstance(dst, osr.SpatialReference) else _srs(dst),
    )


def _xy(ct, x, y):
    p = ct.TransformPoint(float(x), float(y))
    return p[0], p[1]


def lonlat_to_tilepx(lon, lat, zoom):
    mx, my = wgs_to_mercator(lon, lat)
    res = WEB_MERCATOR_LIMIT * 2 / (2**zoom * 256)
    px = (mx + WEB_MERCATOR_LIMIT) / res
    py = (WEB_MERCATOR_LIMIT - my) / res
    tx, ty = int(px // 256), int(py // 256)
    return tx, ty, px - tx * 256, py - ty * 256


class Tiles:
    def __init__(self, root, zoom, max_cache=512):
        self.root = Path(root)
        self.zoom = zoom
        self.cache = OrderedDict()
        self.max_cache = max_cache
        self.bad = set()

    def _array(self, tx, ty):
        key = (tx, ty)
        if key in self.bad:
            return None
        if key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key]
        path = self.root / str(self.zoom) / str(tx) / str(ty)
        if not path.is_file():
            arr = None
        else:
            try:
                ds = gdal.Open(str(path))
                arr = ds.ReadAsArray()
                arr = arr if arr.ndim == 3 else arr[None]
            except RuntimeError:
                # 下载失败留下的空文件或错误响应只影响相邻断面。
                self.bad.add(key)
                arr = None
        self.cache[key] = arr
        if len(self.cache) > self.max_cache:
            self.cache.popitem(last=False)
        return arr

    def rgb(self, lon, lat):
        tx, ty, fx, fy = lonlat_to_tilepx(lon, lat, self.zoom)
        arr = self._array(tx, ty)
        if arr is None:
            return np.zeros(3, np.uint8)
        _, h, w = arr.shape
        c, r = int(fx), int(fy)
        if not (0 <= c < w and 0 <= r < h):
            return np.zeros(3, np.uint8)
        return arr[:, r, c]


def load_lines(path, name=None):
    ds = ogr.Open(path)
    layer = ds.GetLayer(0)
    src = layer.GetSpatialRef()
    if src is None:
        raise ValueError('line has no CRS')
    src = src.Clone()
    src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    to_utm = _ct(src, UTM)
    if name:
        layer.SetAttributeFilter(f"NAME = '{name}'")
    lines = []
    for feat in layer:
        geom = feat.GetGeometryRef()
        if geom is None or geom.IsEmpty():
            continue
        parts = ([geom.GetGeometryRef(i) for i in range(geom.GetGeometryCount())]
                 if geom.GetGeometryName() == 'MULTILINESTRING' else [geom])
        fname = feat.GetField('NAME') if feat.GetFieldIndex('NAME') >= 0 else ''
        for part in parts:
            g = part.Clone()
            g.Transform(to_utm)
            xy = np.asarray(g.GetPoints())[:, :2]
            if len(xy) >= 2:
                lines.append((feat.GetFID(), fname or '', xy))
    return lines


def densify(xy, step):
    out = [xy[0]]
    for a, b in zip(xy[:-1], xy[1:]):
        d = float(np.linalg.norm(b - a))
        if d < 1e-6:
            continue
        n = max(1, int(np.ceil(d / step)))
        for i in range(1, n + 1):
            out.append(a + (b - a) * (i / n))
    return np.asarray(out)


def stations(xy, step):
    pts = densify(xy, step)
    tang = np.gradient(pts, axis=0)
    nrm = np.linalg.norm(tang, axis=1, keepdims=True)
    nrm[nrm == 0] = 1
    tang = tang / nrm
    return pts, np.column_stack((-tang[:, 1], tang[:, 0]))


def banks(dark, i0, max_gap):
    if not dark[i0]:
        dist = np.where(dark, np.abs(np.arange(len(dark)) - i0), np.inf)
        if not np.isfinite(dist).any():
            return None
        i0 = int(np.argmin(dist))

    def walk(step):
        i, last, gap = i0, i0, 0
        while 0 <= i + step < len(dark):
            i += step
            if dark[i]:
                last, gap = i, 0
            else:
                gap += 1
                if gap > max_gap:
                    break
        return last

    return walk(-1), walk(1), i0


def chip_utm(ds, x, y, half_m, res_m):
    return gdal.Warp(
        '', ds, format='MEM', dstSRS=f'EPSG:{UTM}',
        outputBounds=[x - half_m, y - half_m, x + half_m, y + half_m],
        xRes=res_m, yRes=res_m, resampleAlg=gdal.GRA_Average,
    )


def profile_from_chip(chip, x, y, ux, uy, half_m, res_m):
    n = int(round(half_m / res_m))
    s = np.arange(-n, n + 1) * res_m
    xs, ys = x + ux * s, y + uy * s
    gt = chip.GetGeoTransform()
    inv = gdal.InvGeoTransform(gt)
    arr = chip.ReadAsArray()
    if arr.ndim == 2:
        arr = arr[None]
    _, h, w = arr.shape
    rgb = np.zeros((len(s), arr.shape[0]), np.uint8)
    for i, (xx, yy) in enumerate(zip(xs, ys)):
        c, r = gdal.ApplyGeoTransform(inv, float(xx), float(yy))
        c, r = int(round(c)), int(round(r))
        if 0 <= c < w and 0 <= r < h:
            rgb[i] = arr[:, r, c]
    return rgb, np.column_stack([xs, ys]), n


def _nodata_edge(rgb, i, step):
    j = i + step
    return j < 0 or j >= len(rgb) or rgb[j].max() == 0


def _from_profile(rgb, xy, i0, res_m, dark, gap, snap_m, max_green):
    water = (rgb.max(1) > 0) & (rgb.max(1) <= dark)
    hit = banks(water, i0, max(0, int(round(gap / res_m))))
    if hit is None:
        return None
    lo, hi, i_snap = hit
    if abs(i_snap - i0) * res_m > snap_m:
        return None
    color = rgb.astype(np.float32)
    green = (2 * color[:, 1] - color[:, 0] - color[:, 2]) / color.sum(1).clip(1)
    green = float(np.median(green[lo:hi + 1][water[lo:hi + 1]]))
    if green > max_green:
        return None
    ok = not (_nodata_edge(rgb, lo, -1) or _nodata_edge(rgb, hi, 1))
    return {'width_m': (hi - lo + 1) * res_m, 'left': xy[lo], 'right': xy[hi],
            'snap': xy[i_snap], 'green': green, 'ok': ok, 'chip': None}


def measure_tiles(tiles, to_ll, x, y, ux, uy, half_m, res_m, dark, gap, snap_m,
                  max_green):
    n = int(round(half_m / res_m))
    s = np.arange(-n, n + 1) * res_m
    xy = np.column_stack([x + ux * s, y + uy * s])
    rgb = np.zeros((len(s), 3), np.uint8)
    for i, (lon, lat, *_) in enumerate(to_ll.TransformPoints(xy.tolist())):
        rgb[i] = tiles.rgb(lon, lat)
    hit = _from_profile(rgb, xy, n, res_m, dark, gap, snap_m, max_green)
    return hit


def measure_geotiff(ds, x, y, ux, uy, half_m, res_m, dark, gap, snap_m,
                    max_green):
    chip = chip_utm(ds, x, y, half_m, res_m)
    rgb, xy, i0 = profile_from_chip(chip, x, y, ux, uy, half_m, res_m)
    hit = _from_profile(rgb, xy, i0, res_m, dark, gap, snap_m, max_green)
    if hit:
        hit['chip'] = chip
    return hit


def write_outputs(rows, csv_path, geojson_path):
    to_ll = _ct(UTM, 4326)
    fields = ['fid', 'name', 's_m', 'lon', 'lat', 'width_m', 'green', 'ok',
              'left_lon', 'left_lat', 'right_lon', 'right_lat']
    Path(csv_path).parent.mkdir(parents=True, exist_ok=True)
    with open(csv_path, 'w', newline='', encoding='utf-8-sig') as fh:
        w = csv.DictWriter(fh, fields)
        w.writeheader()
        features = []
        for row in rows:
            lon, lat = _xy(to_ll, *row['xy'])
            llon, llat = _xy(to_ll, *row['left'])
            rlon, rlat = _xy(to_ll, *row['right'])
            rec = dict(fid=row['fid'], name=row['name'], s_m=round(row['s_m'], 2),
                       lon=lon, lat=lat, width_m=round(row['width_m'], 2),
                       green=round(row['green'], 4), ok=int(row.get('ok', True)),
                       left_lon=llon, left_lat=llat, right_lon=rlon, right_lat=rlat)
            w.writerow(rec)
            features.append({
                'type': 'Feature',
                'properties': {k: rec[k] for k in
                               ('fid', 'name', 's_m', 'width_m', 'green', 'ok')},
                'geometry': {'type': 'LineString',
                             'coordinates': [[llon, llat], [rlon, rlat]]},
            })
    Path(geojson_path).write_text(
        json.dumps({'type': 'FeatureCollection', 'features': features}, ensure_ascii=False),
        encoding='utf-8')


def preview_chip(chip, x, y, left, right, path):
    arr = chip.ReadAsArray()
    img = np.transpose(arr, (1, 2, 0))
    if img.shape[2] > 3:
        img = img[:, :, :3]
    im = Image.fromarray(img)
    draw = ImageDraw.Draw(im)
    gt = chip.GetGeoTransform()
    inv = gdal.InvGeoTransform(gt)

    def px(pt):
        c, r = gdal.ApplyGeoTransform(inv, float(pt[0]), float(pt[1]))
        return c, r

    draw.line([px(left), px(right)], fill=(255, 40, 40), width=2)
    cx, cy = px((x, y))
    draw.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), fill=(255, 220, 0))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    im.save(path)


def preview(tiles, to_ll, x, y, left, right, path, pad_m=80):
    pts = np.vstack([[x, y], left, right])
    xmin, ymin = pts.min(0) - pad_m
    xmax, ymax = pts.max(0) + pad_m
    # sample a 0.5 m grid in UTM via tiles
    res = 0.5
    xs = np.arange(xmin, xmax, res)
    ys = np.arange(ymax, ymin, -res)
    img = np.zeros((len(ys), len(xs), 3), np.uint8)
    for i, yy in enumerate(ys):
        for j, xx in enumerate(xs):
            img[i, j] = tiles.rgb(*_xy(to_ll, xx, yy))
    im = Image.fromarray(img)
    draw = ImageDraw.Draw(im)

    def px(pt):
        return (pt[0] - xmin) / res, (ymax - pt[1]) / res

    draw.line([px(left), px(right)], fill=(255, 40, 40), width=2)
    cx, cy = px((x, y))
    draw.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), fill=(255, 220, 0))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    im.save(path)


def demo():
    dark = np.zeros(200, bool)
    dark[80:140] = True
    lo, hi, i0 = banks(dark, 100, 1)
    assert i0 == 100 and lo == 80 and hi == 139, (lo, hi, i0)
    assert banks(dark, 10, 1)[0] == 80
    gapped = dark.copy()
    gapped[100:103] = False
    assert banks(gapped, 90, 3)[1] == 139
    assert banks(gapped, 90, 1)[1] == 99
    xy = np.zeros((20, 2))
    forest = np.tile([30, 60, 40], (20, 1)).astype(np.uint8)
    water = np.tile([45, 50, 55], (20, 1)).astype(np.uint8)
    assert _from_profile(forest, xy, 10, 1, 80, 2, 30, 0.05) is None
    assert _from_profile(water, xy, 10, 1, 80, 2, 30, 0.05) is not None
    print('self-check ok')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('tiles', nargs='?')
    p.add_argument('line', nargs='?')
    p.add_argument('--zoom', type=int, default=21)
    p.add_argument('--name', default='')
    p.add_argument('--spacing', type=float, default=10)
    p.add_argument('--half', type=float, default=200)
    p.add_argument('--res', type=float, default=0.25)
    p.add_argument('--dark', type=int, default=80)
    p.add_argument('--max-green', type=float, default=0.05,
                   help='maximum normalized excess-green score')
    p.add_argument('--gap', type=float, default=2)
    p.add_argument('--snap', type=float, default=30)
    p.add_argument('--min-width', type=float, default=5,
                   help='discard detected widths below this value (m)')
    p.add_argument('--csv', default='data/river_width.csv')
    p.add_argument('--geojson', default='data/river_width.geojson')
    p.add_argument('--preview', default='images/river_width_preview.png')
    p.add_argument('--self-check', action='store_true')
    args = p.parse_args()
    if args.self_check:
        demo()
        return
    if not args.tiles or not args.line:
        p.error('tiles/raster and line are required')

    lines = load_lines(args.line, args.name or None)
    if not lines:
        raise SystemExit('no lines')
    src = Path(args.tiles)
    tiles = Tiles(src, args.zoom) if src.is_dir() else None
    ds = None if tiles else gdal.Open(str(src))
    to_ll = _ct(UTM, 4326)
    rows, preview_row, failed_lines = [], None, []
    for fid, name, xy in lines:
        try:
            pts, perp = stations(xy, args.spacing)
            s = 0.0
            for i, (pt, nxy) in enumerate(zip(pts, perp)):
                if i:
                    s += float(np.linalg.norm(pts[i] - pts[i - 1]))
                if tiles:
                    hit = measure_tiles(tiles, to_ll, pt[0], pt[1], nxy[0], nxy[1],
                                        args.half, args.res, args.dark, args.gap, args.snap,
                                        args.max_green)
                else:
                    hit = measure_geotiff(ds, pt[0], pt[1], nxy[0], nxy[1],
                                          args.half, args.res, args.dark, args.gap, args.snap,
                                          args.max_green)
                if hit is None or hit['width_m'] < args.min_width:
                    continue
                rec = dict(fid=fid, name=name, s_m=s, xy=pt, **hit)
                rows.append(rec)
                if hit.get('ok'):
                    preview_row = rec
                print(f'\r{name or fid}  n={len(rows)}  ok={sum(r["ok"] for r in rows)}  '
                      f'width={hit["width_m"]:.1f} m', end='', flush=True)
        except Exception as exc:
            failed_lines.append((fid, str(exc)))
            print(f'\n河段 fid={fid} 失败，已跳过：{exc}', file=sys.stderr)
        # 每处理完一个河段即保存，异常中断时也能保留已有成果。
        if rows:
            write_outputs(rows, args.csv, args.geojson)
    print()
    if not rows:
        raise SystemExit('no water hit')
    if args.preview and preview_row:
        r = preview_row
        if r.get('chip') is not None:
            preview_chip(r['chip'], r['xy'][0], r['xy'][1], r['left'], r['right'], args.preview)
        elif tiles:
            preview(tiles, to_ll, r['xy'][0], r['xy'][1], r['left'], r['right'], args.preview)
    w = np.array([r['width_m'] for r in rows if r.get('ok')])
    print(f'n={len(rows)}  ok={len(w)}  width p10/p50/p90='
          f'{np.quantile(w, [0.1, 0.5, 0.9]) if len(w) else "na"} m')
    if tiles:
        print(f'bad tiles skipped={len(tiles.bad)}')
    if failed_lines:
        print(f'failed lines skipped={len(failed_lines)}')
    print(f'wrote {args.csv}  {args.geojson}')


if __name__ == '__main__':
    main()
