// Selecta en el celular. Las fotos se guardan y se achican acá: no se mandan a ningún lado.
const $ = i => document.getElementById(i), APP = window.Telefono;
let bd, E = { nombre: '', bio: '', usuario: '', tabs: [] }, t = 0, sel = null, urls = {}, ocupado = false;
const copia = () => JSON.parse(JSON.stringify(E));

/* Guardado */
const abrir = () => new Promise((ok, mal) => { const r = indexedDB.open('selecta', 1);
  r.onupgradeneeded = () => { r.result.createObjectStore('estado'); r.result.createObjectStore('fotos'); }; r.onsuccess = () => ok(r.result); r.onerror = () => mal(r.error); });
const pedir = (tienda, modo, f) => new Promise((ok, mal) => { const x = bd.transaction(tienda, modo), r = f(x.objectStore(tienda));
  x.oncomplete = () => ok(r && r.result); x.onerror = x.onabort = () => mal(x.error); });
const guardar = () => pedir('estado', 'readwrite', s => s.put(copia(), 'e')).catch(() => avisar('No se pudo guardar. Puede que falte espacio en el celular.'));
// las fotos se guardan como bytes: Safari pierde los Blob guardados
const foto = async i => { const f = await pedir('fotos', 'readonly', s => s.get(i)), b = x => new Blob([x], { type: 'image/jpeg' }); return { g: b(f.ge || f.g), m: b(f.me || f.m), og: b(f.g), om: b(f.m) }; };
const url = async (i, c) => urls[c + i] || (urls[c + i] = URL.createObjectURL((await foto(i))[c]));

let reloj;
function avisar(x, queda) { $('aviso').textContent = x; $('aviso').hidden = !x; clearTimeout(reloj); if (x && !queda) reloj = setTimeout(() => $('aviso').hidden = true, 4500); }

/* Fotos: dos tamaños, derechas y sin los datos de ubicación de la cámara */
async function achicar(im, lado, q) {
  const k = Math.min(1, lado / Math.max(im.width, im.height)), c = document.createElement('canvas');
  c.width = Math.round(im.width * k); c.height = Math.round(im.height * k);
  const x = c.getContext('2d'); x.fillStyle = '#fff'; x.fillRect(0, 0, c.width, c.height); x.imageSmoothingQuality = 'high'; x.drawImage(im, 0, 0, c.width, c.height);
  const b = await new Promise(r => c.toBlob(r, 'image/jpeg', q)), w = c.width, h = c.height; c.width = c.height = 0;
  if (!b) throw Error(); return { b: await b.arrayBuffer(), w, h };
}
async function leer(f) {
  if (ES_RAW.test(f.name)) f = await vistaRaw(f);
  const u = URL.createObjectURL(f), im = new Image();
  try { im.src = u; await im.decode(); return [await achicar(im, 1600, .84), await achicar(im, 900, .78)]; } finally { URL.revokeObjectURL(u); }
}
async function sumar(archivos) {
  if (ocupado || !archivos.length) return; ocupado = true;
  const tab = E.tabs[t]; let mal = 0, rep = 0, n = 0, lleno = false;
  const hay = new Set(E.tabs.flatMap(x => x.f.map(f => f.o)));
  for (let a of archivos) {
    avisar('Preparando ' + ++n + ' de ' + archivos.length, true);
    const r = a.r, o = marcaDe(a), w = ES_RAW.test(a.name); if (hay.has(o)) { rep++; continue; }
    let g, m; try { if (r) a = Object.assign(await bajar(a), { name: a.name }); [g, m] = await leer(a); } catch (e) { mal++; continue; }
    const i = [...crypto.getRandomValues(new Uint8Array(8))].map(x => x.toString(16).padStart(2, '0')).join('');
    try { await pedir('fotos', 'readwrite', s => s.put({ g: g.b, m: m.b }, i)); } catch (e) { lleno = true; break; }
    tab.f.push({ i, o, p: +(g.w / g.h).toFixed(4), g: g.w, m: m.w, ...(r && { r }), ...(w && { w: 1 }) }); hay.add(o);
  }
  ocupado = false; await guardar(); await pintar();
  avisar(lleno ? 'No hay más espacio en el celular. Las anteriores quedaron guardadas.' : [mal && mal + (mal === 1 ? ' foto no se pudo leer.' : ' fotos no se pudieron leer.'), rep && rep + (rep === 1 ? ' ya estaba.' : ' ya estaban.')].filter(Boolean).join(' '));
}

