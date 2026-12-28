// Explorador de las fotos del teléfono (en la app de Android) y lectura de los RAW.
const ES_RAW = /\.(arw|nef|dng|cr2)$/i;
let TODO = [], ruta = [], marcadas = new Map(), fila = [], puestas = 0;

const bajar = async a => { const r = await fetch('/original/' + a.r); if (!r.ok) throw Error(); return r.blob(); };
function explorar() {
  if (!APP.permiso()) return APP.pedirPermiso();
  TODO = JSON.parse(APP.fotos()).map(([r, name, dir, seg, size]) => ({ r, name, dir: dir.split('/').filter(Boolean), lastModified: seg * 1000, size }));
  marcadas.clear(); if (!TODO.some(a => ruta.every((x, n) => a.dir[n] === x))) ruta = [];
  $('explorar').hidden = false; document.body.style.overflow = 'hidden'; dibujar();
}
window.conPermiso = si => si ? explorar() : avisar('Sin permiso no puedo mostrar tus carpetas. Podés darlo en Ajustes, Aplicaciones, Selecta.');
function cerrarExplorar() { $('explorar').hidden = true; document.body.style.overflow = ''; $('dirs').replaceChildren(); $('arch').replaceChildren(); }
function subirCarpeta() { if (ruta.length) { ruta.pop(); dibujar(); } else cerrarExplorar(); }

const mini = a => { const i = new Image(); i.alt = ''; i.loading = 'lazy'; i.onerror = () => i.style.opacity = 0; i.src = '/mini/' + a.r; return i; };
function dibujar() {
  const usadas = new Set(E.tabs.flatMap(x => x.f.map(f => f.o))), tipo = $('x-tipo').value, orden = $('x-orden').value, dentro = TODO.filter(a => ruta.every((x, n) => a.dir[n] === x));
  const va = a => tipo === 'raw' ? ES_RAW.test(a.name) : tipo === 'no' ? !usadas.has(marcaDe(a)) : true;
  $('migas').replaceChildren(...['Teléfono', ...ruta].map((x, n) => { const b = document.createElement('button'); b.textContent = (n ? '/ ' : '') + x; b.onclick = () => { ruta = ruta.slice(0, n); dibujar(); }; return b; }));
  $('migas').scrollLeft = 1e6;
  const dirs = new Map(); for (const a of dentro) if (va(a) && a.dir.length > ruta.length) { const d = a.dir[ruta.length], x = dirs.get(d) || { n: 0, a }; x.n++; if (a.lastModified > x.a.lastModified) x.a = a; dirs.set(d, x); }
  $('dirs').replaceChildren(...[...dirs].sort((a, b) => a[0].localeCompare(b[0], 'es', { numeric: true })).map(([d, x]) => { const b = document.createElement('button'), t = document.createElement('span'), n = document.createElement('b'), c = document.createElement('small');
    n.textContent = d; c.textContent = x.n + (x.n === 1 ? ' foto' : ' fotos'); t.append(n, c); b.append(mini(x.a), t); b.onclick = () => { ruta.push(d); dibujar(); }; return b; }));
  fila = dentro.filter(a => va(a) && a.dir.length === ruta.length).sort((a, b) => orden === 'n' ? a.name.localeCompare(b.name, 'es', { numeric: true }) : orden === 'v' ? a.lastModified - b.lastModified : b.lastModified - a.lastModified);
  $('arch').replaceChildren(); puestas = 0; $('lista').scrollTop = 0; tanda(usadas); $('lista').onscroll = () => tanda(usadas); contar();
}
function tanda(usadas) {
  const l = $('lista'); while (puestas < fila.length && l.scrollHeight - l.scrollTop < l.clientHeight * 2.5 + 400) {
    $('arch').append(...fila.slice(puestas, puestas += 60).map(a => { const b = document.createElement('button'); b.setAttribute('aria-label', a.name); b.setAttribute('aria-pressed', marcadas.has(a.r)); b.append(mini(a));
      const dice = usadas.has(marcaDe(a)) ? 'En tu página' : ES_RAW.test(a.name) ? 'RAW' : ''; if (dice) { const s = document.createElement('span'); s.textContent = dice; b.append(s); }
      b.onclick = () => { marcadas.has(a.r) ? marcadas.delete(a.r) : marcadas.set(a.r, a); b.setAttribute('aria-pressed', marcadas.has(a.r)); contar(); }; return b; })); }
}
function contar() { const n = marcadas.size, todas = fila.length && fila.every(a => marcadas.has(a.r)); $('x-si').disabled = !n; $('x-si').textContent = n ? 'Agregar ' + n : 'Agregar'; $('x-todas').disabled = !fila.length; $('x-todas').textContent = todas ? 'Desmarcar' : 'Marcar todas'; }
$('x-todas').onclick = () => { const todas = fila.every(a => marcadas.has(a.r)); fila.forEach(a => todas ? marcadas.delete(a.r) : marcadas.set(a.r, a)); [...$('arch').children].forEach(b => b.setAttribute('aria-pressed', !todas)); contar(); };
$('x-orden').onchange = $('x-tipo').onchange = dibujar; $('x-no').onclick = cerrarExplorar;
$('x-si').onclick = () => { const l = [...marcadas.values()]; cerrarExplorar(); sumar(l); };
$('x-otros').onclick = () => { cerrarExplorar(); $('archivos').click(); };

