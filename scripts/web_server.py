"""River-width viewer with SegFormer, SAM2, and saved training annotations."""

import argparse
import json
import math
import threading
import uuid
from datetime import datetime, timezone
from io import BytesIO
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import numpy as np
import torch
from PIL import Image, ImageDraw
from sam2.build_sam import build_sam2
from sam2.sam2_image_predictor import SAM2ImagePredictor

from segment_segformer import load_segmenter, water_probability

ROOT = Path(__file__).resolve().parents[1]
TILES = ROOT / 'data/十堰_river_z21/21'
SEGMENT_OUTPUT = ROOT / 'data/web/segments'
ANNOTATIONS = ROOT / 'data/annotations'
SEGFORMER_NAME = 'peldrak/segformer-b4-ade-finetuned-coastTrain'
SAM_CONFIG = 'configs/sam2.1/sam2.1_hiera_t.yaml'
SAM_CHECKPOINT = ROOT / 'models/sam2.1_hiera_tiny.pt'
SEGFORMER = None
SAM_PREDICTOR = None
MODEL_LOCK = threading.Lock()
DATA_LOCK = threading.Lock()
TILE_LOCK = threading.Lock()


def lonlat_to_tile(lon, lat, zoom=21):
    n = 2 ** zoom
    return (int((lon + 180) / 360 * n),
            int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n))


def lonlat_to_pixel(lon, lat, zoom=21):
    n = 2 ** zoom * 256
    return ((lon + 180) / 360 * n,
            (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)


def tile_lon(x, zoom=21):
    return x / 2 ** zoom * 360 - 180


def tile_lat(y, zoom=21):
    return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / 2 ** zoom))))


def load_tile(x, y):
    path = TILES / str(x) / str(y)
    try:
        with Image.open(path) as source:
            return source.convert('RGB')
    except (OSError, ValueError):
        pass

    with TILE_LOCK:
        try:
            with Image.open(path) as source:
                return source.convert('RGB')
        except (OSError, ValueError):
            pass
        try:
            url = f'https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z=21'
            request = Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urlopen(request, timeout=15) as response:
                with Image.open(BytesIO(response.read())) as source:
                    tile = source.convert('RGB')
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_name(path.name + '.tmp')
            tile.save(temp, format='JPEG', quality=95)
            temp.replace(path)
            return tile
        except (OSError, ValueError):
            return None


def tile_mosaic(x0, y0, x1, y1):
    width, height = (x1 - x0 + 1) * 256, (y1 - y0 + 1) * 256
    if width > 2048 or height > 2048:
        raise ValueError('勾选区域过大；请缩小到 2048×2048 像元以内')
    image = Image.new('RGB', (width, height))
    valid = np.zeros((height, width), bool)
    for row, y in enumerate(range(y0, y1 + 1)):
        for col, x in enumerate(range(x0, x1 + 1)):
            tile = load_tile(x, y)
            if tile is None:
                continue
            image.paste(tile, (col * 256, row * 256))
            valid[row * 256:(row + 1) * 256, col * 256:(col + 1) * 256] = True
    if not valid.any():
        raise FileNotFoundError('缺失的 z21 瓦片自动下载失败；请检查网络')
    bounds = [[tile_lat(y1 + 1), tile_lon(x0)], [tile_lat(y0), tile_lon(x1 + 1)]]
    return image, valid, bounds


def local_xy(lon, lat, x0, y0):
    x, y = lonlat_to_pixel(lon, lat)
    return x - x0 * 256, y - y0 * 256


def region_mosaic(polygon):
    if len(polygon) < 3:
        raise ValueError('至少需要 3 个区域顶点')
    lats = [float(p[0]) for p in polygon]
    lons = [float(p[1]) for p in polygon]
    x0, y0 = lonlat_to_tile(min(lons), max(lats))
    x1, y1 = lonlat_to_tile(max(lons), min(lats))
    x0, y0, x1, y1 = x0 - 1, y0 - 1, x1 + 1, y1 + 1
    image, valid, bounds = tile_mosaic(x0, y0, x1, y1)
    polygon_xy = [local_xy(lon, lat, x0, y0) for lat, lon in polygon]
    clip = Image.new('L', image.size)
    ImageDraw.Draw(clip).polygon(polygon_xy, fill=1)
    clip = np.asarray(clip, bool) & valid
    if not clip.any():
        raise FileNotFoundError('勾选区域内没有可用影像')
    return image, clip, bounds, polygon_xy, x0, y0


