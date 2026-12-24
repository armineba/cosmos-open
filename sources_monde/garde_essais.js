// Garde des essais : aucune connexion, aucune recherche de nom vers une autre machine que celle-ci. À charger avant tout le reste, en tête de chaque
// fichier d'essais. Il vaut aussi pour les programmes Node que l'essai lance (NODE_OPTIONS). Une tentative est refusée sans sortir, notée dans un
// fichier temporaire commun, et fait échouer : l'essai qui l'a faite (« vide » après chaque essai), sinon le fichier d'essais, à sa sortie.
// Un mandataire (« proxy ») de cette machine porterait dehors ce qu'on lui demande. Les ports où un autre programme écoutait déjà au départ des essais, et
// ceux que nomment les variables de mandataire, sont donc fermés aussi, où que le programme ait trouvé l'adresse ; ceux que les essais ouvrent passent. La
// liste est dans le fichier GARDE_RESEAU_PORTS, le même que pour les essais Python (cosmos/tests/garde_reseau/sitecustomize.py, qui lit la table pareil).
// Pas vu : un programme lancé qui n'est ni Node ni Python ; lancé d'ici, il ne trouve qu'un mandataire mort, et git n'a droit qu'aux dépôts de la machine.
const net = require('net'), dns = require('dns'), dgram = require('dgram'), fs = require('fs'), os = require('os'), path = require('path');
const ICI = /^(?:127(?:\.\d{1,3}){3}|0\.0\.0\.0|localhost|::1?|\[::1?\])$/i, parent = !process.env.GARDE_ESSAIS;