/* La foto JPG que la cámara guarda adentro del RAW, derecha */
async function vistaRaw(f) {
  const d = new DataView(await f.arrayBuffer()), le = d.getUint16(0) === 0x4949; if (!le && d.getUint16(0) !== 0x4d4d) throw Error();
  const u2 = p => d.getUint16(p, le), u4 = p => d.getUint32(p, le), pend = [u4(4)], vistos = new Set(), jpgs = []; let giro = 1, primero = true;
  while (pend.length && vistos.size < 30) {
    const pos = pend.shift(); if (!pos || vistos.has(pos) || pos + 2 > d.byteLength) continue; vistos.add(pos);
    const n = u2(pos), t = {}; if (pos + 6 + n * 12 > d.byteLength) continue;
    for (let i = 0; i < n; i++) { const p = pos + 2 + i * 12, tag = u2(p), tipo = u2(p + 2), c = u4(p + 4); if (![0x111, 0x112, 0x117, 0x14a, 0x201, 0x202].includes(tag) || ![3, 4, 13].includes(tipo) || c > 64) continue;
      const a = tipo === 3 ? 2 : 4, q = c * a <= 4 ? p + 8 : u4(p + 8); if (q + c * a > d.byteLength) continue; t[tag] = Array.from({ length: c }, (_, k) => tipo === 3 ? u2(q + k * a) : u4(q + k * a)); }
    if (primero) { giro = (t[0x112] || [1])[0]; primero = false; }
    for (const [a, b] of [[0x201, 0x202], [0x111, 0x117]]) if ((t[a] || []).length === 1 && (t[b] || []).length === 1) jpgs.push([t[a][0], t[b][0]]);
    pend.push(...(t[0x14a] || []), u4(pos + 2 + n * 12));
  }
  let mejor = null;
  for (const [p, largo] of jpgs.sort((a, b) => a[1] - b[1])) { if (p + 2 > d.byteLength || d.getUint16(p) !== 0xffd8) continue;
    // sin sus propios datos de giro, para no girarla dos veces
    const im = new Image(), u = URL.createObjectURL(new Blob([sinExif(new Uint8Array(d.buffer, p, Math.min(largo, d.byteLength - p)))], { type: 'image/jpeg' }));
    try { im.src = u; await im.decode(); if (!mejor || im.width > mejor.width) mejor = im; } catch (e) { } if (mejor && Math.max(mejor.width, mejor.height) >= 1600) break; }
  if (!mejor) throw Error();
  const k = Math.min(1, 1600 / Math.max(mejor.width, mejor.height)), w = Math.round(mejor.width * k), h = Math.round(mejor.height * k), c = document.createElement('canvas'), x = c.getContext('2d'), v = giro > 4; c.width = v ? h : w; c.height = v ? w : h;
  x.setTransform(...({ 2: [-1, 0, 0, 1, w, 0], 3: [-1, 0, 0, -1, w, h], 4: [1, 0, 0, -1, 0, h], 5: [0, 1, 1, 0, 0, 0], 6: [0, 1, -1, 0, h, 0], 7: [0, -1, -1, 0, h, w], 8: [0, -1, 1, 0, 0, w] }[giro] || [1, 0, 0, 1, 0, 0]));
  x.drawImage(mejor, 0, 0, w, h); return new Promise((ok, mal) => c.toBlob(b => b ? ok(b) : mal(Error()), 'image/jpeg', .95));
}
function sinExif(b) { const sale = [b.subarray(0, 2)]; let i = 2; while (b[i] === 0xff && b[i + 1] !== 0xda) { const n = (b[i + 2] << 8 | b[i + 3]) + 2; if (b[i + 1] !== 0xe1) sale.push(b.subarray(i, i + n)); i += n; } sale.push(b.subarray(i)); return new Blob(sale); }