/* Pantalla */
async function pintar() {
  t = Math.max(0, Math.min(t, E.tabs.length - 1)); const tab = E.tabs[t], total = E.tabs.reduce((n, x) => n + x.f.length, 0);
  $('tabs').replaceChildren(...E.tabs.map((x, n) => { const b = document.createElement('button'); b.textContent = x.n; b.setAttribute('aria-pressed', n === t); b.onclick = () => { t = n; pintar(); }; return b; }));
  $('tabs').hidden = $('acciones').hidden = !tab; $('pie').hidden = !total; $('nada').hidden = !!(tab && tab.f.length);
  $('nada-t').textContent = tab ? 'Todavía no hay fotos en ' + tab.n : 'Armá la página de tus fotos';
  $('nada-p').textContent = tab ? 'Elegí las que quieras. Las originales no se tocan.' : 'Creá una pestaña, elegí las fotos y dales el orden que quieras. No salen del celular hasta que vos publiques la página.';
  $('empezar').textContent = tab ? 'Agregar fotos' : 'Crear la primera pestaña'; $('sumar').hidden = !(tab && tab.f.length);
  const cajas = tab ? tab.f.map((f, n) => { const b = document.createElement('button'), i = new Image(); b.setAttribute('aria-label', 'Foto ' + (n + 1)); i.alt = ''; b.append(i);
    if (f.i === portada(tab)) { const s = document.createElement('span'); s.textContent = 'Portada'; b.append(s); }
    b.onclick = () => verFoto(f.i); url(f.i, 'm').then(u => i.src = u, () => {}); return b; }) : [];
  $('fotos').replaceChildren(...cajas);
}
const portada = x => x.f.some(f => f.i === x.p) ? x.p : (x.f[0] || {}).i;

function pestana(nueva) {
  $('t2').textContent = nueva ? 'Nueva pestaña' : 'Editar pestaña'; $('tab-n').value = nueva ? '' : E.tabs[t].n; $('tab-mas').hidden = nueva;
  $('izq').disabled = t === 0; $('der').disabled = t >= E.tabs.length - 1; $('tab-no').textContent = 'Quitar pestaña'; $('d-tab').returnValue = '';
  $('d-tab').onclose = async () => { const n = $('tab-n').value.trim(); if ($('d-tab').returnValue !== 'ok' || !n) return;
    if (E.tabs.some((x, k) => x.n.toLowerCase() === n.toLowerCase() && (nueva || k !== t))) return avisar('Ya hay una pestaña con ese nombre.');
    if (nueva) { E.tabs.push({ n, f: [], p: '' }); t = E.tabs.length - 1; } else E.tabs[t].n = n; await guardar(); pintar(); };
  $('d-tab').showModal();
}
async function correr(d) { const [x] = E.tabs.splice(t, 1); t += d; E.tabs.splice(t, 0, x); $('izq').disabled = t === 0; $('der').disabled = t >= E.tabs.length - 1; await guardar(); pintar(); }
$('izq').onclick = () => correr(-1); $('der').onclick = () => correr(1);
async function olvidar(ids) { await pedir('fotos', 'readwrite', s => { ids.forEach(i => s.delete(i)); }); for (const i of ids) for (const c of 'gm') { URL.revokeObjectURL(urls[c + i]); delete urls[c + i]; } }
$('tab-no').onclick = async () => { const x = E.tabs[t], n = x.f.length;
  if (n && !$('tab-no').textContent.startsWith('Sí')) { $('tab-no').textContent = 'Sí, quitarla con sus ' + n + ' fotos'; return; }
  E.tabs.splice(t, 1); $('d-tab').close(); await guardar(); await olvidar(x.f.map(f => f.i)); pintar(); };

async function verFoto(i) {
  sel = i; const x = E.tabs[t], n = x.f.findIndex(f => f.i === i);
  $('f-img').src = await url(i, 'm'); $('f-ant').disabled = $('f-pri').disabled = n === 0; $('f-sig').disabled = n === x.f.length - 1; $('f-por').disabled = portada(x) === i;
  $('f-tab').replaceChildren(...E.tabs.map((y, k) => new Option(y.n, k, false, k === t))); if (!$('d-foto').open) $('d-foto').showModal();
}
async function mover(a) { const f = E.tabs[t].f, n = f.findIndex(x => x.i === sel), [x] = f.splice(n, 1); f.splice(a === 'pri' ? 0 : n + a, 0, x); await guardar(); await pintar(); verFoto(sel); }
$('f-ant').onclick = () => mover(-1); $('f-sig').onclick = () => mover(1); $('f-pri').onclick = () => mover('pri');
$('f-por').onclick = async () => { E.tabs[t].p = sel; await guardar(); await pintar(); verFoto(sel); };
const sacar = () => { const f = E.tabs[t].f; return f.splice(f.findIndex(x => x.i === sel), 1)[0]; };
$('f-tab').onchange = async () => { const k = +$('f-tab').value; if (k === t) return; E.tabs[k].f.push(sacar()); $('d-foto').close(); await guardar(); await pintar(); avisar('La foto pasó a ' + E.tabs[k].n + '.'); };
$('f-no').onclick = async () => { sacar(); $('d-foto').close(); await guardar(); await olvidar([sel]); pintar(); };

