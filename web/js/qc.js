/* 河宽质检 */
const river = document.querySelector('#river');
const stats = document.querySelector('#stats');
let manifest = [], centerlines, widths, allFeatures = [], features = [], layers = new Map();
let reviews = JSON.parse(localStorage.getItem('river-width-reviews') || '{}');

function key(p) { return `${p.name}:${p.fid}:${p.s_m}`; }
function color(p) {
  const status = reviews[key(p)];
  return status === '正确' ? '#22c55e' : status === '错误' ? '#ef4444' :
         status === '不确定' ? '#f59e0b' : Number(p.ok) ? '#00e5ff' : '#94a3b8';
}
function popup(p) {
  const k = key(p).replaceAll("'", '&#39;');
  return `<b>${p.name || '无名河段'}</b><br>FID：${p.fid}<br>沿程：${p.s_m} m<br>` +
    `河宽：<b>${p.width_m} m</b><br>超绿指数：${p.green ?? ''}<br>ok：${p.ok}` +
    `<div class="review"><button onclick="review('${k}','正确')">正确</button>` +
    `<button onclick="review('${k}','错误')">错误</button>` +
    `<button onclick="review('${k}','不确定')">不确定</button></div>`;
}
function filtered() {
  const max = Number(document.querySelector('#maxWidth').value) || Infinity;
  const onlyOk = document.querySelector('#onlyOk').checked;
  return features.filter(f => Number(f.properties.width_m) <= max && (!onlyOk || Number(f.properties.ok)));
}
function draw(fit = false) {
  if (widths) widths.remove();
  layers.clear();
  widths = L.geoJSON({type: 'FeatureCollection', features: filtered()}, {
    style: f => ({color: color(f.properties), weight: 4, opacity: .9}),
    onEachFeature: (f, layer) => {
      const k = key(f.properties); layers.set(k, layer);
      layer.bindPopup(popup(f.properties));
    }
  }).addTo(map);
  const shown = filtered(), w = shown.map(f => Number(f.properties.width_m)).sort((a,b) => a-b);
  const complete = features.filter(f => Number(f.properties.ok)).length;
  const checked = shown.filter(f => reviews[key(f.properties)]).length;
  stats.textContent = `全部候选：${features.length}\nok=1：${complete}\n当前显示：${shown.length}\n中位河宽：${w.length ? w[Math.floor(w.length / 2)] : '-'} m\n已人工检查：${checked}`;
  if (fit && widths.getBounds().isValid()) map.fitBounds(widths.getBounds(), {padding: [20, 20], maxZoom: 17});
}
function loadRiver(fit = true) {
  const name = river.value;
  features = name ? allFeatures.filter(f => f.properties.name === name) : allFeatures;
  draw(fit);
  centerlines.setStyle(f => ({
    color: name && f.properties.NAME === name ? '#fde047' : '#38bdf8',
    weight: name && f.properties.NAME === name ? 4 : 2,
    opacity: name && f.properties.NAME !== name ? .25 : .65
  }));
}
window.review = (k, status) => {
  reviews[k] = status;
  localStorage.setItem('river-width-reviews', JSON.stringify(reviews));
  const layer = layers.get(k);
  if (layer) layer.setStyle({color: color(layer.feature.properties)}).closePopup();
  draw();
};
document.querySelector('#reload').onclick = () => draw();
document.querySelector('#export').onclick = () => {
  const rows = [['river','fid','s_m','review'], ...Object.entries(reviews).map(([k,v]) => [...k.split(':'), v])];
  const csv = '\ufeff' + rows.map(r => r.map(x => `"${String(x).replaceAll('"','""')}"`).join(',')).join('\n');
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([csv], {type:'text/csv'}));
  a.download = 'river_width_review.csv'; a.click(); URL.revokeObjectURL(a.href);
};
river.onchange = loadRiver;

async function initQc(manifestData, riverLines, opts = {}) {
  manifest = manifestData;
  river.innerHTML = '<option value="">全部河流</option>' +
    manifest.map(x => `<option>${x.name}</option>`).join('');
  const results = await Promise.all(manifest.map(x => fetch(x.url).then(r => r.json())));
  allFeatures = results.flatMap(x => x.features);
  centerlines = L.geoJSON(riverLines, {
    style: {color:'#38bdf8', weight:2, opacity:.65},
    onEachFeature: (f, layer) => layer.bindPopup(
      `<b>河流 Shapefile</b><br>名称：${f.properties.NAME || '无名'}<br>` +
      `FID：${f.id ?? ''}<br>ID：${f.properties.ID ?? ''}`
    )
  }).addTo(map);
  layerControl.addOverlay(centerlines, '河流 Shapefile');
  loadRiver(opts.fit !== false);
}
