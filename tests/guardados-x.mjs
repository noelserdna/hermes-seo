// Pruebas de herramientas/x-guardados.js fuera del navegador: se carga el script con un `window` de mentira y se
// le dan artículos falsos (solo lo que el lector usa del DOM). No prueba nada contra X.
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const raiz = join(dirname(fileURLToPath(import.meta.url)), '..');
globalThis.window = {};
new Function(readFileSync(join(raiz, 'herramientas', 'x-guardados.js'), 'utf8'))();
const L = window.xLector;
let fallo = 0;
const prueba = (nombre, f) => {
  try { f(); console.log('ok   ' + nombre); } catch (e) { fallo = 1; console.log('FAIL ' + nombre + ': ' + e.message); }
};
const igual = (a, b) => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(JSON.stringify(a) + ' ≠ ' + JSON.stringify(b)); };

// Un elemento de mentira: href, texto y los hijos que devuelve cada selector.
const el = (attrs = {}, texto = '', hijos = {}) => ({
  href: attrs.href || '', innerText: texto,
  getAttribute: k => (k in attrs ? attrs[k] : null),
  querySelector: s => (hijos[s] || [])[0] || null,
  querySelectorAll: s => hijos[s] || [],
  closest: () => attrs.padre || null,
});

prueba('idYAutor: saca id y autor del enlace de un tuit; ignora lo que no lo es', () => {
  igual(L.idYAutor('/ana_dev/status/1999000111222333444'), { id: '1999000111222333444', autor: '@ana_dev' });
  igual(L.idYAutor('https://x.com/Ana/status/123/photo/1'), { id: '123', autor: '@Ana' });
  igual(L.idYAutor('https://twitter.com/ana/status/123?s=20'), { id: '123', autor: '@ana' });
  igual(L.idYAutor('/i/status/123'), null);
  igual(L.idYAutor('/ana/likes'), null);
  igual(L.idYAutor('https://otra.com/ana/status/123'), null);
  igual(L.idYAutor(null), null);
});

prueba('fechaDeId: la hora va dentro del id', () => {
  const ms = Date.UTC(2026, 11, 12, 10, 30, 0);
  const id = ((BigInt(ms) - 1288834974657n) << 22n).toString();
  igual(L.fechaDeId(id), '2026-12-12T10:30:00.000Z');
  igual(L.fechaDeId('20'), '');            // ids antiguos, sin hora
  igual(L.fechaDeId('no-es-un-id'), '');
});

prueba('limpiarTexto: quita cabecera, traducción y contadores; deja el texto', () => {
  const crudo = 'Ana Dev\n@ana_dev\n·\n12 dic\nTraducido del inglés\nMCP ya tiene eventos.\n\nSon 3 pasos y 2 claves.\nMostrar original\n12\n3,4 mil\n1.204\n56 K';
  igual(L.limpiarTexto(crudo, '@ana_dev'), 'MCP ya tiene eventos.\n\nSon 3 pasos y 2 claves.');
  igual(L.limpiarTexto('Ana\n@ana_dev\n·\n5 h\nHola\n2026\n7', '@ana_dev'), 'Hola');   // un número suelto al final se toma por contador
  igual(L.limpiarTexto('Texto sin cabecera\nsegunda línea\n3', '@otro'), 'Texto sin cabecera\nsegunda línea');
  igual(L.limpiarTexto('', '@ana'), '');
});

const ID = ((BigInt(Date.UTC(2026, 11, 12, 10, 30, 0)) - 1288834974657n) << 22n).toString();

prueba('extraer, página antigua: enlace con <time>, texto de tweetText y la tarjeta', () => {
  const enlace = el({ href: `/ana_dev/status/${ID}/photo/1` });
  const time = el({ datetime: '2026-12-12T10:30:00.000Z', padre: enlace });
  const a = el({}, 'da igual', {
    'a[href*="/status/"] time': [time],
    '[data-testid="tweetText"]': [el({}, 'MCP ya tiene eventos.')],
    '[data-testid="User-Name"]': [el({}, '', { a: [el({ href: '/ana_dev' }), el({ href: `/ana_dev/status/${ID}` })] })],
    '[data-testid="card.wrapper"]': [el({}, 'ejemplo.com')],
    'a[href^="http"]': [{ href: 'https://ejemplo.com/a' }, { href: 'https://x.com/ana_dev' }, { href: 'https://ejemplo.com/a' }],
  });
  igual(L.extraer(a, 'https://x.com'), { id: ID, url: `https://x.com/ana_dev/status/${ID}`, autor: '@ana_dev',
    fecha: '2026-12-12T10:30:00.000Z', texto: 'MCP ya tiene eventos.\n[tarjeta] ejemplo.com', enlaces: ['https://ejemplo.com/a'] });
});

prueba('extraer, página nueva: sin data-testid ni <time>; todo sale del enlace y del innerText', () => {
  const a = el({}, `Ana Dev\n@ana_dev\n·\n12 dic\nMCP ya tiene eventos.\nMostrar original\n12\n3 mil`, {
    'a[href*="/status/"]': [el({ href: '/i/status/999' }), el({ href: `/ana_dev/status/${ID}` }), el({ href: '/otro/status/5' })],
    'a[href^="http"]': [{ href: 'https://ejemplo.com/b' }],
  });
  igual(L.extraer(a, 'https://x.com'), { id: ID, url: `https://x.com/ana_dev/status/${ID}`, autor: '@ana_dev',
    fecha: '2026-12-12T10:30:00.000Z', texto: 'MCP ya tiene eventos.', enlaces: ['https://ejemplo.com/b'] });
  igual(L.extraer(el({}, 'un anuncio', {}), 'https://x.com'), null);
});

prueba('articulos: prefiere los de la página antigua; si no hay, todos los <article>', () => {
  const doc = v => ({ querySelectorAll: s => (s === 'article[data-testid="tweet"]' ? v : ['n1', 'n2']) });
  igual(L.articulos(doc(['v1'])), ['v1']);
  igual(L.articulos(doc([])), ['n1', 'n2']);
});

process.exit(fallo);