let seguir = null;
function datos(despues) { seguir = despues; for (const c of ['nombre', 'bio', 'usuario']) $(c).value = E[c]; $('d-datos').returnValue = ''; $('d-datos').showModal(); }
$('d-datos').onclose = async () => { if ($('d-datos').returnValue !== 'ok') return; for (const c of ['nombre', 'bio', 'usuario']) E[c] = $(c).value.trim(); await guardar(); if (seguir) seguir(); };

/* La página: la misma que arma Selecta en la computadora */
const esc = x => x.replace(/[&<>"']/g, c => '&#' + c.charCodeAt(0) + ';'), js = x => JSON.stringify(x).replace(/</g, '\\u003c');
async function pagina() {
  const tabs = E.tabs.filter(x => x.f.length), r = await fetch('plantilla.html'); if (!r.ok) throw Error('No se pudo armar la página.');
  let h = (await r.text()).replaceAll('.webp', '.jpg'); if (!E.usuario) h = h.replace(/<a [^>]*instagram[^>]*>Instagram<\/a>/g, '');
  h = h.replace(/<meta property="og:image"[^>]*>\s*/, '');
  const v = { NOMBRE: esc(E.nombre), BIO: esc(E.bio || 'Fotografía'), USUARIO: esc(E.usuario), URL: '', INICIO: '0',
    FOTOS: js(tabs.flatMap((x, n) => x.f.map(f => ({ i: f.i, t: n, p: f.p, g: f.g, m: f.m })))), TRABAJOS: js(tabs.map(x => ({ n: x.n, f: portada(x) }))) };
  return h.replace(/__(NOMBRE|BIO|USUARIO|URL|INICIO|FOTOS|TRABAJOS)__/g, (_, k) => v[k]);
}
const usadas = () => E.tabs.flatMap(x => x.f.map(f => f.i));

// Para verla sin publicar: cada foto se busca en el celular en vez de en internet
let vista = [];
$('ver').onclick = () => E.nombre ? mostrar() : datos(mostrar);
async function mostrar() {
  if (ocupado) return; ocupado = true; avisar('Armando la vista previa', true);
  try {
    const mapa = {}; for (const i of usadas()) for (const c of 'gm') mapa[c + '/' + i + '.jpg'] = await url(i, c);
    const puente = '<script>{const M=' + js(mapa) + ',c=s=>s.replace(/[gm]\\/[0-9a-f]{16}\\.jpg/g,x=>M[x]||x);for(const k of ["src","srcset"]){const d=Object.getOwnPropertyDescriptor(HTMLImageElement.prototype,k);Object.defineProperty(HTMLImageElement.prototype,k,{...d,set(v){d.set.call(this,c(v))}})}'
      + 'const b=Object.getOwnPropertyDescriptor(CSSStyleDeclaration.prototype,"backgroundImage");if(b)Object.defineProperty(CSSStyleDeclaration.prototype,"backgroundImage",{...b,set(v){b.set.call(this,c(v))}});'
      + 'const p=history.pushState.bind(history);history.pushState=(a,x,u)=>{try{p(a,x,u&&u[0]==="#"?u:undefined)}catch(e){}}}<\/script>';
    const u = URL.createObjectURL(new Blob([(await pagina()).replace('<script>', () => puente + '<script>')], { type: 'text/html' })); vista.push(u);
    const f = document.createElement('iframe'); f.title = 'Cómo queda tu página'; f.src = u; $('vista').querySelector('iframe').replaceWith(f); $('vista').hidden = false; document.body.style.overflow = 'hidden'; avisar('');
  } catch (e) { avisar('No se pudo armar la vista previa.'); }
  ocupado = false;
}
function volver() { $('vista').hidden = true; document.body.style.overflow = ''; $('vista').querySelector('iframe').replaceWith(document.createElement('iframe')); vista.splice(0).forEach(u => URL.revokeObjectURL(u)); }
$('volver').onclick = volver;

/* Archivo zip, sin comprimir: las fotos ya lo están */
const TABLA = Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ n >>> 1 : n >>> 1; return n >>> 0; });
const crc = b => { let c = ~0; for (let i = 0; i < b.length; i++) c = TABLA[(c ^ b[i]) & 255] ^ c >>> 8; return ~c >>> 0; };
async function comprimir(lista) {
  const partes = [], indice = []; let pos = 0;
  for (const [nombre, dame] of lista) {
    const blob = await dame(), n = new TextEncoder().encode(nombre), c = crc(new Uint8Array(await blob.arrayBuffer()));
    const cab = central => { const v = new DataView(new ArrayBuffer(central ? 46 : 30)); let p = 0; const s = x => { v.setUint16(p, x, true); p += 2; }, l = x => { v.setUint32(p, x, true); p += 4; };
      l(central ? 0x02014b50 : 0x04034b50); if (central) s(20); s(20); s(0x800); s(0); s(0); s(0x5c21); l(c); l(blob.size); l(blob.size); s(n.length); s(0); if (central) { s(0); s(0); s(0); l(0); l(pos); } return v.buffer; };
    partes.push(cab(false), n, blob); indice.push(cab(true), n); pos += 30 + n.length + blob.size;
  }
  const largo = indice.reduce((a, x) => a + x.byteLength, 0), f = new DataView(new ArrayBuffer(22));
  f.setUint32(0, 0x06054b50, true); f.setUint16(8, lista.length, true); f.setUint16(10, lista.length, true); f.setUint32(12, largo, true); f.setUint32(16, pos, true);
  return new Blob([...partes, ...indice, f.buffer], { type: 'application/zip' });
}
const marcaDe = a => a.name + '|' + a.size + '|' + Math.floor(a.lastModified / 1000);
const base64 = b => new Promise((ok, mal) => { const r = new FileReader(); r.onload = () => ok(r.result.slice(r.result.indexOf(',') + 1)); r.onerror = mal; r.readAsDataURL(b); });
$('listo').onclick = () => E.nombre ? preparar() : datos(preparar);
async function preparar() {
  if (ocupado) return; ocupado = true; $('listo').disabled = true; avisar('Armando tu página', true);
  try {
    const h = await pagina(), lista = [['index.html', () => new Blob([h])]], prim = portada(E.tabs.find(x => x.f.length));
    lista.push(['perfil.jpg', async () => (await foto(prim)).m]);
    for (const i of usadas()) for (const c of 'gm') lista.push([c + '/' + i + '.jpg', async () => (await foto(i))[c]]);
    const z = await comprimir(lista), nombre = 'mi-pagina.zip';
    if (APP) { APP.empezar(nombre); for (let p = 0; p < z.size; p += 768000) if (!APP.parte(await base64(z.slice(p, p + 768000)))) throw Error('No se pudo guardar. Puede que falte espacio en el celular.');
      const queda = APP.terminar(); if (!queda) throw Error('No se pudo guardar el archivo.'); $('donde').textContent = 'Quedó en Descargas, con el nombre ' + queda + '.'; }
    else { const a = document.createElement('a'), u = URL.createObjectURL(z); a.href = u; a.download = nombre; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(u), 60000); $('donde').textContent = 'Se descargó el archivo ' + nombre + '.'; }
    const n = usadas().length; $('tope').textContent = n > 490 ? 'Tu página tiene ' + n + ' fotos y Cloudflare permite hasta 490. Quitá ' + (n - 490) + ' y tocá Preparar página.' : 'Cloudflare permite hasta 490 fotos por página.';
    avisar(''); $('d-listo').showModal();
  } catch (e) { avisar(e.message || 'No se pudo armar la página.'); }
  ocupado = false; $('listo').disabled = false;
}

