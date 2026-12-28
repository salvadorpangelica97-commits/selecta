// Los mismos estilos que en la computadora: cada uno es una tabla de colores, más claridad, viñeta y grano.
let EST = null, TABLAS, ahora = null, base = null;
const LADO = 17, UNA = LADO ** 3 * 3;
async function traerEstilos() { if (EST) return; const [d, b] = await Promise.all([fetch('estilos.json').then(r => r.json()), fetch('estilos.bin').then(r => r.arrayBuffer())]); TABLAS = new Uint8Array(b); EST = d; }

function aplicar(px, w, h, e, raw) {
  const n = EST.estilos.findIndex(x => x.id === e), s = EST.estilos[n], T = TABLAS.subarray((n * 2 + (raw ? 1 : 0)) * UNA, (n * 2 + (raw ? 1 : 0) + 1) * UNA), K = (LADO - 1) / 255, D1 = 3, D2 = LADO * 3, D3 = LADO * LADO * 3;
  for (let i = 0; i < px.length; i += 4) {
    const r = px[i] * K, g = px[i + 1] * K, b = px[i + 2] * K, r0 = Math.min(LADO - 2, r | 0), g0 = Math.min(LADO - 2, g | 0), b0 = Math.min(LADO - 2, b | 0), fr = r - r0, fg = g - g0, fb = b - b0, p = r0 * D1 + g0 * D2 + b0 * D3;
    for (let c = 0; c < 3; c++) { const q = p + c, a0 = T[q] + (T[q + D1] - T[q]) * fr, a1 = T[q + D2] + (T[q + D2 + D1] - T[q + D2]) * fr, a2 = T[q + D3] + (T[q + D3 + D1] - T[q + D3]) * fr, a3 = T[q + D3 + D2] + (T[q + D3 + D2 + D1] - T[q + D3 + D2]) * fr, x = a0 + (a1 - a0) * fg, y = a2 + (a3 - a2) * fg; px[i + c] = x + (y - x) * fb; }
  }
  return s;
}
/* Foto entera con su estilo, en un canvas */
function revelar(im, lado, e, raw) {
  const k = Math.min(1, lado / Math.max(im.width, im.height)), c = document.createElement('canvas'), w = c.width = Math.max(1, Math.round(im.width * k)), h = c.height = Math.max(1, Math.round(im.height * k)), x = c.getContext('2d', { willReadFrequently: true });
  x.imageSmoothingQuality = 'high'; x.drawImage(im, 0, 0, w, h); if (!e) return c;
  const d = x.getImageData(0, 0, w, h), px = d.data, s = aplicar(px, w, h, e, raw); x.putImageData(d, 0, 0);
  if (Math.abs(s.c) >= 3) { const q = document.createElement('canvas'), z = q.getContext('2d'); q.width = Math.max(8, Math.round(w / Math.max(w, h) * 28)); q.height = Math.max(8, Math.round(h / Math.max(w, h) * 28)); z.imageSmoothingQuality = 'high'; z.drawImage(c, 0, 0, q.width, q.height);
    const y = document.createElement('canvas'), t = y.getContext('2d'); y.width = w; y.height = h; t.imageSmoothingQuality = 'high'; t.drawImage(q, 0, 0, w, h); const u = t.getImageData(0, 0, w, h).data; for (let i = 0; i < px.length; i++) if ((i & 3) < 3) px[i] = px[i] + (px[i] - u[i]) * s.c / 100; }
  if (s.v < 0) for (let j = 0, i = 0; j < h; j++) for (let a = 0; a < w; a++, i += 4) { const q = Math.min(1, Math.max(0, (Math.hypot(a / w * 2 - 1, j / h * 2 - 1) - .55) / .85)), m = 1 + s.v / 100 * .55 * q * q * (3 - 2 * q); px[i] *= m; px[i + 1] *= m; px[i + 2] *= m; }
  if (s.g >= 10) for (let i = 0; i < px.length; i += 4) { const g = (Math.random() + Math.random() + Math.random() - 1.5) * s.g * .6; px[i] += g; px[i + 1] += g; px[i + 2] += g; }
  x.putImageData(d, 0, 0); return c;
}
/* Qué estilo va con la foto: se compara con fotos ya editadas de luz y color parecidos */
function sugerir(im) {
  const c = document.createElement('canvas'), x = c.getContext('2d'); c.width = c.height = 48; x.imageSmoothingQuality = 'high'; x.drawImage(im, 0, 0, 48, 48); const p = x.getImageData(0, 0, 48, 48).data, L = [], A = [], B = [], C = [], lin = v => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4, f = v => v > .008856 ? Math.cbrt(v) : 7.787 * v + 16 / 116;
  for (let i = 0; i < p.length; i += 4) { const r = lin(p[i]), g = lin(p[i + 1]), b = lin(p[i + 2]), X = f((.4124 * r + .3576 * g + .1805 * b) / .9505), Y = f(.2126 * r + .7152 * g + .0722 * b), Z = f((.0193 * r + .1192 * g + .9505 * b) / 1.089); L.push(116 * Y - 16); A.push(500 * (X - Y)); B.push(200 * (Y - Z)); C.push(Math.hypot(A.at(-1), B.at(-1))); }
  const m = v => v.reduce((a, b) => a + b, 0) / v.length, or = v => [...v].sort((a, b) => a - b), pc = (v, q) => { const k = q / 100 * (v.length - 1), i = Math.floor(k); return v[i] + ((v[i + 1] ?? v[i]) - v[i]) * (k - i); }, S = or(L), ml = m(L);
  const F = [ml / 25, Math.sqrt(m(L.map(v => (v - ml) ** 2))) / 12, pc(S, 5) / 20, pc(S, 50) / 28, pc(S, 95) / 20, L.filter(v => v < 15).length / L.length * 3, m(A) / 12, m(B) / 14, m(C) / 14, pc(or(C), 95) / 30], pts = {};
  for (const [e, v, w] of EST.ap) pts[e] = (pts[e] || 0) + w * (Math.exp(-v.reduce((a, q, n) => a + (q - F[n]) ** 2, 0) / 4.5) + 1e-9);
  const noche = F[0] < .9, pos = e => e.mio ? pts[e.id] || 0 : -1 + (noche && e.va.includes('noche') ? .5 : 0);
  return [...EST.estilos].sort((a, b) => pos(b) - pos(a)).map(e => e.id);
}