def get_segformer():
    global SEGFORMER
    if SEGFORMER is None:
        SEGFORMER = load_segmenter(SEGFORMER_NAME, local_files_only=True)
    return SEGFORMER


def segment_region(payload):
    polygon = payload.get('polygon', [])
    threshold = float(payload.get('threshold', 0.5))
    if not 0 < threshold < 1:
        raise ValueError('参数超出范围')
    image, clip, bounds, _, _, _ = region_mosaic(polygon)
    with MODEL_LOCK:
        processor, model, water_ids, labels = get_segformer()
        probability = water_probability(image, processor, model, water_ids)
        mask = (probability >= threshold) & clip
    overlay = np.zeros((*mask.shape, 4), np.uint8)
    overlay[mask] = (0, 180, 255, 155)
    SEGMENT_OUTPUT.mkdir(parents=True, exist_ok=True)
    name = datetime.now().strftime('%Y%m%dT%H%M%S') + '_' + uuid.uuid4().hex[:8] + '.png'
    png = SEGMENT_OUTPUT / name
    Image.fromarray(overlay).save(png)
    return {
        'url': f'/data/web/segments/{png.name}', 'bounds': bounds,
        'water_fraction': round(float(mask.sum() / clip.sum()), 4),
        'threshold': threshold, 'labels': labels,
    }


def project_view(record):
    value = dict(record)
    overlay = ANNOTATIONS / 'drafts' / record['id'] / 'overlay.png'
    value['url'] = f'/data/annotations/drafts/{record["id"]}/overlay.png' \
        if overlay.is_file() else None
    value['project_name'] = value.get('project_name') or f'{value.get("class_name", "区域")} {record["id"][-8:]}'
    return value


def list_projects():
    projects = []
    for folder in (ANNOTATIONS / 'drafts').glob('*'):
        path = folder / 'annotation.json'
        if not path.is_file():
            path = folder / 'draft.json'
        if path.is_file():
            projects.append(project_view(json.loads(path.read_text(encoding='utf-8'))))
    return sorted(projects, key=lambda x: x.get('created_at', ''))


