/* 启动 */
Promise.all([
  fetch('../data/web/results.json').then(r => r.json()),
  fetch('../data/web/river_segments.geojson').then(r => r.json()),
  fetch('/api/projects').then(r => r.json())
]).then(async ([m, lines, saved]) => {
  const proj = ensureProject(saved);
  await initQc(m, lines, {fit: false});
  applyProject(proj, saved);
  initProject(saved);
}).catch(e => document.querySelector('#stats').textContent = `加载失败：${e.message}`);
