// Recoge los guardados de X desde la página https://x.com/i/bookmarks, con la sesión de la persona ya abierta en su
// navegador. No toca contraseñas ni cookies: lee lo que la página enseña mientras baja. Se pega (o se ejecuta) en la
// consola de esa pestaña, las veces que haga falta: cada pasada baja unos segundos y suma lo nuevo a lo ya visto.
//
//   await xGuardados.pasada(20)     → baja ~20 s; devuelve {vistos, nuevos, fin}  (fin: ya no aparece nada nuevo)
//   xGuardados.descargar()          → baja x-guardados.json a Descargas: [{url, autor, texto, fecha, enlaces}]
//   xGuardados.hasta = "x123…"      → opcional: para al llegar a un guardado ya importado (id de hseo guardados)
//
// Después: hseo guardados importar x-guardados.json
window.xGuardados = window.xGuardados || {
  vistos: new Map(), hasta: null, tope: false,
  leer() {
    let nuevos = 0;
    for (const a of document.querySelectorAll('article[data-testid="tweet"]')) {
      const t = a.querySelector('a[href*="/status/"] time');
      const enlace = t && t.closest('a');
      if (!enlace) continue;
      const url = new URL(enlace.getAttribute('href'), location.origin).href.replace(/\/(photo|video)\/\d+$/, '');
      const id = (url.match(/status\/(\d+)/) || [])[1];
      if (!id || this.vistos.has(id)) continue;
      if (this.hasta && 'x' + id === this.hasta) { this.tope = true; continue; }
      const cuerpo = a.querySelector('[data-testid="tweetText"]');
      const nombre = a.querySelector('[data-testid="User-Name"]');
      const usuario = nombre && [...nombre.querySelectorAll('a')].map(x => x.getAttribute('href')).find(h => /^\/[^/]+$/.test(h || ''));
      const enlaces = [...a.querySelectorAll('a[href^="http"]')].map(x => x.href)
        .filter(h => !/^https:\/\/(x|twitter)\.com\//.test(h));
      const tarjeta = a.querySelector('[data-testid="card.wrapper"]');
      this.vistos.set(id, {
        url, autor: usuario ? '@' + usuario.slice(1) : '', fecha: t.getAttribute('datetime') || '',
        texto: ((cuerpo ? cuerpo.innerText : '') + (tarjeta ? '\n[tarjeta] ' + tarjeta.innerText : '')).trim(),
        enlaces: [...new Set(enlaces)],
      });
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
      await new Promise(r => setTimeout(r, 900));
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
  espera: ms => new Promise(r => setTimeout(r, ms)),
  leerArticulos(mapa) {
    for (const a of document.querySelectorAll('article[data-testid="tweet"]')) {
      const t = a.querySelector('a[href*="/status/"] time');
      const enlace = t && t.closest('a');
      if (!enlace) continue;
      const id = (enlace.getAttribute('href').match(/status\/(\d+)/) || [])[1];
      if (!id) continue;
      const nombre = a.querySelector('[data-testid="User-Name"]');
      const usuario = nombre && [...nombre.querySelectorAll('a')].map(x => x.getAttribute('href')).find(h => /^\/[^/]+$/.test(h || ''));
      const cuerpo = a.querySelector('[data-testid="tweetText"]');
      const tarjeta = a.querySelector('[data-testid="card.wrapper"]');
      const enlaces = [...a.querySelectorAll('a[href^="http"]')].map(x => x.href).filter(h => !/^https:\/\/(x|twitter)\.com\//.test(h));
      const texto = ((cuerpo ? cuerpo.innerText : '') + (tarjeta ? '\n[tarjeta] ' + tarjeta.innerText : '')).trim();
      const previo = mapa.get(id);
      if (!previo || texto.length > previo.texto.length)
        mapa.set(id, { id, autor: usuario ? usuario.slice(1).toLowerCase() : '', texto, enlaces,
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
