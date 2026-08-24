/* 区域与点标注 */
const annotationStatus = document.querySelector('#annotationStatus');
let drawDraft = [], regions = [], currentId = null;

function current() { return regions.find(r => r.id === currentId); }
function serverId(r) { return r && !String(r.id).startsWith('r') ? r.id : null; }
function commitRegion(points) {
  const r = {
    id: 'r' + Date.now().toString(36),
    name: `区域 ${regions.length + 1}`,
    polygon: points.map(p => [p.lat ?? p[0], p.lng ?? p[1]]),
    points: [], visible: true, open: true,
    status: '编辑中', class_name: document.querySelector('#className').value || 'water',
    resultReady: false
  };
  r.project_name = r.name;
  regions.push(r); currentId = r.id;
  return r;
}
function finishDraftRegion() {
  if (drawDraft.length < 3) return annotationStatus.textContent = '区域至少需要 3 个顶点。';
  commitRegion(drawDraft); drawDraft = [];
  annotationCursor('', '区域已完成；点将写入当前选中区域。');
}
function drawProject(project, active = false) {
  const polygon = (project.polygon || []).map(p => L.latLng(p[0], p[1]));
  const placing = annotationMode === 'polygon' || annotationMode === 'positive' || annotationMode === 'negative';
  if (polygon.length > 1) {
    const shape = (polygon.length > 2 ? L.polygon : L.polyline)(polygon, {interactive: !placing});
    shape.setStyle({color:active ? '#fde047' : '#fb923c', weight:active ? 4 : 2,
                    fillOpacity:active ? .1 : .04}).addTo(promptLayer);
    if (!placing) {
      shape.bindTooltip(project.name || project.project_name || '未命名区域');
      shape.on('click', e => { L.DomEvent.stopPropagation(e); selectRegion(project.id); });
    }
  }
  (project.points || []).forEach(p => L.circleMarker([p.lat, p.lng], {
    radius:active ? 7 : 5, color:'#fff', weight:2,
    fillColor:p.label ? '#22c55e' : '#ef4444', fillOpacity:1,
    pane:'markerPane', interactive:false
  }).addTo(promptLayer));
  if (project.url) L.imageOverlay(`${project.url}?v=${Date.now()}`, project.bounds,
                                  {opacity:active ? .72 : .45}).addTo(samLayer);
}
function regionRow(r) {
  const el = document.createElement('details');
  el.className = 'region' + (r.id === currentId ? ' active' : '');
  el.open = !!r.open;
  el.addEventListener('toggle', () => { r.open = el.open; });
  const sum = document.createElement('summary');
  const ck = document.createElement('input');
  ck.type = 'checkbox'; ck.checked = r.visible !== false;
  ck.addEventListener('click', ev => { ev.stopPropagation(); r.visible = ck.checked; renderRegions(); });
  const name = document.createElement('input');
  name.className = 'name'; name.value = r.name || r.project_name || '';
  name.addEventListener('click', ev => ev.stopPropagation());
  name.addEventListener('focus', () => {
    currentId = r.id;
    paintMap();
    document.querySelector('#pointTarget').textContent = `当前区域：${r.name}`;
    document.querySelectorAll('.region').forEach(el => el.classList.toggle('active', el.contains(name)));
  });
  name.addEventListener('change', () => {
    r.name = name.value.trim() || r.name;
    r.project_name = r.name;
  });
  const pos = (r.points || []).filter(p => Number(p.label) === 1).length;
  const meta = document.createElement('span');
  meta.className = 'badge';
  meta.textContent = `绿${pos} 红${(r.points || []).length - pos}`;
  sum.append(ck, name, meta);
  sum.addEventListener('click', ev => {
    if (ev.target === ck || ev.target === name) return;
    ev.preventDefault();
    r.open = !r.open;
    selectRegion(r.id, false);
  });
  const body = document.createElement('div');
  body.className = 'pts';
  const pts = r.points || [];
  if (!pts.length) body.textContent = '尚无提示点';
  else pts.forEach((p, i) => {
    const row = document.createElement('div');
    row.innerHTML = `<span>${p.label ? '同类' : '排除'} ${i + 1}</span><span>${Number(p.lat).toFixed(5)}, ${Number(p.lng).toFixed(5)}</span>`;
    const del = document.createElement('button');
    del.className = 'ghost'; del.textContent = '×';
    del.onclick = ev => { ev.preventDefault(); ev.stopPropagation(); r.points.splice(i, 1); r.resultReady = false; renderRegions(); };
    row.append(del); body.append(row);
  });
  el.append(sum, body);
  return el;
}
function paintMap() {
  promptLayer.clearLayers(); samLayer.clearLayers();
  regions.forEach(r => { if (r.visible !== false) drawProject(r, r.id === currentId); });
  if (drawDraft.length) drawProject({polygon: drawDraft.map(p => [p.lat, p.lng]), points: []}, true);
}
function renderRegions() {
  paintMap();
  document.querySelector('#regionList').replaceChildren(...regions.map(regionRow));
  const cur = current();
  document.querySelector('#pointTarget').textContent = cur ? `当前区域：${cur.name}` : '当前区域：未选择';
}
function selectRegion(id, fit = true) {
  const r = regions.find(x => x.id === id);
  if (!r) return;
  currentId = id;
  if (r.class_name) document.querySelector('#className').value = r.class_name;
  renderRegions();
  if (fit && r.bounds) map.fitBounds(r.bounds, {maxZoom:21});
  annotationStatus.textContent = `已选择 ${r.name}；新增点将写入此区域。`;
}
function insidePolygon(point, poly) {
  const pts = (poly || current()?.polygon || []).map(p => L.latLng(p[0], p[1]));
  let inside = false;
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
    const xi = pts[i].lng, yi = pts[i].lat, xj = pts[j].lng, yj = pts[j].lat;
    if ((yi > point.lat) !== (yj > point.lat) &&
        point.lng < (xj - xi) * (point.lat - yi) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}
function annotationCursor(mode, text) {
  setSegmentMode('', '选择工具后在影像上绘制识别范围。');
  annotationMode = mode; measuring = false;
  measureButton.textContent = '开始测距';
  map.doubleClickZoom[mode ? 'disable' : 'enable']();
  map.getContainer().style.cursor = mode ? 'crosshair' : '';
  if (mode === 'polygon') openCard('区域');
  else if (mode) openCard('点标注');
  annotationStatus.textContent = text;
  const ps = document.querySelector('#pointStatus');
  if (ps && mode !== 'polygon') ps.textContent = text;
  setToolStatus(text);
  syncToolbox();
  renderRegions();
}
document.querySelector('#drawPolygon').onclick = () => {
  drawDraft = [];
  annotationCursor('polygon', '逐点单击区域边界，至少 3 点，然后点击“完成区域”。');
};
document.querySelector('#finishPolygon').onclick = () => finishDraftRegion();
document.querySelector('#positivePoint').onclick = () =>
  annotationCursor('positive', '单击当前区域内添加绿色同类点。');
document.querySelector('#negativePoint').onclick = () =>
  annotationCursor('negative', '单击当前区域内添加红色排除点。');
document.querySelector('#clearAnnotation').onclick = () => {
  if (!currentId) return annotationStatus.textContent = '未选择区域。';
  regions = regions.filter(r => r.id !== currentId);
  currentId = regions.at(-1)?.id || null;
  renderRegions();
  annotationCursor('', currentId ? `已删除；当前区域：${current().name}` : '已删除当前区域。');
};
document.querySelector('#runSam').onclick = async () => {
  const r = current();
  if (!r || (r.polygon || []).length < 3 || !(r.points || []).some(p => p.label === 1))
    return (document.querySelector('#pointStatus').textContent = '需要选中区域，且至少 1 个同类点。');
  annotationCursor('', 'SAM2 正在分割……');
  try {
    const response = await fetch('/api/sam2', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({
      id: serverId(r), polygon: r.polygon, points: r.points,
      project_name: r.name || `区域 ${regions.length}`,
      class_name: document.querySelector('#className').value || 'water',
      use_segformer: document.querySelector('#useSegformer').checked
    })});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'SAM2 失败');
    Object.assign(r, data, {name: data.project_name || r.name, resultReady: true});
    currentId = r.id;
    renderRegions();
    const text = `SAM2=${data.score}；水体证据=${data.water_score ?? '-'}；请检查后保存。`;
    document.querySelector('#pointStatus').textContent = text; setToolStatus(text);
  } catch (error) {
    const text = `分割失败：${error.message}`;
    document.querySelector('#pointStatus').textContent = text; setToolStatus(text);
  }
};
document.querySelector('#saveAnnotation').onclick = async () => {
  const r = current();
  if (!r || !r.resultReady) return (document.querySelector('#pointStatus').textContent = '请先对当前区域运行 SAM2。');
  try {
    const response = await fetch('/api/annotations', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({
      id: r.id, project_name: r.name || '未命名区域',
      class_name: document.querySelector('#className').value || 'water'
    })});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || '保存失败');
    Object.assign(r, data, {name: data.project_name || r.name});
    renderRegions();
    const text = `已保存：${data.path}`;
    document.querySelector('#pointStatus').textContent = text; setToolStatus(text);
  } catch (error) {
    const text = `保存失败：${error.message}`;
    document.querySelector('#pointStatus').textContent = text; setToolStatus(text);
  }
};

