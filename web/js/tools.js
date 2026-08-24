/* 测距 / SegFormer / 工具箱 */
const measureButton = document.querySelector('#measure');
const measureValue = document.querySelector('#measureValue');
const segmentStatus = document.querySelector('#segmentStatus');
let measuring = false, measurePoints = [];
let annotationMode = '';
let segmentMode = '', segmentDraft = [], boxStart = null;
function distanceText(m) {
  return m < 1000 ? `${m.toFixed(m < 100 ? 1 : 0)} m` : `${(m / 1000).toFixed(2)} km`;
}
function drawMeasure() {
  measureLayer.clearLayers();
  let total = 0;
  for (let i = 1; i < measurePoints.length; i++) total += map.distance(measurePoints[i - 1], measurePoints[i]);
  if (measurePoints.length > 1) L.polyline(measurePoints, {color:'#fb7185', weight:3}).addTo(measureLayer);
  measurePoints.forEach((p, i) => {
    const point = L.circleMarker(p, {radius:5, color:'#fff', weight:2, fillColor:'#fb7185', fillOpacity:1}).addTo(measureLayer);
    if (i === measurePoints.length - 1) point.bindTooltip(distanceText(total), {permanent:true, direction:'top'}).openTooltip();
  });
  measureValue.textContent = `测距：${distanceText(total)}`;
}
function stopDrawTools() {
  measuring = false; annotationMode = '';
  measureButton.textContent = '开始测距';
}
function currentTool() {
  return segmentMode || (annotationMode === 'polygon' ? 'poly' :
    annotationMode === 'positive' ? 'pos' : annotationMode === 'negative' ? 'neg' :
    measuring ? 'line' : 'pointer');
}
function syncToolbox() {
  const tool = currentTool();
  document.querySelectorAll('#toolbox [data-tool]').forEach(btn =>
    btn.classList.toggle('active', btn.dataset.tool === tool));
}
function setSegmentMode(mode, text) {
  stopDrawTools();
  segmentMode = mode; segmentDraft = []; boxStart = null;
  segmentPreview.clearLayers();
  map.dragging[mode === 'box' ? 'disable' : 'enable']();
  map.doubleClickZoom[mode ? 'disable' : 'enable']();
  map.getContainer().style.cursor = mode ? 'crosshair' : '';
  if (mode) openCard('快速水体识别');
  segmentStatus.textContent = text;
  setToolStatus(text);
  syncToolbox();
}
function previewShape(points, closed) {
  segmentPreview.clearLayers();
  if (!points.length) return;
  points.forEach(p => L.circleMarker(p, {
    radius:4, color:'#fff', weight:1, fillColor:'#38bdf8', fillOpacity:1
  }).addTo(segmentPreview));
  if (points.length < 2) return;
  const layer = closed && points.length > 2 ? L.polygon(points) : L.polyline(points);
  layer.setStyle({color:'#38bdf8', weight:2, dashArray:'6 4', fillOpacity:.08}).addTo(segmentPreview);
}
function rotatedRect(a, b, c) {
  const pa = map.latLngToLayerPoint(a), pb = map.latLngToLayerPoint(b), pc = map.latLngToLayerPoint(c);
  const dx = pb.x - pa.x, dy = pb.y - pa.y, len2 = dx * dx + dy * dy || 1;
  const t = ((pc.x - pa.x) * dx + (pc.y - pa.y) * dy) / len2;
  const ox = pc.x - (pa.x + t * dx), oy = pc.y - (pa.y + t * dy);
  return [a, b, map.layerPointToLatLng(L.point(pb.x + ox, pb.y + oy)),
          map.layerPointToLatLng(L.point(pa.x + ox, pa.y + oy))];
}
function axisRect(a, b) {
  return [a, L.latLng(a.lat, b.lng), b, L.latLng(b.lat, a.lng)];
}
async function runSegment(points) {
  commitRegion(points);
  annotationCursor('', '区域已建立；可添加同类点，或等待水体识别。');
  setToolStatus('SegFormer 正在识别……');
  try {
    const response = await fetch('/api/segment', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({
      polygon:points.map(p => [p.lat, p.lng]),
      threshold:Number(document.querySelector('#segmentThreshold').value)
    })});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || '识别失败');
    L.imageOverlay(`${data.url}?v=${Date.now()}`, data.bounds, {opacity:.68}).addTo(segmentLayer);
    const text = `水体比例：${(data.water_fraction * 100).toFixed(1)}%；阈值：${data.threshold}`;
    segmentStatus.textContent = text; setToolStatus(text);
  } catch (error) {
    const text = `识别失败：${error.message}`;
    segmentStatus.textContent = text; setToolStatus(text);
  }
}
function startMeasure() {
  setSegmentMode('', '选择工具后在影像上绘制识别范围。');
  measuring = true;
  measureButton.textContent = '结束测距';
  map.getContainer().style.cursor = 'crosshair';
  syncToolbox();
}
function finishPolygonTool() {
  if (segmentMode === 'poly') {
    if (segmentDraft.length < 3) return segmentStatus.textContent = '多边形至少需要 3 个顶点。';
    return runSegment(segmentDraft);
  }
  if (annotationMode === 'polygon') return finishDraftRegion();
  segmentStatus.textContent = '当前没有未完成的多边形。';
}
measureButton.onclick = () => measuring ? setSegmentMode('', '选择工具后在影像上绘制识别范围。') : startMeasure();
document.querySelector('#clearMeasure').onclick = () => {
  measuring = false; measurePoints = []; measureButton.textContent = '开始测距';
  map.getContainer().style.cursor = ''; drawMeasure(); syncToolbox();
};
document.querySelector('#clearSegment').onclick = () => {
  setSegmentMode('', '选择工具后在影像上绘制识别范围。');
  segmentLayer.clearLayers();
};
syncToolbox();
document.querySelector('#toolbox').onclick = e => {
  const tool = e.target.closest('[data-tool]')?.dataset.tool;
  if (!tool) return;
  if (tool === 'box') setSegmentMode('box', '按住拖动绘制矩形，松开后识别。');
  else if (tool === 'obb') setSegmentMode('obb', '单击确定斜边起点。');
  else if (tool === 'poly') setSegmentMode('poly', '逐点单击多边形顶点，至少 3 点后点击完成。');
  else if (tool === 'line') startMeasure();
  else if (tool === 'pos') annotationCursor('positive', '单击区域内部添加绿色同类点。');
  else if (tool === 'neg') annotationCursor('negative', '单击区域内部添加红色排除点。');
  else if (tool === 'finish') finishPolygonTool();
  else if (tool === 'trash') {
    segmentDraft = []; boxStart = null; drawDraft = [];
    segmentPreview.clearLayers(); renderRegions();
    setSegmentMode('', '已清除当前绘制。');
  } else setSegmentMode('', '选择工具后在影像上绘制识别范围。');
};

