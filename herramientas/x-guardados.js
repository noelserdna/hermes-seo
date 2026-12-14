// Recoge los guardados de X con la sesión de la persona ya abierta en su navegador. No toca contraseñas ni cookies: lee
// lo que la página enseña mientras baja. Se pega (o se ejecuta) en la consola de esa pestaña, las veces que haga falta:
// cada pasada baja unos segundos y suma lo nuevo a lo ya visto.
//
// La página: https://x.com/i/bookmarks. Desde diciembre de 2026 X la redirige a https://x.com/i/history («Historia»),
// con las pestañas «Guardados» y «Me gusta»: hay que estar en «Guardados». En esa página nueva los <article> ya no
// llevan data-testid ni <time>, así que hay dos lecturas:
//   · la antigua (article[data-testid="tweet"] con <time>): igual que siempre;
//   · la nueva: id y autor salen del primer enlace /<autor>/status/<id> del artículo, la fecha se calcula del id y el
//     texto es el innerText sin la cabecera, sin «Traducido del…» / «Mostrar original» y sin los contadores del final.
// Las esperas usan un temporizador en un Web Worker: con la pestaña en segundo plano el navegador frena setTimeout.
//
//   await xGuardados.pasada(20)     → baja ~20 s; devuelve {vistos, nuevos, fin}  (fin: ya no aparece nada nuevo)
//   xGuardados.descargar()          → baja x-guardados.json a Descargas: [{url, autor, texto, fecha, enlaces}]
//   xGuardados.hasta = "x123…"      → opcional: para al llegar a un guardado ya importado (id de hseo guardados)
//
// Después: hseo guardados importar x-guardados.json
//
// PROBADO: las funciones puras de xLector (idYAutor, fechaDeId, limpiarTexto) y extraer() sobre artículos de ejemplo,
// en tests/guardados-x.mjs. SIN PROBAR contra X: que la página nueva siga teniendo esa forma, la cabecera exacta que
// trae su innerText (nombre, @usuario, «·», fecha) y que X deje crear el Web Worker (si no deja, se usa setTimeout).

