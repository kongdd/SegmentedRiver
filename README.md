# Segmented River

```python
uv install git+
```

## Acknowledgement

Google影像下载：Modified from
<https://github.com/zhengjie9510/Google-Map-Downloader>
![Google-Map-Downloader](https://geospatialmedia.s3.amazonaws.com/wp-content/uploads/2016/07/google-earth.jpg)

### 使用/Use
#### 1. 按空间范围下载 GeoTIFF

```python
from gmapdl import main

# [xmin, xmax, ymin, ymax]，WGS-84 经纬度
bounds = [110.7, 111.1, 32.2, 32.5]
main(bounds, zoom=18, file_path='data/map.tif',
     style='s', server='Google')
```

#### 2. 按河流范围下载瓦片

该功能分为估算和下载两个阶段。估算阶段比较河流完整外包范围与实际相交瓦片，输出瓦片减少量、减少比例和预计数据量；确认后再下载。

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

估算结果示例：

```text
完整范围：1,000 tiles，约 29.3 MB
河流叠加：240 tiles，约 7.0 MB
减少：760 tiles（76.0%）
```

参数说明：

- `zoom`：缩放等级，范围为 0–22。
- `buffer_m`：河流缓冲距离，单位为 m；`0` 表示不缓冲。
- `avg_tile_kb`：单瓦片平均大小，仅用于无网络预估，可根据图源实测调整。
- `style`：`m` 地图、`s` 卫星、`y` 带标注卫星、`t` 地形、`p` 带标注地形、`h` 标注。
- `server`：`Google China`（默认）或 `Google`。
## 问题/Issues
If you encounter the problem of Bad network link, you can change the HEADERS in the download function, and try again.
```python
def download(self,url):
        HEADERS = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_7_5) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/29.0.1547.76 Safari/537.36'}
        header = ur.Request(url,headers=HEADERS)
        err=0
        while(err<3):
            try:
                data = ur.urlopen(header).read()
            except:
                err+=1
            else:
                return data
        raise Exception("Bad network link.")
```
