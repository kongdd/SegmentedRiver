# Segmented River

```python
uv install git+https://github.com/kongdd/SegmentedRiver.git
```

## Usage

```python
from gmapdl import main
# [xmin, xmax, ymin, ymax]，WGS-84 经纬度
bounds = [110.7, 111.1, 32.2, 32.5]
main(bounds, zoom=18, file_path='data/map.tif',
     style='s', server='Google')
```

```python
from gmapdl import download_line_tiles, estimate_line_download

# 第一步：估算。buffer_m 为河流缓冲距离（m）；avg_tile_kb 为单瓦片平均大小
plan = estimate_line_download(
    'data/river.shp',
    zoom=18,
    buffer_m=100,
    avg_tile_kb=30,
)

# 第二步：确认估算结果后下载，按 zoom/x/y 保存
download_line_tiles(plan, 'data/tiles', style='s', server='Google')
```

**估算结果示例：**

```bash
完整范围：1,000 tiles，约 29.3 MB
河流叠加：240 tiles，约 7.0 MB
减少：760 tiles（76.0%）
```

## 参数说明：

- `zoom`：缩放等级，范围为 0–22。
- `buffer_m`：河流缓冲距离，单位为 m；`0` 表示不缓冲。
- `avg_tile_kb`：单瓦片平均大小，仅用于无网络预估，可根据图源实测调整。
- `style`：`m` 地图、`s` 卫星、`y` 带标注卫星、`t` 地形、`p` 带标注地形、`h` 标注。
- `server`：`Google China`（默认）或 `Google`。


## Acknowledgement

Google影像下载：Modified from
<https://github.com/zhengjie9510/Google-Map-Downloader>
<!-- ![Google-Map-Downloader](https://geospatialmedia.s3.amazonaws.com/wp-content/uploads/2016/07/google-earth.jpg) -->
