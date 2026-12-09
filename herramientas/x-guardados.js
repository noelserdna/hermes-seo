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