map.on('mousedown', e => {
  if (segmentMode !== 'box' || e.originalEvent.button) return;
  boxStart = e.latlng;
  L.DomEvent.stop(e);
});
map.on('mousemove', e => {
  if (segmentMode === 'box' && boxStart) previewShape(axisRect(boxStart, e.latlng), true);
  else if (segmentMode === 'obb' && segmentDraft.length === 1) previewShape([segmentDraft[0], e.latlng], false);
  else if (segmentMode === 'obb' && segmentDraft.length === 2)
    previewShape(rotatedRect(segmentDraft[0], segmentDraft[1], e.latlng), true);
  else if (segmentMode === 'poly' && segmentDraft.length)
    previewShape([...segmentDraft, e.latlng], false);
});
map.on('mouseup', e => {
  if (segmentMode !== 'box' || !boxStart) return;
  const start = boxStart; boxStart = null;
  const a = map.latLngToLayerPoint(start), b = map.latLngToLayerPoint(e.latlng);
  if (Math.hypot(b.x - a.x, b.y - a.y) < 12) return;
  runSegment(axisRect(start, e.latlng));
});
map.on('click', e => {
  if (annotationMode === 'polygon' || annotationMode === 'positive' || annotationMode === 'negative') return;
  if (segmentMode === 'obb') {
    segmentDraft.push(e.latlng);
    if (segmentDraft.length === 1) {
      previewShape(segmentDraft, false);
      segmentStatus.textContent = '再单击确定斜边终点。';
    } else if (segmentDraft.length === 2) {
      previewShape(segmentDraft, false);
      segmentStatus.textContent = '移动鼠标调整宽度，再单击完成。';
    } else runSegment(rotatedRect(segmentDraft[0], segmentDraft[1], e.latlng));
    return;
  }
  if (segmentMode === 'poly') {
    segmentDraft.push(e.latlng);
    previewShape(segmentDraft, false);
    segmentStatus.textContent = `已选 ${segmentDraft.length} 点；至少 3 点后点击“完成多边形”。`;
    return;
  }
  if (measuring) { measurePoints.push(e.latlng); drawMeasure(); }
});
