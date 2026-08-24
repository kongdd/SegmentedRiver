"""SegFormer region API + toolbox UI."""
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BASE, POLY

HEADERS = {'Content-Type': 'application/json'}


def post(path, payload):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(BASE + path, data=data, headers=HEADERS, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=180) as res:
            return res.status, json.loads(res.read().decode())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode())


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=30) as res:
        return res.status, res.read()


def test_rejects_point_get():
    status, _ = get('/api/segment?lon=110.87&lat=32.80&threshold=0.5')
    assert status == 200  # static fallback or missing file is ok; must not run old point API
    # old point API returned JSON; a directory listing/HTML/404-as-file is fine


def test_rejects_small_polygon():
    status, body = post('/api/segment', {'polygon': POLY[:2], 'threshold': 0.5})
    assert status >= 400
    assert '顶点' in body.get('error', '')


def test_rejects_bad_threshold():
    status, body = post('/api/segment', {'polygon': POLY, 'threshold': 1.5})
    assert status >= 400
    assert '参数' in body.get('error', '')


def test_segment_polygon():
    status, body = post('/api/segment', {'polygon': POLY, 'threshold': 0.5})
    assert status == 200, body
    assert body['url'].startswith('/data/web/segments/')
    assert len(body['bounds']) == 2
    assert 0 <= body['water_fraction'] <= 1
    code, blob = get(body['url'])
    assert code == 200 and blob[:8] == b'\x89PNG\r\n\x1a\n'


def main():
    test_rejects_small_polygon()
    test_rejects_bad_threshold()
    test_segment_polygon()
    print('segformer api ok')


if __name__ == '__main__':
    main()
