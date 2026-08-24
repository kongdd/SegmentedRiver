"""SAM2 annotation API: draft, accept, list, cleanup."""
import json
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BASE, CENTER, POLY, ROOT

HEADERS = {'Content-Type': 'application/json'}


def post(path, payload):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(BASE + path, data=data, headers=HEADERS, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=300) as res:
            return res.status, json.loads(res.read().decode())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode())


def get_json(path):
    with urllib.request.urlopen(BASE + path, timeout=30) as res:
        return res.status, json.loads(res.read().decode())


def test_rejects_no_positive():
    status, body = post('/api/sam2', {
        'polygon': POLY, 'points': [{**CENTER, 'label': 0}], 'class_name': 'water'
    })
    assert status >= 400
    assert '同类点' in body.get('error', '')


def test_sam2_and_accept():
    status, body = post('/api/sam2', {
        'polygon': POLY, 'points': [CENTER],
        'project_name': '测试区域', 'class_name': 'water', 'use_segformer': True
    })
    assert status == 200, body
    assert body['id']
    assert body['url'].startswith('/data/annotations/drafts/')
    assert body['status'] == 'draft'
    folder = ROOT / 'data/annotations/drafts' / body['id']
    try:
        assert (folder / 'draft.json').is_file()
        assert (folder / 'overlay.png').is_file()
        saved, accept = post('/api/annotations', {
            'id': body['id'], 'project_name': '测试区域', 'class_name': 'water'
        })
        assert saved == 200, accept
        assert accept['saved'] is True
        assert (folder / 'annotation.json').is_file()
        _, projects = get_json('/api/projects')
        assert any(p['id'] == body['id'] and p['status'] == 'accepted' for p in projects)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
        index = ROOT / 'data/annotations/index.json'
        if index.is_file():
            rows = [x for x in json.loads(index.read_text()) if x.get('id') != body['id']]
            index.write_text(json.dumps(rows, ensure_ascii=False, indent=2))


def main():
    test_rejects_no_positive()
    test_sam2_and_accept()
    print('sam2 api ok')


if __name__ == '__main__':
    main()
