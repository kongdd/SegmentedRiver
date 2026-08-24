import shutil
import subprocess
from pathlib import Path


UA = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) '
    'Chrome/88.0.4324.150 Safari/537.36'
)


def write_urls(entries, path, zoom):
    """Write an aria2c input file. ``entries`` is ``(url, x, y)``."""
    lines = []
    for url, x, y in entries:
        lines.append(url)
        lines.append(f'  out={zoom}/{x}/{y}')
    Path(path).write_text('\n'.join(lines) + '\n')


def _tile_done(dest_dir, zoom, x, y):
    path = dest_dir / str(zoom) / str(x) / str(y)
    if not path.is_file() or path.stat().st_size <= 0:
        return False
    return not path.with_name(path.name + '.aria2').exists()


def download_tiles(entries, dest_dir, zoom, jobs=16):
    """Write ``urls.txt`` then download with aria2c. Skip complete tiles."""
    if not isinstance(jobs, int) or jobs < 1:
        raise ValueError('jobs must be a positive integer')
    if shutil.which('aria2c') is None:
        raise FileNotFoundError('aria2c not found')

    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    pending = [(url, x, y) for url, x, y in entries if not _tile_done(dest_dir, zoom, x, y)]
    skipped = len(entries) - len(pending)
    print(f'skip {skipped} existing, download {len(pending)}')
    if not pending:
        return dest_dir
    urls_txt = dest_dir / 'urls.txt'
    write_urls(pending, urls_txt, zoom)
    print(f'Wrote {len(pending)} URLs: {urls_txt}')

    cmd = [
        'aria2c',
        '-i', str(urls_txt),
        '-d', str(dest_dir),
        '-j', str(jobs),
        '-x', '1',
        '-s', '1',
        '--file-allocation=none',
        '--max-tries=3',
        '--retry-wait=1',
        '--timeout=20',
        '--connect-timeout=10',
        '--auto-file-renaming=false',
        '--allow-overwrite=true',
        '--continue=true',
        f'--header=User-Agent: {UA}',
        '--summary-interval=5',
    ]
    print(f'Downloading with aria2c ({jobs} connections)')
    subprocess.run(cmd, check=True)
    print('Tiles download complete')
    return dest_dir


if __name__ == '__main__':
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        path = tmp / 'urls.txt'
        write_urls([('http://example/t', 3, 4)], path, 18)
        assert path.read_text() == 'http://example/t\n  out=18/3/4\n'
        tile = tmp / '18' / '3' / '4'
        tile.parent.mkdir(parents=True)
        assert not _tile_done(tmp, 18, 3, 4)
        tile.write_bytes(b'x')
        assert _tile_done(tmp, 18, 3, 4)
        tile.with_name('4.aria2').write_text('')
        assert not _tile_done(tmp, 18, 3, 4)
    print('ok')
