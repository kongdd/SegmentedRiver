/* 地图底图与图层 */
const map = L.map('map').setView([32.55, 110.78], 11);
window.map = map;
const google = L.tileLayer('https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}', {
  attribution: 'Google satellite', maxZoom: 22
}).addTo(map);
const local = L.tileLayer('../data/十堰_river_z21/{z}/{x}/{y}', {
  minZoom: 20, minNativeZoom: 21, maxNativeZoom: 21, maxZoom: 22,
  attribution: 'Local z21 tiles'
}).addTo(map);
const layerControl = L.control.layers({}, {
  'Google 卫星': google,
  '本地 z21 影像': local
}).addTo(map);
L.control.scale({imperial: false, metric: true, maxWidth: 180}).addTo(map);
const measureLayer = L.layerGroup().addTo(map);
const segmentLayer = L.layerGroup().addTo(map);
const segmentPreview = L.layerGroup().addTo(map);
const promptLayer = L.layerGroup().addTo(map);
const samLayer = L.layerGroup().addTo(map);
layerControl.addOverlay(measureLayer, '测量结果');
layerControl.addOverlay(segmentLayer, 'SegFormer 水体');
layerControl.addOverlay(promptLayer, 'SAM2 区域与提示点');
layerControl.addOverlay(samLayer, 'SAM2 分割');

function setToolStatus(text) {
  document.querySelector('#toolStatus').textContent = text;
}
function openCard(name) {
  document.querySelectorAll('details.card').forEach(card => {
    if (card.querySelector('summary').textContent.includes(name)) card.open = true;
  });
}