function addPrompt(latlng, label) {
  const r = current();
  if (!r || (r.polygon || []).length < 3 || !insidePolygon(latlng, r.polygon)) {
    const text = !r ? '请先选择区域。' : '提示点必须位于当前区域内。';
    document.querySelector('#pointStatus').textContent = text; setToolStatus(text); return;
  }
  r.points.push({lat:latlng.lat, lng:latlng.lng, label});
  r.resultReady = false; r.open = true;
  const pos = r.points.filter(p => p.label === 1).length;
  const text = `${r.name}：同类点 ${pos}，排除点 ${r.points.length - pos}。`;
  document.querySelector('#pointStatus').textContent = text; setToolStatus(text);
  renderRegions();
}
// 捕获阶段处理，避免河宽/斜框等图层吞掉点击
map.getContainer().addEventListener('click', ev => {
  if (ev.target.closest('.leaflet-control, .leaflet-popup')) return;
  const latlng = map.mouseEventToLatLng(ev);
  if (annotationMode === 'polygon') {
    drawDraft.push(latlng); renderRegions();
    ev.stopPropagation(); return;
  }
  if (annotationMode === 'positive' || annotationMode === 'negative') {
    addPrompt(latlng, annotationMode === 'positive' ? 1 : 0);
    ev.stopPropagation();
  }
}, true);
function initRegions(savedProjects) {
  regions = savedProjects.map(p => ({...p, name: p.project_name, visible: true, open: false, resultReady: !!p.url}));
  renderRegions();
}