const lis = (f) => { try { return fs.readFileSync(f, 'latin1'); } catch { return ''; } };
// Les ports à l'écoute dans /proc/net/tcp (Linux) ou « netstat -an » (Windows, macOS), dans toutes les langues : l'autre bout d'une telle prise n'a pas de port.
function lisTable(texte) {
  const ports = new Set();
  for (const m of texte.split('\n').map((l) => l.trim().split(/\s+/))) {
    if (/:$/.test(m[0]) && m[3] === '0A') ports.add(parseInt(m[1].split(':').pop(), 16));
    else if (/^tcp/i.test(m[0])) { const [ici, la] = /:/.test(m[1]) ? [m[1], m[2]] : [m[3], m[4]]; if (/[.:]\d+$/.test(ici) && /[.:][0*]$/.test(la)) ports.add(Number(ici.split(/[.:]/).pop())); }
  }
  return ports;
}
function aLEcoute() { // null : la machine ne le dit pas
  const nt = process.platform === 'win32', t = process.platform === 'linux' ? lis('/proc/net/tcp') + lis('/proc/net/tcp6')
    : require('child_process').spawnSync(nt ? path.join(process.env.SYSTEMROOT || 'C:\\Windows', 'System32', 'netstat.exe') : '/usr/sbin/netstat', nt ? ['-an'] : ['-an', '-p', 'tcp'], { encoding: 'latin1', windowsHide: true }).stdout;
  return t ? lisTable(t) : null;
}
function nommes() {
  const l = [];
  for (const [k, v] of Object.entries(process.env)) if (/proxy$/i.test(k) && !/no_?proxy$/i.test(k)) {
    try { const u = new URL(/:\/\//.test(v) ? v : 'http://' + v); if (ICI.test(u.hostname)) l.push(Number(u.port) || (u.protocol === 'https:' ? 443 : 80)); } catch { /* autre chose qu'une adresse */ }
  }
  return l;
}
if (parent) {
  const d = path.resolve(process.env.ESSAIS || os.tmpdir()); fs.mkdirSync(d, { recursive: true });
  process.env.GARDE_ESSAIS = path.join(d, `connexions_refusees_${process.pid}.txt`); fs.writeFileSync(process.env.GARDE_ESSAIS, '');
  process.env.NODE_OPTIONS = `${process.env.NODE_OPTIONS || ''} --require ${JSON.stringify(__filename.replace(/\\/g, '/'))}`.trim();
  if (!process.env.GARDE_RESEAU_PORTS) {
    const l = [...new Set([...nommes(), ...(aLEcoute() || [])])]; process.env.GARDE_RESEAU_PORTS = process.env.GARDE_ESSAIS + '.ports'; fs.writeFileSync(process.env.GARDE_RESEAU_PORTS, l.join('\n') + '\n');
    process.on('exit', () => fs.unlinkSync(PORTS));
    for (const k of Object.keys(process.env)) if (/proxy$/i.test(k)) delete process.env[k];
    for (const k of ['HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY']) process.env[k] = 'http://127.0.0.1:9';
    process.env.NO_PROXY = '127.0.0.1,localhost,::1'; process.env.GIT_ALLOW_PROTOCOL = 'file'; // NODE_USE_ENV_PROXY : fetch a pris le mandataire au départ de Node, mais relit NO_PROXY
  }
}
const F = process.env.GARDE_ESSAIS, PORTS = process.env.GARDE_RESEAU_PORTS;
function refuse(nom, quoi = ' n\'est pas cette machine') { fs.appendFileSync(F, nom + '\n'); return Object.assign(new Error('garde des essais : ' + nom + quoi), { code: 'GARDE_ESSAIS' }); }

// La liste : un port par ligne ; « +8080 » plus loin rend aux essais le port qu'ils ont ouvert depuis, « +8080u » en UDP seulement. Sans liste : les mandataires que nomment les variables.
function liste(udp) { if (!PORTS || !fs.existsSync(PORTS)) return null; const m = lis(PORTS).split(/\s+/); return new Set(m.filter((x) => /^\d+$/.test(x) && !m.includes('+' + x) && !(udp && m.includes(`+${x}u`))).map(Number)); }
const fermes = liste() || new Set(nommes());
function ferme(port, udp) { if (!fermes.has(port) || !(liste(udp) || fermes).has(port)) return false; const vus = aLEcoute(); return !vus || vus.has(port); } // personne n'y écoute : rien ne sort
// Le refus de cette adresse, ou rien si elle est aux essais.
function refus(nom, port, udp) { return !ICI.test(nom) ? refuse(nom) : ferme(port, udp) ? refuse(`${nom}:${port}`, ' est un autre programme de cette machine, qui peut porter la demande dehors') : null; }
for (const [p, n, udp] of [[net.Server.prototype, 'listen', ''], [dgram.Socket.prototype, 'bind', 'u']]) {
  const vrai = p[n]; p[n] = function (...a) {
    const tenu = !udp && ferme(Number(a[0] && typeof a[0] === 'object' ? a[0].port : a[0])); // un autre programme y écoute déjà, à une autre adresse : le port reste fermé
    this.prependOnceListener('listening', () => { const { port } = this.address() || {}; if (!tenu && fermes.has(port)) { if (!udp) fermes.delete(port); if (PORTS) fs.appendFileSync(PORTS, `+${port}${udp}\n`); } });
    return vrai.apply(this, a);
  };
}

const connect = net.Socket.prototype.connect;
// Le nom est de cette machine, mais l'adresse trouvée ne l'est pas : « lookup » écrit par l'appelant, ou machine qui ne connaît pas localhost.
function trouvee(e, adresse) { if (adresse && !ICI.test(adresse)) this.destroy(refuse(adresse)); }
net.Socket.prototype.connect = function (...a) { // (port, hôte), ({ port, host }), ([{ … }, suite]) ou un canal de cette machine (« path »)
  const o = Array.isArray(a[0]) ? a[0][0] : a[0], canal = typeof o === 'string' && !/^\d+$/.test(o);
  const nom = canal || (o && o.path && !o.port) ? 'localhost' : String((typeof o === 'object' && o ? o.host : typeof a[1] === 'string' ? a[1] : '') || 'localhost');
  const e = refus(nom, canal ? 0 : Number(typeof o === 'object' && o ? o.port : o)); if (!e) { if (!this.listeners('lookup').includes(trouvee)) this.prependListener('lookup', trouvee); return connect.apply(this, a); }
  this.connecting = true; process.nextTick(() => this.destroy(e)); return this; // au tour suivant : l'appelant finit de préparer sa prise
};
for (const n of ['send', 'connect']) { // send(octets, … port, hôte, suite) et connect(port, hôte, suite) ; sans hôte : cette machine
  const vrai = dgram.Socket.prototype[n]; dgram.Socket.prototype[n] = function (...a) {
    const i = a.findIndex((x, j) => j && typeof x === 'string'), nombres = a.slice(0, i < 0 ? a.length : i).filter((x) => typeof x === 'number'), suite = a[a.length - 1];
    const e = refus((i > 0 && a[i]) || 'localhost', nombres.pop(), true); if (!e) return vrai.apply(this, a);
    process.nextTick(() => (typeof suite === 'function' ? suite(e) : this.emit('error', e))); return this;
  };
}
for (const m of [dns, dns.promises, dns.Resolver.prototype, dns.promises.Resolver.prototype]) for (const n of Object.getOwnPropertyNames(m)) if (/^(?:lookup|resolve|reverse)/.test(n) && typeof m[n] === 'function') {
  const vrai = m[n]; m[n] = function (nom, ...a) {
    if (n === 'lookup' && ICI.test(nom)) return vrai.call(this, nom, ...a); // les autres demandent toujours à un serveur, même pour localhost
    const e = refuse(String(nom)), suite = a[a.length - 1]; if (m === dns.promises || m === dns.promises.Resolver.prototype) return Promise.reject(e); process.nextTick(suite, e);
  };
}
// Noms refusés depuis le dernier appel, tous programmes réunis.
function vide() { const l = fs.readFileSync(F, 'utf8').split('\n').filter(Boolean); if (l.length) fs.writeFileSync(F, ''); return l; }
if (parent) process.on('exit', () => { const l = vide(); fs.unlinkSync(F); if (l.length) { console.log('MAUVAIS connexions refusées par le garde des essais : ' + l.join(', ')); process.exitCode = 1; } });
module.exports = { vide, lisTable };
