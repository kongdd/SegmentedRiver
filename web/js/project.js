/* 工作空间：视图 / 设置 / 区域 */
const PROJECT_KEY = 'gmd-projects';
let projectLocked = true, projectTimer = 0;

function blankProject(name) {
  return {
    id: 'p' + Date.now().toString(36),
    name: name || '未命名项目',
    updatedAt: new Date().toISOString(),
    view: null, settings: null, layers: null, regions: null, currentId: null
  };
}

function mergeProjectRegions(local, server) {
  if (!local || !local.length) return server || [];
  const byId = Object.fromEntries((server || []).map(p => [p.id, p]));
  return local.map(r => {
    const s = byId[r.id];
    return s ? {...r, url: s.url || r.url, bounds: s.bounds || r.bounds, status: s.status || r.status} : r;
  });
}

function loadProjectStore() {
  try {
    const raw = JSON.parse(localStorage.getItem(PROJECT_KEY));
    if (raw && raw.items) return raw;
  } catch {}
  return {current: null, items: {}};
}

function persistProjectStore(store) {
  localStorage.setItem(PROJECT_KEY, JSON.stringify(store));
}

function currentProject(store) {
  store = store || loadProjectStore();
  return store.items[store.current] || null;
}

function namedMapLayers() {
  return {
    'Google 卫星': google,
    '本地 z21 影像': local,
    '测量结果': measureLayer,
    'SegFormer 水体': segmentLayer,
    'SAM2 区域与提示点': promptLayer,
    'SAM2 分割': samLayer,
    '河流 Shapefile': typeof centerlines !== 'undefined' ? centerlines : null
  };
}

function readProjectSettings() {
  return {
    river: document.querySelector('#river').value,
    maxWidth: document.querySelector('#maxWidth').value,
    onlyOk: document.querySelector('#onlyOk').checked,
    segmentThreshold: document.querySelector('#segmentThreshold').value,
    className: document.querySelector('#className').value,
    useSegformer: document.querySelector('#useSegformer').checked,
    cards: [...document.querySelectorAll('details.card')].map(c => c.open)
  };
}

function applyProjectSettings(s) {
  if (!s) return;
  const set = (sel, key, prop) => {
    if (s[key] == null) return;
    document.querySelector(sel)[prop] = s[key];
  };
  set('#river', 'river', 'value');
  set('#maxWidth', 'maxWidth', 'value');
  set('#onlyOk', 'onlyOk', 'checked');
  set('#segmentThreshold', 'segmentThreshold', 'value');
  set('#className', 'className', 'value');
  set('#useSegformer', 'useSegformer', 'checked');
  if (s.cards) document.querySelectorAll('details.card').forEach((c, i) => {
    if (s.cards[i] != null) c.open = s.cards[i];
  });
}

function readProjectLayers() {
  const out = {};
  for (const [name, layer] of Object.entries(namedMapLayers()))
    if (layer) out[name] = map.hasLayer(layer);
  return out;
}

function applyProjectLayers(state) {
  if (!state) return;
  for (const [name, layer] of Object.entries(namedMapLayers())) {
    if (!layer || state[name] == null) continue;
    if (state[name]) map.addLayer(layer);
    else map.removeLayer(layer);
  }
}

function readProjectView() {
  const c = map.getCenter();
  return {lat: c.lat, lng: c.lng, zoom: map.getZoom()};
}

function applyProjectView(v) {
  if (v) map.setView([v.lat, v.lng], v.zoom, {animate: false});
}

function snapshotProject(base) {
  const c = map.getCenter();
  return {
    ...base,
    name: document.querySelector('#projectName').value.trim() || base.name,
    updatedAt: new Date().toISOString(),
    view: {lat: c.lat, lng: c.lng, zoom: map.getZoom()},
    settings: readProjectSettings(),
    layers: readProjectLayers(),
    regions: regions.map(r => ({...r})),
    currentId
  };
}

function saveCurrentProject() {
  if (projectLocked) return;
  const store = loadProjectStore();
  const cur = currentProject(store);
  if (!cur) return;
  store.items[cur.id] = snapshotProject(cur);
  persistProjectStore(store);
  renderRecentProjects();
}