def sam2_segment(payload):
    global SAM_PREDICTOR
    polygon = payload.get('polygon', [])
    points = payload.get('points', [])
    if len(polygon) < 3 or not any(int(p.get('label', 1)) == 1 for p in points):
        raise ValueError('至少需要 3 个区域顶点和 1 个同类点')
    image, clip, bounds, polygon_xy, x0, y0 = region_mosaic(polygon)
    prompt_xy = np.asarray([local_xy(float(p['lng']), float(p['lat']), x0, y0)
                            for p in points], np.float32)
    prompt_labels = np.asarray([int(p.get('label', 1)) for p in points], np.int32)
    box = np.asarray([min(x for x, _ in polygon_xy), min(y for _, y in polygon_xy),
                      max(x for x, _ in polygon_xy), max(y for _, y in polygon_xy)], np.float32)

    with MODEL_LOCK:
        if SAM_PREDICTOR is None:
            model = build_sam2(SAM_CONFIG, str(SAM_CHECKPOINT), device='cuda')
            SAM_PREDICTOR = SAM2ImagePredictor(model)
        with torch.inference_mode(), torch.autocast('cuda', dtype=torch.bfloat16):
            SAM_PREDICTOR.set_image(np.asarray(image))
            masks, scores, _ = SAM_PREDICTOR.predict(
                point_coords=prompt_xy, point_labels=prompt_labels, box=box,
                multimask_output=True)
        water_score = None
        if payload.get('use_segformer', True):
            processor, model, water_ids, _ = get_segformer()
            probability = water_probability(image, processor, model, water_ids)
            water_scores = np.asarray([
                probability[np.asarray(mask, bool) & clip].mean()
                if (np.asarray(mask, bool) & clip).any() else 0 for mask in masks])
            index = int(np.argmax(np.asarray(scores) + 0.25 * water_scores))
            water_score = float(water_scores[index])
        else:
            index = int(np.argmax(scores))
    mask = np.asarray(masks[index], bool) & clip
    annotation_id = str(payload.get('id') or '')
    if annotation_id and not annotation_id.replace('_', '').isalnum():
        raise ValueError('Project ID 无效')
    if not annotation_id:
        annotation_id = datetime.now().strftime('%Y%m%dT%H%M%S') + '_' + uuid.uuid4().hex[:8]
    folder = ANNOTATIONS / 'drafts' / annotation_id
    if payload.get('id') and not folder.is_dir():
        raise FileNotFoundError('找不到要更新的 Project')
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'annotation.json').unlink(missing_ok=True)
    index_path = ANNOTATIONS / 'index.json'
    if index_path.is_file():
        with DATA_LOCK:
            accepted = json.loads(index_path.read_text(encoding='utf-8'))
            accepted = [x for x in accepted if x['id'] != annotation_id]
            index_path.write_text(json.dumps(accepted, ensure_ascii=False, indent=2),
                                  encoding='utf-8')
    image.save(folder / 'image.png')
    Image.fromarray(mask.astype(np.uint8) * 255).save(folder / 'mask.png')
    overlay = np.zeros((*mask.shape, 4), np.uint8)
    overlay[mask] = (255, 70, 70, 155)
    Image.fromarray(overlay).save(folder / 'overlay.png')
    record = {
        'id': annotation_id, 'status': 'draft',
        'created_at': datetime.now(timezone.utc).isoformat(),
        'project_name': payload.get('project_name') or f'区域 {annotation_id[-8:]}',
        'class_name': payload.get('class_name', 'water'),
        'polygon': polygon, 'points': points, 'bounds': bounds,
        'image': f'data/annotations/drafts/{annotation_id}/image.png',
        'mask': f'data/annotations/drafts/{annotation_id}/mask.png',
        'sam2_score': round(float(scores[index]), 4),
        'segformer_water_score': None if water_score is None else round(water_score, 4),
    }
    (folder / 'draft.json').write_text(
        json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
    result = project_view(record)
    result['score'] = record['sam2_score']
    result['water_score'] = record['segformer_water_score']
    result['area_pixels'] = int(mask.sum())
    return result


def accept_annotation(payload):
    annotation_id = str(payload.get('id', ''))
    if not annotation_id.replace('_', '').isalnum():
        raise ValueError('标注 ID 无效')
    folder = ANNOTATIONS / 'drafts' / annotation_id
    draft = folder / 'draft.json'
    if not draft.is_file():
        raise FileNotFoundError('找不到待保存标注')
    with DATA_LOCK:
        record = json.loads(draft.read_text(encoding='utf-8'))
        record['status'] = 'accepted'
        record['project_name'] = str(payload.get('project_name') or
                                     record.get('project_name') or f'区域 {annotation_id[-8:]}')
        record['class_name'] = str(payload.get('class_name') or record['class_name'])
        record['accepted_at'] = datetime.now(timezone.utc).isoformat()
        (folder / 'annotation.json').write_text(
            json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
        index_path = ANNOTATIONS / 'index.json'
        index = json.loads(index_path.read_text(encoding='utf-8')) if index_path.is_file() else []
        index = [x for x in index if x['id'] != annotation_id] + [record]
        temp = index_path.with_suffix('.tmp')
        temp.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding='utf-8')
        temp.replace(index_path)
    result = project_view(record)
    result.update(saved=True, path=str(folder.relative_to(ROOT)))
    return result


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == '/api/projects':
            return self.send_json(list_projects())
        return super().do_GET()

    def do_POST(self):
        try:
            length = int(self.headers.get('Content-Length', 0))
            if length > 2_000_000:
                raise ValueError('请求过大')
            payload = json.loads(self.rfile.read(length))
            if self.path == '/api/sam2':
                result = sam2_segment(payload)
            elif self.path == '/api/segment':
                result = segment_region(payload)
            elif self.path == '/api/annotations':
                result = accept_annotation(payload)
            else:
                return self.send_json({'error': '接口不存在'}, 404)
            self.send_json(result)
        except ValueError as exc:
            self.send_json({'error': str(exc)}, 400)
        except FileNotFoundError as exc:
            self.send_json({'error': str(exc)}, 404)
        except Exception as exc:
            self.send_json({'error': str(exc)}, 500)

    def send_json(self, value, status=200):
        data = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)


def demo():
    x, y = lonlat_to_tile(110.8, 32.6)
    west, east = tile_lon(x), tile_lon(x + 1)
    north, south = tile_lat(y), tile_lat(y + 1)
    assert west <= 110.8 <= east and south <= 32.6 <= north
    px, py = local_xy(110.8, 32.6, x, y)
    assert 0 <= px < 256 and 0 <= py < 256
    print('self-check ok')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8766)
    parser.add_argument('--self-check', action='store_true')
    args = parser.parse_args()
    if args.self_check:
        return demo()
    print(f'http://localhost:{args.port}/web/', flush=True)
    ThreadingHTTPServer(('0.0.0.0', args.port), Handler).serve_forever()


if __name__ == '__main__':
    main()
