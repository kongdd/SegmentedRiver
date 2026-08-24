# downloader 1.2

各模块职责：

- `coordinates.py`：坐标与瓦片坐标转换
- `tiles.py`：瓦片 URL 与矢量相交筛选
- `download.py`：生成 `urls.txt`，调用 aria2c 下载
- `output.py`：写 mosaic.vrt，gdal.Translate 拼接为 GeoTIFF
- `main.py`：下载流程入口

```python
from gmapdl import main

main([110.7, 111.1, 32.2, 32.5], 18, 'data/map.tif', server='Google')
```

河流叠加下载分两步：

```python
from gmapdl import download_line_tiles, estimate_line_download

# 1. 估算完整范围与河流叠加后的瓦片数、数据量
plan = estimate_line_download('data/river.shp', 18, buffer_m=100,
                              avg_tile_kb=30)

# 2. 确认后下载并拼接（空洞为白）
download_line_tiles(plan, 'data/tiles', server='Google')
```

也可直接运行：

```bash
python -m gmapdl
```