/* Arranque */
const elegir = () => APP ? explorar() : $('archivos').click();
$('sumar').onclick = elegir; $('empezar').onclick = () => E.tabs.length ? elegir() : pestana(true);
$('archivos').onchange = () => { const l = [...$('archivos').files]; $('archivos').value = ''; sumar(l); };
$('b-datos').onclick = () => datos(null); $('b-tab').onclick = () => pestana(false); $('b-nueva').onclick = () => pestana(true);
document.querySelectorAll('[data-x]').forEach(b => b.onclick = () => b.closest('dialog').close());
// el botón Atrás de Android cierra lo que esté abierto
window.atras = () => { const d = document.querySelector('dialog[open]'); if (d) { d.close(); return 1; } if (!$('estilar').hidden) { cerrarEstilo(); return 1; } if (!$('explorar').hidden) { subirCarpeta(); return 1; } if (!$('vista').hidden) { volver(); return 1; } return 0; };
(async () => { try { bd = await abrir(); E = await pedir('estado', 'readonly', s => s.get('e')) || E; if (navigator.storage && navigator.storage.persist) navigator.storage.persist(); await pintar(); }
  catch (e) { avisar('Este navegador no deja guardar fotos. Si estás en modo privado, abrí Selecta en una ventana común.', true); } })();