// Lectura de un tuit, común a los guardados y a los hilos. Lo que no toca el DOM es puro y se prueba fuera del navegador.
window.xLector = {
  // "/ana/status/123", "https://x.com/ana/status/123/photo/1" → {id, autor: "@ana"}; null si no es el enlace de un tuit
  // con autor (p. ej. /i/status/123, que X usa en enlaces sin dueño).
  idYAutor(href) {
    const m = String(href || '').match(/^(?:https?:\/\/(?:www\.|mobile\.)?(?:x|twitter)\.com)?\/([A-Za-z0-9_]{1,15})\/status\/(\d+)/);
    return m && m[1].toLowerCase() !== 'i' ? { id: m[2], autor: '@' + m[1] } : null;
  },
  // El id de un tuit lleva dentro su hora (snowflake): milisegundos = (id >> 22) + 1288834974657.
  fechaDeId(id) {
    try {
      const ms = Number((BigInt(id) >> 22n) + 1288834974657n);
      return ms > 1288834974657 && ms < 4102444800000 ? new Date(ms).toISOString() : '';   // los ids antiguos no la llevan
    } catch (e) { return ''; }
  },
  // innerText de un artículo de la página nueva → solo el texto del tuit.
  limpiarTexto(crudo, autor) {
    let l = String(crudo || '').split('\n').map(x => x.trim());
    const usuario = String(autor || '').toLowerCase();
    const i = usuario ? l.findIndex(x => x.toLowerCase() === usuario) : -1;
    if (i >= 0 && i <= 3) {                       // cabecera: nombre, @usuario y, detrás, «·» y la fecha
      l = l.slice(i + 1);
      while (l.length && l[0] === '') l.shift();
      if (l[0] === '·') l.shift();
      while (l.length && l[0] === '') l.shift();
      if (l.length && l[0].length <= 24 && /^(\d{1,2}\s*(s|min|m|h|d)|\d{1,2}\s+\p{L}{3,5}\.?(\s+(de\s+)?\d{4})?|\p{L}{3,5}\.?\s+\d{1,2}(,\s*\d{4})?)$/iu.test(l[0])) l.shift();
    }
    l = l.filter(x => !/^(traducido del? .{2,30}|translated from .{2,30}|mostrar original|show original|mostrar más|show more)$/i.test(x));
    const contador = x => x === '' || /^\d[\d.,]*\s*(mil|k|m|mm|b)?$/i.test(x);
    while (l.length && contador(l[l.length - 1])) l.pop();
    return l.join('\n').replace(/\n{3,}/g, '\n\n').trim();
  },
  articulos(doc) {
    const viejos = doc.querySelectorAll('article[data-testid="tweet"]');
    return viejos.length ? [...viejos] : [...doc.querySelectorAll('article')];
  },
  enlacesDe(a) {
    return [...new Set([...a.querySelectorAll('a[href^="http"]')].map(x => x.href).filter(h => !/^https:\/\/(x|twitter)\.com\//.test(h)))];
  },
  // {id, url, autor, fecha, texto, enlaces} de un <article>, o null si no es un tuit.
  extraer(a, origen = 'https://x.com') {
    const t = a.querySelector('a[href*="/status/"] time');
    const enlace = t && t.closest('a');
    if (enlace) {                                  // página antigua
      const url = new URL(enlace.getAttribute('href'), origen).href.replace(/\/(photo|video)\/\d+$/, '');
      const id = (url.match(/status\/(\d+)/) || [])[1];
      if (!id) return null;
      const cuerpo = a.querySelector('[data-testid="tweetText"]');
      const nombre = a.querySelector('[data-testid="User-Name"]');
      const usuario = nombre && [...nombre.querySelectorAll('a')].map(x => x.getAttribute('href')).find(h => /^\/[^/]+$/.test(h || ''));
      const tarjeta = a.querySelector('[data-testid="card.wrapper"]');
      const deEnlace = this.idYAutor(enlace.getAttribute('href'));
      return { id, url, autor: usuario ? '@' + usuario.slice(1) : (deEnlace ? deEnlace.autor : ''),
               fecha: t.getAttribute('datetime') || this.fechaDeId(id),
               texto: ((cuerpo ? cuerpo.innerText : '') + (tarjeta ? '\n[tarjeta] ' + tarjeta.innerText : '')).trim(),
               enlaces: this.enlacesDe(a) };
    }
    for (const x of a.querySelectorAll('a[href*="/status/"]')) {   // página nueva: el primer enlace de tuit con autor
      const r = this.idYAutor(x.getAttribute('href'));
      if (!r) continue;
      const cuerpo = a.querySelector('[data-testid="tweetText"]');
      return { id: r.id, url: `${origen}/${r.autor.slice(1)}/status/${r.id}`, autor: r.autor, fecha: this.fechaDeId(r.id),
               texto: cuerpo ? cuerpo.innerText.trim() : this.limpiarTexto(a.innerText, r.autor), enlaces: this.enlacesDe(a) };
    }
    return null;
  },
  // Espera que no se frena con la pestaña en segundo plano (temporizador en un Web Worker; si X no deja crearlo, setTimeout).
  espera(ms) {
    if (this._w === undefined) {
      try {
        const src = 'onmessage = e => setTimeout(() => postMessage(e.data.n), e.data.ms)';
        this._w = new Worker(URL.createObjectURL(new Blob([src], { type: 'text/javascript' })));
        this._p = new Map(); this._n = 0;
        this._w.onmessage = e => { const r = this._p.get(e.data); if (r) { this._p.delete(e.data); r(); } };
        this._w.onerror = () => { this._w = null; for (const r of this._p.values()) r(); this._p.clear(); };
      } catch (e) { this._w = null; }
    }
    if (!this._w) return new Promise(r => setTimeout(r, ms));
    return new Promise(r => {
      const n = ++this._n; this._p.set(n, r); this._w.postMessage({ n, ms });
      setTimeout(r, ms * 4 + 5000);               // por si el Worker no contesta
    });
  },
};

// Se vuelve a definir en cada pegado (para que entre el código nuevo) conservando lo ya visto.
window.xGuardados = {
  vistos: (window.xGuardados && window.xGuardados.vistos) || new Map(),
  hasta: (window.xGuardados && window.xGuardados.hasta) || null, tope: false,
  leer() {
    let nuevos = 0;
    for (const a of window.xLector.articulos(document)) {
      const r = window.xLector.extraer(a, location.origin);
      if (!r || this.vistos.has(r.id)) continue;
      if (this.hasta && 'x' + r.id === this.hasta) { this.tope = true; continue; }
      this.vistos.set(r.id, { url: r.url, autor: r.autor, fecha: r.fecha, texto: r.texto, enlaces: r.enlaces });
      nuevos++;
    }
    return nuevos;
  },
  async pasada(segundos = 20) {
    const fin = Date.now() + segundos * 1000;
    let nuevos = 0, secos = 0;
    while (Date.now() < fin && !this.tope && secos < 6) {
      const n = this.leer();
      nuevos += n; secos = n ? 0 : secos + 1;
      window.scrollBy(0, window.innerHeight * 1.5);
      await window.xLector.espera(900);
    }
    nuevos += this.leer();
    return { vistos: this.vistos.size, nuevos, fin: this.tope || secos >= 6 };
  },
  descargar(nombre = 'x-guardados.json') {
    const blob = new Blob([JSON.stringify([...this.vistos.values()], null, 1)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = nombre; a.click();
    return this.vistos.size;
  },
};

// Hilos completos. La lista de guardados solo enseña un tuit y corta los largos; aquí se abre cada guardado (dentro de
// la misma pestaña, sin recargar) y se junta el texto de todos los tuits seguidos del mismo autor, con sus enlaces.
// Va despacio a propósito (unos 9 s por guardado): X limita cuántos tuits se pueden abrir cada cuarto de hora, y es
// la cuenta de la persona. Si tres seguidos no cargan, se para: lo normal es que haya saltado ese límite.
//
//   xHilos.empezar([{id, url, autor}], 9)   → arranca en segundo plano (la lista sale de «hseo guardados sin-hilo»)
//   xHilos.estado()                         → {hechos, total, vacios, parado}
//   xHilos.resultado()                      → [{id, texto, enlaces, tuits}] para «hseo guardados hilos»
window.xHilos = {
  cola: [], hechos: [], vacios: 0, seguidos: 0, parado: '', i: 0,
  espera: ms => window.xLector.espera(ms),
  leerArticulos(mapa) {
    for (const a of window.xLector.articulos(document)) {
      const r = window.xLector.extraer(a, location.origin);
      if (!r) continue;
      const previo = mapa.get(r.id);
      if (!previo || r.texto.length > previo.texto.length)
        mapa.set(r.id, { id: r.id, autor: r.autor.slice(1).toLowerCase(), texto: r.texto, enlaces: r.enlaces,
                         y: a.getBoundingClientRect().top + window.scrollY });
    }
  },
  async uno(item) {
    const ruta = new URL(item.url).pathname;
    const id = (ruta.match(/status\/(\d+)/) || [])[1];
    history.pushState({}, '', ruta); window.dispatchEvent(new PopStateEvent('popstate'));
    const mapa = new Map();
    for (let k = 0; k < 20 && !mapa.has(id); k++) { await this.espera(500); this.leerArticulos(mapa); }
    if (!mapa.has(id)) return { id: item.id, texto: '', enlaces: [], tuits: 0 };
    const autor = mapa.get(id).autor;
    for (let k = 0; k < 8; k++) {            // baja mientras lo último cargado siga siendo del mismo autor
      const orden = [...mapa.values()].sort((a, b) => a.y - b.y);
      if (orden[orden.length - 1].autor !== autor && orden[orden.length - 1].id !== id) break;
      window.scrollBy(0, window.innerHeight);
      await this.espera(800); this.leerArticulos(mapa);
    }
    const orden = [...mapa.values()].sort((a, b) => a.y - b.y);
    const p = orden.findIndex(x => x.id === id);
    let ini = p, fin = p;
    while (ini > 0 && orden[ini - 1].autor === autor) ini--;
    while (fin < orden.length - 1 && orden[fin + 1].autor === autor) fin++;
    const trozos = orden.slice(ini, fin + 1);
    return { id: item.id, tuits: trozos.length, texto: trozos.map(x => x.texto).filter(Boolean).join('\n\n'),
             enlaces: [...new Set(trozos.flatMap(x => x.enlaces))] };
  },
  async empezar(lista, segundos = 9) {
    this.cola = lista; this.hechos = []; this.vacios = 0; this.seguidos = 0; this.parado = ''; this.i = 0;
    for (; this.i < this.cola.length; this.i++) {
      const t0 = Date.now();
      let r;
      try { r = await this.uno(this.cola[this.i]); } catch (e) { r = { id: this.cola[this.i].id, texto: '', enlaces: [], tuits: 0 }; }
      this.hechos.push(r);
      if (r.texto) this.seguidos = 0; else { this.vacios++; this.seguidos++; }
      if (this.seguidos >= 3) { this.parado = 'tres seguidos sin cargar: probablemente el límite de X'; break; }
      await this.espera(Math.max(500, segundos * 1000 - (Date.now() - t0)));
    }
    this.parado = this.parado || 'fin';
  },
  estado() { return { hechos: this.hechos.length, total: this.cola.length, vacios: this.vacios, parado: this.parado }; },
  resultado() { return this.hechos; },
};