/* Pantalla de estilos */
const cargarImg = async b => { const u = URL.createObjectURL(b), i = new Image(); i.src = u; try { await i.decode(); } finally { setTimeout(() => URL.revokeObjectURL(u), 1000); } return i; };
const lista = () => E.tabs[t].f.find(f => f.i === sel);
$('f-est').onclick = async () => {
  try { await traerEstilos(); base = await cargarImg((await foto(sel)).om); } catch (e) { return avisar('No se pudo abrir la foto.'); }
  const f = lista(); $('d-foto').close(); $('estilar').hidden = false; document.body.style.overflow = 'hidden'; ahora = f.e || ''; const chica = revelar(base, 184, '');
  $('tira').replaceChildren(...['', ...sugerir(base)].map(id => { const b = document.createElement('button'), s = EST.estilos.find(x => x.id === id), c = document.createElement('canvas'), q = revelar(chica, 184, id, f.w), n = Math.min(q.width, q.height); c.width = c.height = 184; c.getContext('2d').drawImage(q, (q.width - n) / 2, (q.height - n) / 2, n, n, 0, 0, 184, 184); b.dataset.e = id; b.append(c, s ? s.n : 'Sin estilo'); b.onclick = () => { ahora = id; probar(); }; return b; }));
  $('tira').scrollLeft = 0; probar();
};
function probar() { const s = EST.estilos.find(x => x.id === ahora); $('e-img').src = revelar(base, 900, ahora, lista().w).toDataURL('image/jpeg', .88); $('e-de').textContent = s ? s.de : 'Como salió de la cámara'; [...$('tira').children].forEach(b => b.setAttribute('aria-pressed', b.dataset.e === ahora)); }
function cerrarEstilo() { $('estilar').hidden = true; document.body.style.overflow = ''; $('tira').replaceChildren(); $('e-img').removeAttribute('src'); base = null; }
$('e-no').onclick = cerrarEstilo;
$('e-si').onclick = async () => {
  const f = lista(), b = c => new Promise((ok, mal) => c.toBlob(x => x ? ok(x.arrayBuffer()) : mal(Error()), 'image/jpeg', .86));
  try { const d = await pedir('fotos', 'readonly', s => s.get(sel)); delete d.ge; delete d.me;
    if (ahora) { const g = await cargarImg(new Blob([d.g], { type: 'image/jpeg' })); d.ge = await b(revelar(g, 1600, ahora, f.w)); d.me = await b(revelar(base, 900, ahora, f.w)); }
    await pedir('fotos', 'readwrite', s => s.put(d, sel)); } catch (e) { return avisar('No se pudo guardar el estilo. Puede que falte espacio.'); }
  for (const c of 'gm') { URL.revokeObjectURL(urls[c + sel]); delete urls[c + sel]; } f.e = ahora; cerrarEstilo(); await guardar(); pintar();
};
/* A Lightroom. Un JPG viaja en una copia con el estilo adentro y se abre ya editado. Un RAW, o desde el navegador, usa el archivo de ajustes. */
const paraFoto = x => x.replace(/ crs:(PresetType|Cluster|UUID|SupportsAmount)="[^"]*"/g, '').replace(/\s*<crs:Name>[\s\S]*?<\/crs:Name>/, '');
$('e-lr').onclick = () => {
  const s = EST.estilos.find(x => x.id === ahora), f = lista(), abre = !!(APP && APP.tieneLightroom());
  const falla = () => avisar('No se pudo abrir Lightroom.');
  if (!s && !(abre && f.r)) return avisar('Primero elegí un estilo.');
  const ir = () => {
    if (!s) { if (!APP.abrirLightroom(f.r)) falla(); return; }
    const x = abre && f.r ? APP.mandarConEstilo(f.r, 'Selecta ' + s.n + ' ' + f.r + '.jpg', paraFoto(s.x)) : 'tipo';
    if (x === 'si') return avisar('En Lightroom se abre una copia con el estilo puesto. Queda en tus fotos, carpeta Selecta. La original no cambia.');
    if (x === 'no') return falla();
    aMano(s, f, abre);
  };
  if (!abre || localStorage.lrAviso) return ir();
  $('lr-ya').onclick = () => { localStorage.lrAviso = 1; $('d-ses').close(); ir(); }; $('d-ses').showModal();
};
function aMano(s, f, abre) {
  const n = 'Selecta ' + s.n + '.xmp';
  if (APP) { if (!APP.guardarEstilo(n, s.x)) return avisar('No se pudo guardar el archivo.'); } else { const a = document.createElement('a'), u = URL.createObjectURL(new Blob([s.x], { type: 'application/octet-stream' })); a.href = u; a.download = n; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(u), 60000); }
  $('lr-p').textContent = 'El estilo se guardó en ' + (APP ? 'Descargas, carpeta Selecta.' : 'Descargas.') + (APP && !abre ? ' Lightroom no está instalado en este teléfono.' : ''); $('lr-n').textContent = n;
  $('lr-1').textContent = abre && f.r ? 'Tocá Abrir Lightroom: la foto original se agrega sola.' : 'Abrí la foto original en Lightroom.';
  $('lr-si').hidden = !abre; $('lr-si').onclick = () => { if (!APP.abrirLightroom(f.r || '')) avisar('No se pudo abrir Lightroom.'); }; $('d-lr').showModal();
}
