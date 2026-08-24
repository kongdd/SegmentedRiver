import os
from pathlib import Path

if 'PROJ_DATA' in os.environ and not (Path(os.environ['PROJ_DATA']) / 'proj.db').is_file():
    os.environ.pop('PROJ_DATA')

from osgeo import gdal, ogr, osr

gdal.UseExceptions()
ogr.UseExceptions()
osr.UseExceptions()