function touchProject() {
  if (projectLocked) return;
  clearTimeout(projectTimer);
  projectTimer = setTimeout(saveCurrentProject, 400);
}

function renderRecentProjects() {
  const store = loadProjectStore();
  const list = document.querySelector('#recentList');
  if (!list) return;
  const items = Object.values(store.items).sort((a, b) =>
    (b.updatedAt || '').localeCompare(a.updatedAt || ''));
  list.replaceChildren(...items.map(p => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = p.id === store.current ? 'current' : '';
    btn.textContent = p.name;
    btn.onclick = () => switchProject(p.id);
    return btn;
  }));
}

function applyProject(proj, serverRegions) {
  projectLocked = true;
  applyProjectSettings(proj.settings);
  if (typeof loadRiver === 'function' && typeof allFeatures !== 'undefined' && allFeatures.length)
    loadRiver(!proj.view);
  const mapped = mergeProjectRegions(proj.regions, serverRegions).map(p => ({
    ...p, name: p.project_name || p.name, visible: p.visible !== false,
    open: !!p.open, resultReady: !!(p.url || p.resultReady)
  }));
  regions = mapped;
  currentId = proj.currentId && regions.some(r => r.id === proj.currentId)
    ? proj.currentId : (regions[0]?.id || null);
  renderRegions();
  applyProjectView(proj.view);
  applyProjectLayers(proj.layers);
  document.querySelector('#projectName').value = proj.name;
  renderRecentProjects();
  setTimeout(() => { projectLocked = false; }, 80);
}

function switchProject(id) {
  const menu = document.querySelector('#projectMenu');
  if (menu) menu.open = false;
  if (id === loadProjectStore().current) return;
  saveCurrentProject();
  const store = loadProjectStore();
  if (!store.items[id]) return;
  store.current = id;
  persistProjectStore(store);
  applyProject(store.items[id], window._savedProjects || []);
}

function newProject() {
  saveCurrentProject();
  const store = loadProjectStore();
  const n = Object.keys(store.items).length + 1;
  const p = blankProject(`项目 ${n}`);
  p.view = readProjectView();
  p.settings = readProjectSettings();
  p.layers = readProjectLayers();
  p.regions = [];
  store.items[p.id] = p;
  store.current = p.id;
  persistProjectStore(store);
  applyProject(p, []);
}

function ensureProject(serverRegions) {
  const store = loadProjectStore();
  if (!store.current || !store.items[store.current]) {
    const p = blankProject('十堰河宽');
    p.regions = (serverRegions || []).map(x => ({...x}));
    store.items[p.id] = p;
    store.current = p.id;
    persistProjectStore(store);
  }
  return store.items[store.current];
}

function initProject(serverRegions) {
  window._savedProjects = serverRegions || [];
  const name = document.querySelector('#projectName');
  name.value = currentProject()?.name || '十堰河宽';
  name.addEventListener('change', () => {
    const store = loadProjectStore();
    const cur = currentProject(store);
    if (!cur) return;
    cur.name = name.value.trim() || cur.name;
    cur.updatedAt = new Date().toISOString();
    store.items[cur.id] = cur;
    persistProjectStore(store);
    renderRecentProjects();
  });
  document.querySelector('#projectNew').onclick = newProject;
  document.querySelector('.sidebar-content').addEventListener('input', touchProject);
  document.querySelector('.sidebar-content').addEventListener('change', touchProject);
  document.querySelectorAll('details.card').forEach(c => c.addEventListener('toggle', touchProject));
  map.on('moveend zoomend overlayadd overlayremove', touchProject);
  const _render = renderRegions;
  renderRegions = function () { _render(); touchProject(); };
  renderRecentProjects();
  projectLocked = false;
  saveCurrentProject();
}

if (typeof document === 'undefined') {
  const merged = mergeProjectRegions([{id: '1', name: 'x'}], [{id: '1', url: '/u', project_name: 'y'}]);
  console.assert(merged[0].url === '/u' && merged[0].name === 'x');
  console.assert(mergeProjectRegions(null, [{id: '2'}])[0].id === '2');
  const p = blankProject('t');
  console.assert(p.id.startsWith('p') && p.name === 't');
  console.log('project self-check ok');
}
