// mots.js — tout ce que le lanceur dit, au même endroit. Une autre langue : un autre objet de la même forme (« en », plus bas).
// Une panne se dit en deux temps : ce qui se passe, puis quoi faire. [phrase, suite, bouton, action] ; bouton null : rien à cliquer.
(function (L) {
  'use strict';
  const nb = new Intl.NumberFormat('fr-FR'), un = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 1 }), deux = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const poids = (o) => (o >= 1e9 ? un.format(o / 1e9) + ' Go' : o >= 1e6 ? nb.format(Math.round(o / 1e6)) + ' Mo' : nb.format(Math.ceil(o / 1e3)) + ' Ko');
  const duree = (s) => (s < 90 ? 'moins de ' + (s < 25 ? '30 secondes' : '2 minutes') : s < 5400 ? 'environ ' + Math.round(s / 60) + ' minutes' : 'environ ' + Math.round(s / 3600) + ' heures');
  const quand = (t) => { const d = new Date(t * 1000), h = d.getHours() + ' h' + (d.getMinutes() ? ' ' + String(d.getMinutes()).padStart(2, '0') : ''); return (new Date().toDateString() === d.toDateString() ? 'aujourd\'hui' : d.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric' })) + ' à ' + h; };
  const millions = (n) => (n < 1e3 ? 'moins de 1 000' : n >= 1e6 ? un.format(n >= 1e7 ? Math.round(n / 1e6) : n / 1e6) + (n >= 2e6 ? ' millions' : ' million') : nb.format(Math.round(n / 1e3)) + ' 000');
  const jetons = (n) => millions(n) + (n >= 1e6 ? ' de jetons' : ' jetons');
  const temps = (n) => (n < 60 ? n + ' minutes' : n === 60 ? '1 heure' : nb.format(n / 60) + ' heures');
  const LOTS = { socle: 'les liens', sens: 'les ressemblances', mots: 'la recherche par mots', citations: 'les citations', seize_voisins: 'les voisins' };
  const FENETRES = { semaine: 'ta semaine', cinq_heures: 'tes cinq heures', modele: 'ta limite de modèle' };
  const sujets = (n) => (n > 1 ? nb.format(n) + ' sujets nouveaux' : '1 sujet nouveau');
  const plusieurs = (n, un, des) => nb.format(n) + ' ' + (n > 1 ? des : un);
  const go = (n) => un.format(n >= 10 ? Math.round(n) : n) + ' Go';
  const jour = (le) => { const m = /^(\d{4})-(\d\d)-(\d\d)$/.exec(le); return !m ? String(le) : m[3] + '/' + m[2] + (+m[1] === new Date().getUTCFullYear() ? '' : '/' + m[1]); };      // un jour universel ; ce qui n'en est pas un reste tel quel
  const ilYA = (t) => { const s = Date.now() / 1000 - t; return typeof t !== 'number' || !(s >= 0 && s < 172800) ? null : s < 3600 ? 'il y a ' + Math.max(1, Math.floor(s / 60)) + ' min' : 'il y a ' + Math.floor(s / 3600) + ' h'; };      // sans heure, trop vieux, ou dans l'avenir : c'est la date qui se dit
  const entre = ([le, t]) => ilYA(t) || jour(le), moment = (t) => ilYA(t) || quand(t);
  const PAS_ECRIT = 'git n\'arrive pas à écrire dans ce dossier. Regarde s\'il est protégé (une commande lancée ici avec « sudo », par exemple), si le disque est plein, ou si un autre git y travaille.';
  const OFFRES = { pro: 'Pro', max: 'Max', ultra: 'Ultra', plus: 'Plus', go: 'Go', free: 'gratuit' };
  const PARAMETRES = 'PARAMÈTRES';                             // le nom du bouton et de son panneau, cité ailleurs

  const fr = {
    nb, poids, quand, millions, FENETRES,
    offre: (o) => OFFRES[o] || o,
    voir: 'VOIR LE COSMOS', voirAttend: 'LE COSMOS ARRIVE…', reglages: PARAMETRES, langue: 'fr', deuxPoints: ' : ', etat: 'État',
    noms: { cosmos: 'cosmos', agent: 'agent', github: 'GitHub' }, outils: { claude: 'Claude Code', codex: 'Codex' },
    detail: 'détail technique',
    outil: { maj: (dit, su) => dit, reste: (x) => x.pourquoi, site: (s) => s.faute, porte: (c) => c.porte, verdict: (v) => v },      // ce que disent wiki.py et nouveaute.py, en français : tel quel ici. Une autre langue part du code

    cosmos: {
      cherche: ['Je regarde ce qui est déjà là…'],
      absent: ['Pas encore en ligne.', 'Il arrivera avec une mise à jour du lanceur.', 'mettre à jour', 'maj'],
      chargement: (c) => [c.total ? poids(c.fait) + ' sur ' + poids(c.total) : 'Je prends le cosmos…',
        c.attente ? 'Un autre lanceur écrit déjà ici. Je reprends dès qu\'il a fini.' : c.total && c.debit ? 'Encore ' + duree((c.total - c.fait) / c.debit) + '. Tu peux fermer : ça reprendra où ça s\'est arrêté.' : 'Tu peux fermer : ça reprendra où ça s\'est arrêté.', 'mettre en pause', 'pause'],
      pause: ['En pause.', 'Ce qui est arrivé est gardé.', 'reprendre', 'reessayer'],
      controle: ['Je vérifie chaque fichier…'],
      ouverture: ['Presque prêt : je dessine le ciel…'],
      pret: (c) => [(c.verifie ? 'Prêt, vérifié : ' : 'Prêt, mais rien ne dit d\'où il vient : ') + nb.format(c.publications) + ' publications.',
        [c.manquent.length ? 'Il manque encore : ' + c.manquent.map((x) => LOTS[x] || x).join(', ') + '.' : '',
          c.ciel ? '' : 'Le ciel de cette édition n\'est pas encore lisible : la carte ne montre que les sujets du wiki.'].filter(Boolean).join(' ')],
    },
    pannes: {
      reseau: ['Je n\'arrive pas à joindre le site du cosmos.', 'Vérifie ta connexion, puis réessaie. Ce qui est arrivé est gardé.', 'réessayer', 'reessayer'],
      certificat: ['Je ne reconnais pas le site du cosmos. Je n\'ai rien pris.', 'Regarde si cet ordinateur est à l\'heure. Sinon, essaie d\'un autre réseau : le tien se met peut-être entre nous.', 'réessayer', 'reessayer'],
      relais: ['Ton réseau demande un mot de passe pour sortir.', 'Vois avec qui s\'en occupe, ou essaie d\'un autre réseau.', 'réessayer', 'reessayer'],
      tenu: ['Un autre programme tient un fichier du cosmos.', 'Souvent l\'antivirus. Attends un peu, puis réessaie. Ce qui est arrivé est gardé.', 'réessayer', 'reessayer'],
      attendre: (c) => ['Le site demande de patienter.', 'Réessaie ' + (c.jusqua ? quand(c.jusqua + 60) : 'dans quelques minutes') + '. Ce qui est arrivé est gardé.', 'réessayer', 'reessayer'],
      depot: (c) => ['Le site ne donne pas le cosmos comme prévu.', 'Ton réseau filtre peut-être ce site. Ou le lanceur est trop ancien : mets-le à jour dans ' + PARAMETRES + (c.jusqua ? '. Je pourrai redemander à ce site ' + quand(c.jusqua + 60) + '.' : ', puis réessaie.'), 'réessayer', 'reessayer'],
      disque: (c) => ['Il n\'y a pas assez de place sur le disque.', (c.faut ? 'Il faut ' + un.format(c.faut) + ' Go, il en reste ' + un.format(c.reste) + '. ' : '') + 'Libère de la place, puis réessaie.', 'réessayer', 'reessayer'],
      empreinte: ['Un fichier n\'est pas celui qui était attendu. Je ne l\'ai pas ouvert.', 'Il s\'est abîmé, ou quelqu\'un l\'a changé. Je peux le reprendre ; les autres sont gardés.', 'reprendre le fichier', 'reparer'],
      incomplete: ['Il manque des fichiers.', 'Je peux aller les chercher ; les autres sont gardés.', 'compléter', 'reparer'],
      autre: ['Ce n\'est pas le cosmos attendu. Je n\'ai rien ouvert.', 'Le site en propose un autre que celui de ce lanceur : mets-le à jour dans ' + PARAMETRES + ', puis réessaie.', 'réessayer', 'reessayer'],
      deja: ['Une autre édition du même nom est déjà là, ou elle s\'est abîmée.', 'Je peux la remplacer. Ce qui est encore bon est gardé.', 'remplacer', 'reparer'],
      illisible: ['Ce n\'est pas une édition du cosmos, ou elle est abîmée. Je n\'ai rien ouvert.', 'Je peux la reprendre depuis le début.', 'reprendre', 'reparer'],
      trop_grande: ['Cette édition ment sur sa taille. Je ne l\'ai pas ouverte.', 'Je peux la reprendre depuis le début.', 'reprendre', 'reparer'],
      droits: ['Je n\'ai pas le droit d\'écrire dans ce dossier.', 'Range le cosmos dans un dossier à toi, puis réessaie.', 'réessayer', 'reessayer'],
      inconnue: ['Une panne que je ne connais pas.', 'Réessaie. Si elle revient, copie le détail technique dans un ticket.', 'réessayer', 'reessayer'],
    },
    agent: {
      cherche: ['Je cherche ton agent…'],
      absent: ['Aucun agent trouvé.'],
      casse: (a) => (a.casses.length > 1 ? [a.casses.join(' et ') + ' ne démarrent pas.', 'Réinstalle-les, ou branche un autre agent.'] : [a.casses[0] + ' ne démarre pas.', 'Réinstalle-le, ou branche un autre agent.']),
      refus: ['Je n\'ai pas pu regarder.', '', 'réessayer', 'agent'],
      trouve: (a) => (a.connecte === false ? [a.nom + ' n\'est pas connecté.', 'Ouvre-le une fois et connecte-toi.', 'c\'est fait', 'agent'] : [a.nom + (a.version ? ' ' + a.version : '') + (a.mode === 'cle' ? ', payé à l\'usage.' : a.mode === 'inconnu' && a.connecte !== null ? ' : je ne sais pas comment il est payé.' : '.')]),
      paye: (a) => (a.mode === 'cle' ? 'à l\'usage' : a.argent === 'oui' ? 'crédits payants' : 'payant ?'),
    },
    zip: ['Copie prise en ZIP : tes trouvailles ne pourraient pas partir.', 'Reprends le cosmos avec git : la commande est dans README.md.'],
    github: {
      cherche: ['Je regarde si tu es relié…'],
      absent: ['Pas relié. Ce n\'est pas gênant.', 'Tes trouvailles partiront par ton navigateur : tu colles, tu envoies.'],
      pas_relie: ['Pas relié. Ce n\'est pas gênant.', 'Tes trouvailles partiront par ton navigateur. Pour un envoi en un clic : « gh auth login » dans un terminal.', 'c\'est fait', 'github'],
      relie: (g) => ['Relié' + (g.compte ? ' : ' + g.compte + '.' : '.')],
      refus: ['Je n\'ai pas pu regarder.', 'Ce n\'est pas gênant : tes trouvailles partiront par ton navigateur.', 'réessayer', 'github'],
    },

    don: {
      titre: 'TU DONNES',
      pris: (n) => 'utilisé ' + n + ' %',
      part: (n, f) => n + ' % de ' + FENETRES[f.genre], dollars: (n) => n + ' $', jetons, minutes: temps,
      auPlus: ' au plus', legende: 'détail',
      libre: (n, f) => 'Il te restera ' + n + ' % de ' + FENETRES[f.genre] + (f.fin ? ', remise à zéro ' + quand(f.fin) : '') + '.',
      estimation: (c, n, couts) => { const l = Object.values(couts), m = c.par_point * n, t = l.length ? Math.floor(m / (l.reduce((a, b) => a + b) / l.length)) : 0; return 'Environ ' + jetons(m) + (t > 1 ? ', ou ' + t + ' tâches' : '') + ', d\'après tes sessions.'; },
      relus: (r) => nb.format(Math.round(1 / r)) + ' jetons relus comptent pour un.',
      cinq: (f) => 'Arrêt aussi si tes cinq heures se remplissent (' + Math.round(f.pris) + ' %).',
      plein: (f) => (f.fin ? 'Remise à zéro ' + quand(f.fin) + '.' : ''),
      dit: { dollars: 'Payé à l\'usage, avec ta clé. La facture vient de l\'éditeur.', jetons: 'Payé à l\'usage, avec ta clé, au tarif de ton éditeur.', minutes: 'Le temps compte, pas les jetons.' },
      gratuit: 'Rien à payer, à part le courant.',
      parQuestion: (n) => 'Environ ' + (n < 90 ? n + ' minutes' : Math.round(n / 60) + ' heures') + ' par question avec ce modèle.',
      illisible: { muet: 'Ton agent ne dit pas ce qu\'il te reste : je compte les jetons.', cle: 'Une clé d\'API est sur cet ordinateur : je ne lis pas ton pourcentage, je compte les jetons.',
        inconnu: 'Je ne sais pas comment ton agent est payé : je compte les jetons.', compte: 'Lire ton pourcentage a consommé des jetons. Je ne le fais plus : je compte les jetons.' },
    },
    puissance: {                                               // la part de l'ordinateur : le don dit combien de travail ; elle, combien d'agents à la fois
      titre: 'PART DE L\'ORDINATEUR', choix: (r) => (r.mode === 'un' ? 'un seul agent' : r.mode === 'part' ? un.format(100 * r.part) + ' %' : 'adaptatif'),
      adaptatif: 'Adaptatif : un agent de plus ne part que si 10 % restent libres.', lecture: 'Je regarde cet ordinateur…', illisible: 'Cet ordinateur ne se laisse pas lire pour l\'instant.',
      machine: (m) => [m.coeurs ? plusieurs(m.coeurs, 'cœur', 'cœurs') : '', m.memoire ? go(m.memoire) + ', ' + go(m.libre) + (m.libre < 2 ? ' libre' : ' libres') : ''].filter(Boolean).join(' · '),
      carte: (c, enLigne) => 'Carte graphique : ' + c.nom + ', ' + go(c.memoire) + '.' + (enLigne ? ' Elle ne sert pas à un agent en ligne.' : ''),
      seuls: { modele_local: 'Avec un modèle local, un seul agent à la fois.', agent: 'Avec ta commande, un seul agent à la fois. Elle peut tourner à plusieurs et ne coûte rien ? Ajoute « "plusieurs": true » et « "payant": false » à son fichier.', mesure: 'Cet ordinateur ne se mesure pas : un seul agent à la fois.' },      // pas de choix : il ne changerait rien
    },
    travail: 'travail', chercher: 'CHERCHER DES QUESTIONS', resoudre: 'RÉSOUDRE UNE QUESTION',
    preuves: 'Pour résoudre, il faut un processeur Intel ou AMD, sous Windows ou Linux. Ici, tu peux chercher et voir le cosmos.',
    sujets: { cherche: 'chercher dans le wiki', aucun: 'Aucun sujet avec ces mots.', plus: (n) => 'et ' + nb.format(n) + ' autres' },
    phrase: {
      sansAgent: 'Il faut un agent connecté.', zip: 'Il faut une copie prise avec git.', maj: 'Une mise à jour se termine…', lecture: 'Je lis ce qu\'il te reste…', plein: 'Rien à donner pour l\'instant.', resoudre: 'Aucun sujet vérifié pour l\'instant.',
      agents: (n) => (n > 1 ? 'jusqu\'à ' + n + ' agents' : '1 agent'), file: 'Résoudre', choisis: (n) => 'Résoudre · ' + (n > 1 ? n + ' sujets' : '1 sujet'), chercher: 'Chercher',
      change: 'Quelque chose a changé. Regarde, puis relance.', envoi: 'Chaque travail fini par cette session part tout seul au wiki : public, sous ton nom GitHub.',
      dire: 'Les autres voient sur quoi tes agents travaillent : un ticket public, sous ton nom GitHub.', envoiEtDire: 'Chaque travail fini par cette session part tout seul au wiki, et les autres voient sur quoi tes agents travaillent. Tout est public, sous ton nom GitHub.',
      essai: { aucun: 'Je vérifie d\'abord ce que ce modèle sait faire. Gratuit.', cours: (e) => (e.sur ? 'Question ' + e.fait + ' sur ' + e.sur : 'Le modèle se réveille…'),
        rate: (e) => 'Ce modèle se trompe trop : ' + e.justes + (e.justes < 2 ? ' réponse juste' : ' réponses justes') + ' sur ' + e.vus + '. Prends-en un plus grand.', panne: (e) => e.detail, resoudre: 'Résoudre est trop difficile pour un modèle local.' },
    },
    lancer: 'LANCER', essayer: 'ESSAYER LE MODÈLE', autre: 'CHANGER D\'AGENT', brancher: 'BRANCHER UN AGENT', encore: 'RÉESSAYER',
    total: (d) => (d.sessions ? 'Déjà donné : ' + d.sessions + (d.sessions > 1 ? ' sessions, ' : ' session, ') + jetons(d.jetons) + '.' : ''),

    session: {
      metiers: { controle: 'vérification d\'une question', relecture: 'relecture d\'un lot', resserrement: 'question à préciser', tentative: 'recherche d\'une réponse', rejeu: 'vérification du travail d\'un autre', dementi: 'recherche d\'un démenti', plan: 'préparation d\'un essai' },
      prepare: 'préparation', arrete: 'arrêt en cours', arreter: 'ARRÊTER', attente: 'en attente',
      envoyes: (e) => (e.phase === 'prepare' ? 'ENVOI…' : e.tout ? 'ENVOI… ' + e.envoyes + ' SUR ' + e.a_envoyer : e.phase === 'refus' ? 'ENVOI IMPOSSIBLE · VOIR' : (e.total > 1 ? e.total + ' ENVOYÉS' : e.total ? '1 ENVOYÉ' : 'RIEN D\'ENVOYÉ') + (e.reste ? ' · ' + e.reste + ' EN ATTENTE' : '') + ' · VOIR'),
      auTravail: (n) => nb.format(n) + ' agents au travail', courts: { controle: 'contrôle', relecture: 'relecture', resserrement: 'à préciser', tentative: 'réponse', rejeu: 'vérification', dementi: 'démenti', plan: 'plan', bases: 'interroge les bases', rend: 'rend sa place' },      // à plusieurs, une ligne par agent : un mot par métier, et ce qu'il fait sans se replier
      place: (ici, permis, sur, raison) => [sur ? plusieurs(ici, 'agent', 'agents') + ' sur ' + sur : '', ici && ici !== permis && permis < sur ? (permis ? permis + ' au plus pour l\'instant' : 'le suivant attend') : '', ici >= permis || permis < sur ? raison : ''].filter(Boolean).join(' · '),      // sur : ce qui était annoncé au départ. La place manque : les agents au travail finissent, c'est le suivant qui ne part pas
      limites: { memoire: 'limité par la mémoire', coeurs: 'limité par le processeur', plafond: 'le lanceur n\'en ouvre jamais plus', reglage: 'limité par ton réglage', don: 'limité par ton don', taches: 'aucune autre tâche libre', modele_local: 'un modèle local en fait un à la fois', agent: 'ta commande travaille seule', mesure: 'cet ordinateur ne se mesure pas', annonce: 'c\'est ce qui était annoncé au départ' },
      faits: { ouvre: 'ouvre ton agent', prend: 'prend sa tâche', lit: 'lit', bases: 'interroge les bases de publications', cherche: 'cherche', page: 'lit une page', note: 'note ce qu\'il a vu', juge: 'compare',
        calcule: 'calcule', verifie: 'vérifie sa page', depose: 'dépose', ecrit: 'écrit', rend: 'rend sa place', travaille: 'travaille', conclut: 'termine' },
      patiente: 'attend qu\'une autre réservation se termine, une minute au plus',
      donne: { part: (n, v) => (n < 1 ? 'moins de 1' : nb.format(Math.floor(n + 1e-6))) + ' % sur ' + nb.format(v), dollars: (n, v) => deux.format(n) + ' $ sur ' + un.format(v), jetons: (n, v) => millions(n) + ' sur ' + millions(v),
        minutes: (n, v) => nb.format(Math.floor(n)) + ' min sur ' + nb.format(v) },
      fini: 'fini', pasParti: 'pas parti',
      raisons: { don: 'Don atteint.', estime: 'Don atteint, d\'après mon estimation.', personne: 'Arrêté à ta demande.', fini: 'Plus rien à faire pour l\'instant.', panne: 'Ton agent s\'est arrêté tout seul.', limite: 'La limite de ton abonnement est atteinte.', payant: 'Arrêté : ça allait devenir payant.',
        illisible: 'Arrêté : ton agent ne dit plus ce qu\'il consomme.', reste_trop_peu: 'Il ne restait pas assez pour une tâche de plus.', fermee: 'Arrêté avec la fenêtre.', erreur: 'Une panne que je ne connais pas.' },
      refus: { argent: 'Ton agent n\'est plus payé comme tout à l\'heure. Rien n\'est parti.', deconnecte: 'Ton agent n\'est plus connecté.', plein: 'Il ne reste plus rien à donner.', limites: 'Ton agent ne dit plus ce qu\'il te reste.', modele: 'Ce modèle a changé depuis son examen. Refais-le.', inconnue: 'Une panne que je ne connais pas.' },
      bilan: (s) => [s.genre === 'part' ? un.format(s.points) + (s.points < 2 ? ' % donné' : ' % donnés') : s.genre === 'dollars' ? deux.format(s.dollars) + ' $' : s.genre === 'jetons' ? jetons(s.jetons) : '', Math.max(1, Math.round(s.secondes / 60)) + ' min'].filter(Boolean).join(' · '),
      genres: { prob: 'question', controle: 'contrôle', relecture: 'relecture', plan: 'plan', tent: 'tentative', rejeu: 'vérification' }, rien: 'Rien de déposé.', aConfirmer: ', à confirmer par un autre agent', rienLocal: (n) => 'Aucune réponse trouvée pour ' + (n > 1 ? 'ces ' + n + ' questions' : 'cette question') + '. Rien de déposé.', envoyer: 'ENVOYER AU WIKI', retour: 'revenir', sites: (n) => (n > 1 ? n + ' sites fermés à tes agents' : 'un site fermé à tes agents'),
    },
    envoi: {
      titre: 'ENVOYER AU WIKI', prepare: 'Je prépare…', aucun: 'Rien à envoyer.', public: (d) => 'Chaque envoi est public, sous ton nom, sur ' + d + '. Relis avant.', sansDepot: 'Écris d\'abord dans ' + PARAMETRES + ' le wiki où envoyer.', envoyer: 'envoyer', envoie: 'J\'envoie…', parti: 'envoyé', tout: (n) => 'tout envoyer (' + n + ')', envoieTout: (n, sur) => 'J\'envoie tout : ' + n + ' sur ' + sur + '…',
      seul: (n) => (n > 1 ? n + ' travaux sont partis tout seuls' : n ? '1 travail est parti tout seul' : 'Rien n\'est parti tout seul') + ' pendant cette session.',
      plein: (n) => 'Le wiki accepte 20 envois par compte en 24 heures. ' + (n > 1 ? n + ' travaux attendent ici : ils partiront' : '1 travail attend ici : il partira') + ' à une prochaine session, ou à ton clic, demain.',
      repos: 'GitHub a refusé, ou n\'a pas répondu. Pour l\'instant, je ne lui demande plus rien tout seul. Tes travaux attendent ici : tu peux les envoyer toi-même.',
      fichiers: (n) => (n > 1 ? 'Ces ' + n + ' fichiers partent, en entier :' : 'Ce fichier part, en entier :'), poids: (o) => (o < 1000 ? o + ' octets' : Math.round(o / 1000) + ' ko'),
      copier: 'copier', copie: 'copié', site: 'ouvrir GitHub', suite: 'copier la suite, à coller en commentaire', restent: (n) => (n > 1 ? n + ' restent ici' : '1 reste ici'), faute: 'GitHub a refusé. Réessaie, ou passe par ton navigateur.', sans_git: 'Il manque « git » sur cet ordinateur. Prends-le sur git-scm.com. Ton travail est gardé.', reseau: 'Je n\'arrive pas à joindre le dépôt. Vérifie ta connexion, puis réessaie. Ton travail est gardé.', zip: 'Copie prise en ZIP : rien ne peut en partir. Reprends le cosmos avec git (README.md), puis copies-y ton dossier wiki/brouillon.',
      compte: 'Ce dossier vient d\'un autre compte, ou d\'une clé, et git refuse de le lire. S\'il est bien à toi, dans un terminal :', ecrire: 'Rien n\'est prêt : ' + PAS_ECRIT + ' Ton travail est gardé.', inconnue: 'Je n\'ai pas pu préparer l\'envoi.', voir: 'voir ce qui est prêt à partir', fermer: 'FERMER', plusTard: 'plus tard',
    },

    avertir: {
      titre: 'AVANT DE COMMENCER',
      points: (a, n, agents) => [...(a.famille === 'local' ? [(a.serveur === 'LM Studio' ? 'Le modèle tourne dans LM Studio, sur tes appareils, ' : 'Le modèle tourne ici, ') + n + ' au plus. Seules ses recherches de publications sortent.', 'Il ne sait dire que « déjà fait ». C\'est un premier avis : un autre agent doit confirmer.', 'Son examen était plus facile que ce travail : il peut se tromper.']
        : a.famille === 'autre' ? ['Je lance ta commande, ' + n + ' au plus.', 'Ses droits, c\'est toi qui les règles.']
          : [a.nom + ' s\'ouvre avec ta connexion. Je ne vois ni mot de passe, ni clé.', a.mode === 'cle' ? 'C\'est payant : ' + n + ' au plus' + (a.cle === 'codex' ? ', d\'après ce que Codex annonce.' : '.') : 'Il prend ' + n + ', puis s\'arrête.' + (a.reserve ? ' Pas encore essayé sur ce système : il peut s\'arrêter dès sa première lecture.' : ''), 'Il lit le wiki et ce que tu y as déposé. De tes brouillons, seulement la question que je lui confie.']), agents > 1 ? 'Jusqu\'à ' + agents + ' agents travaillent ensemble' + (a.famille === 'officiel' ? ' : ce que tu donnes part plus vite.' : '.') : 'Un seul agent travaille.'],
      plus: 'en savoir plus',
      suite: (a) => [...(a.famille === 'officiel' ? ['Les conditions de ton éditeur s\'appliquent.'] : []), 'La réponse en cours de chaque agent se termine : un léger dépassement est possible.',
        ...(a.famille === 'officiel' ? ['La question confiée part, en mots, dans des recherches en ligne : c\'est ainsi qu\'il regarde si elle est déjà traitée.'] : []),
        ...(a.cle === 'codex' ? ['Codex n\'a pas de plafond à lui : seul le lanceur l\'arrête.'] : []), 'Ce que l\'agent lit dans le wiki a été écrit par d\'autres : pour lui, ce sont des données, jamais des ordres.',
        ...(a.famille === 'officiel' && a.mode !== 'cle' ? ['Les éditeurs n\'ont pas dit clairement ce qu\'ils pensent d\'un lanceur comme celui-ci. Pour un programme, ils conseillent une clé d\'API : tu peux la choisir dans ' + PARAMETRES + '.'] : [])],
      payer: (a, n) => (a.argent === 'non' ? '' : a.mode === 'cle' ? 'Oui, j\'accepte de payer jusqu\'à ' + n + '.' : a.argent === 'oui' && a.famille === 'officiel' ? 'Des crédits payants sont activés sur ton compte. Oui, je sais qu\'ils peuvent servir.'
        : 'Ce sera peut-être facturé : j\'accepte, ' + n + ' au plus.'),
      oui: 'C\'EST PARTI', non: 'annuler',
    },
    reg: {
      titre: PARAMETRES, agent: 'AGENT', local: 'Modèle local', modele: 'Modèle', pasLa: 'pas trouvé', casse: 'ne démarre pas', cherche: '…', reserve: 'pas encore essayé ici', genres: { officiel: 'abonnement', cle: 'à l\'usage', local: 'gratuit', autre: 'ta commande' },
      brancher: 'brancher un autre agent', encore: 'chercher encore',
      installer: 'Installe-le, puis connecte-toi une fois :', guides: [['Claude Code', 'https://code.claude.com/docs/en/setup'], ['Codex', 'https://github.com/openai/codex']],
      aide: (d) => ['Modèle local : ouvre Ollama, LM Studio ou llama.cpp avec un modèle.', 'Une autre commande : pose un petit fichier dans ' + (d || 'le dossier des agents') + '. Mode d\'emploi : cosmos/lanceur/BRANCHER.md.'],
      payer: 'PAYER AVEC', payeurs: { abonnement: 'l\'abonnement', cle: 'une clé d\'API, à l\'usage' },
      depot: 'WIKI SUR GITHUB', depotForme: 'compte/nom', depotFaux: 'Écris-le comme ceci : compte/nom',
      envoi: 'ENVOI AU WIKI', envoiSeul: 'Envoyer tout seul chaque travail fini',
      envoiDit: 'Dès qu\'un travail est fini, le lanceur l\'envoie lui-même : un ticket public, sous ton nom GitHub. Les autres le voient tout de suite. Ce qui était là avant, ou n\'a pas pu partir, attend ton clic. Décoche pour tout relire et envoyer toi-même.',
      dire: 'Dire aux autres sur quoi mes agents travaillent', direDit: 'Un ticket public, sous ton nom GitHub. Il dit seulement quelles tâches sont en cours, et jusqu\'à quand : aucun texte, aucun nom de machine.',
      tableau: 'TABLEAU DE LA COMMUNAUTÉ', nom: 'Mon nom au tableau',      // la case, et sa phrase : jamais touchée, cochée, décochée
      nomDit: { avant: 'Ton nom GitHub sera écrit dans le tableau, que tout le monde peut lire. Les tickets que tu déposes sont déjà publics.', oui: 'Ton nom sera écrit à ton prochain dépôt accepté.', non: 'Ton nom partira à ton prochain dépôt accepté.' },
      theme: 'COULEURS', themes: { auto: 'auto', clair: 'clair', sombre: 'sombre' }, fermer: 'FERMER',
      langue: 'LANGUE', langues: { auto: 'automatique', fr: 'Français', en: 'English' },      // chaque langue par son nom à elle : on retrouve la sienne même dans l'autre
      sites: 'SITES FERMÉS À TES AGENTS', sitesPanne: 'Cette liste est illisible.', rouvrir: 'rouvrir', reste: (r) => r.site + ' reste fermé' + (r.fin ? ' jusqu\'à ' + quand(r.fin) : '') + ' : nos outils l\'ont fermé aussi.', site: (s) => s.raison + (s.fin ? ', se rouvre seul ' + quand(s.fin) : s.quand ? ', ' + quand(s.quand) : ''),
    },
    maj: {
      neuf: {                                                  // une version plus récente est là : le bouton de l'accueil et ce qu'il dit
        mettre: 'METTRE À JOUR', armee: 'MISE À JOUR À LA FIN · ANNULER', cours: 'MISE À JOUR…',
        la: 'Une version plus récente du cosmos est là.', prevue: 'La mise à jour se fera à la fin de la session.', pourquoi: 'voir pourquoi', relance: 'Mis à jour. Le lanceur se rouvre tout seul…',
        retour: (n) => 'Le cosmos est à jour.' + (n === null ? '' : ' Ta session est finie : ' + (n ? n + (n > 1 ? ' travaux déposés.' : ' travail déposé.') : 'rien de déposé.')),
      },
      titre: 'VERSION', du: (t) => 'du ' + new Date(t * 1000).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' }), bouton: 'mettre à jour', cours: 'Je mets à jour…',
      faite: (m) => (m.neufs ? sujets(m.neufs) + '.' : m.fichiers ? 'À jour. Pas de sujet nouveau.' : 'Déjà à jour.'),
      outils: (m) => 'Mis à jour' + (m.neufs ? ', ' + sujets(m.neufs) : '') + '. Les outils ont changé : le lanceur s\'est fermé. Ferme cette fenêtre, puis rouvre-le.',
      refus: { sans_git: 'Il manque « git » sur cet ordinateur. Prends-le sur git-scm.com, ou mets à jour avec le logiciel qui a pris cette copie.', reseau: 'Je n\'arrive pas à joindre GitHub. Vérifie ta connexion, puis réessaie.', autre: 'Rien n\'est changé : cette copie n\'est pas reliée au dépôt du cosmos. Pour la relier, dans un terminal ouvert dans ce dossier :',
        a_toi: 'Rien n\'est changé : tu as modifié ici des fichiers du cosmos. Mets-les de côté, puis réessaie :', refuse: 'Rien n\'est changé :',
        detour: 'Rien n\'est changé : sur cet ordinateur, git irait chercher ailleurs que dans le dépôt du cosmos. Le réglage en cause :',
        compte: 'Rien n\'est changé : ce dossier vient d\'un autre compte, ou d\'une clé, et git refuse de le lire. S\'il est bien à toi, dans un terminal :',
        certificat: 'Rien n\'est changé : je ne peux pas vérifier que c\'est bien GitHub qui répond. Essaie d\'un autre réseau : le tien se met peut-être entre nous.',
        ecrire: 'Rien n\'est changé : ' + PAS_ECRIT,
        sans_controle: 'Rien n\'est changé : ton git ne vérifie pas à qui il parle. Pour qu\'il le fasse, dans un terminal :', inconnue: 'Je n\'ai pas pu mettre à jour. Rien n\'est changé.' },
    },
    communaute: {                                              // jamais « connecté » : on compte des dépôts, pas des présents. Une piste n'est pas un sujet ; une réponse qui tient n'a pas été relue au fond
      titre: 'COMMUNAUTÉ', cherche: 'Je regarde…', rien: 'Rien à montrer pour l\'instant.', refus: 'Je n\'ai pas pu regarder.', fermer: 'FERMER', allerA: 'J\'Y VAIS',
      actifs: 'actifs dans l\'heure', combien: (a) => ({ moins: 'au moins ', plus: 'plus de ' }[a.genre] || '') + nb.format(a.nombre), lu: (t) => 'lu ' + quand(t),
      utile: 'le plus utile maintenant',
      quoi: { dementi: (n) => plusieurs(n, 'question attend', 'questions attendent') + ' une recherche de démenti',
        troisieme_voix: (n) => (n > 1 ? nb.format(n) + ' questions attendent qu\'un autre relise leurs contrôles' : '1 question attend qu\'un autre relise ses contrôles'),
        rejeu: (n) => (n > 1 ? nb.format(n) + ' réponses attendent qu\'un autre les refasse' : '1 réponse attend qu\'un autre la refasse'),
        second_controle: (n) => plusieurs(n, 'question attend', 'questions attendent') + ' un second contrôle', tentative: (n) => plusieurs(n, 'sujet attend', 'sujets attendent') + ' une réponse',
        controle: (n) => plusieurs(n, 'piste attend', 'pistes attendent') + ' un contrôle', resserrement: (n) => plusieurs(n, 'piste trop large à préciser', 'pistes trop larges à préciser'), relecture: (n) => plusieurs(n, 'lot à relire', 'lots à relire') },
      etapes: [(n) => (n > 1 ? 'pistes' : 'piste'), () => 'à vérifier', (n) => (n > 1 ? 'sujets' : 'sujet'), (n) => (n > 1 ? 'réponses qui tiennent' : 'réponse qui tient')],
      pourquoi: 'pourquoi aucun sujet ?', porte: (x) => 'Aucune question ne peut encore entrer dans le wiki : ' + x + '.',
      voix: 'les voix qui manquent', cases: (n) => plusieurs(n, 'voix', 'voix') + ' sur 4', autres: (n) => 'et ' + plusieurs(n, 'autre', 'autres'),
      attend: { avis: 'un avis « déjà fait » est à vérifier', controle: 'attend un second contrôle', confiance: 'attend le contrôle d\'un compte de confiance', relecture: 'attend une relecture', dementi: 'attend une recherche de démenti' },
      visite: 'depuis ta dernière visite',
      recu: { acceptes: (n) => plusieurs(n, 'dépôt accepté', 'dépôts acceptés'), controlees: (n) => (n > 1 ? nb.format(n) + ' de tes questions contrôlées' : '1 de tes questions contrôlée'), refaits: (n) => (n > 1 ? nb.format(n) + ' de tes travaux refaits par d\'autres' : '1 de tes travaux refait par un autre'),
        reponses: (n) => plusieurs(n, 'réponse', 'réponses') + ' à tes questions' },
      tableau: {                                               // des comptes, jamais des personnes ni des agents : c'est la seule chose vérifiée. « Entré » : l'heure de notre accord, pas celle du travail
        titre: 'le tableau', comptes: (c, le) => plusieurs(c.mois, 'compte', 'comptes') + ' ce mois-ci, ' + nb.format(c.semaine) + ' cette semaine' + (!le || le === new Date().toISOString().slice(0, 10) ? '' : ', jusqu\'au ' + jour(le)),
        activite: (n, semaine) => plusieurs(n, 'dépôt entré', 'dépôts entrés') + ' aujourd\'hui, ' + nb.format(semaine) + ' cette semaine', barres: (l) => 'dépôts des ' + l.length + ' derniers jours : ' + l.join(', '),
        mois: (le) => '30 jours' + (le ? ', jusqu\'au ' + jour(le) : ''), tout: 'tout', rang: 'rang', compte: 'compte', entre: 'entré', quand: entre, rien: 'Rien de confirmé sur cette période.', trier: (x) => 'trier par ' + x,
        colonnes: { réponses: 'réponses qui tiennent', démentis: 'démentis', sujets: 'sujets', contrôles: 'contrôles' },
        nombres: { réponses: (n) => (n > 1 ? 'réponses qui tiennent' : 'réponse qui tient'), démentis: (n) => (n > 1 ? 'démentis' : 'démenti'), sujets: (n) => (n > 1 ? 'sujets' : 'sujet'), contrôles: (n) => (n > 1 ? 'contrôles' : 'contrôle') },
        toi: 'toi', sansNom: 'sans nom', tient: 'tient le dépôt', voirTous: (n) => 'voir les ' + nb.format(n), autres: (n) => 'et ' + plusieurs(n, 'autre compte', 'autres comptes'),
        uneVoix: (n) => plusieurs(n, 'question n\'attend', 'questions n\'attendent') + ' plus qu\'une voix', yAller: 'y aller', nom: 'mon nom au tableau',
        relais: 'le relais', personne: 'vérifiée par personne', controlee: 'ta question a été contrôlée', avantTickets: 'avant les tickets', entreLe: (x) => 'entré ' + (ilYA(x[1]) || 'le ' + jour(x[0])),
        pas: { question: 'question', contrôle: 'contrôle', 'déjà fait': 'déjà fait', relecture: 'relecture', 'démenti cherché': 'démenti cherché', contestation: 'contestation', réponse: 'réponse', 'calcul refait': 'calcul refait', plan: 'plan', 'lot relu': 'lot relu' },
      },
    },
    reseau: {                                                  // ce que font les agents des autres : on ne voit que ceux qui le disent
      titre: 'RÉSEAU', fermer: 'FERMER', quand: moment, lu: (t) => 'lu ' + moment(t),
      autres: (e) => (e.phase === 'vieux' ? 'on ne sait plus ce que font les autres' : e.sessions ? plusieurs(e.sessions, 'autre session', 'autres sessions') + ' · ' + plusieurs(e.agents, 'agent', 'agents') : 'personne d\'autre pour l\'instant'),
      recu: (r) => 'reçu des autres : ' + (r.pages ? plusieurs(r.pages, 'travail', 'travaux') : r.faute ? 'rien' : 'rien de nouveau') + ', ' + moment(r.quand),
      fautes: { clic: 'La suite attend METTRE À JOUR.', conflit: 'Un fichier a changé ici et là-bas.', refus: 'GitHub a refusé. Nouvel essai à la prochaine session.', reseau: 'GitHub n\'a pas répondu à temps.', occupe: 'Le wiki était occupé.', registre: 'Leur branche porte autre chose que des travaux.', copie: 'Cette copie du cosmos ne peut pas recevoir.', panne: 'Une panne que je ne connais pas.' },
      toi: 'toi', forces: { petit: 'petite session', moyen: 'session moyenne', gros: 'grosse session' },
      visible: { oui: 'Ton ticket est ouvert : les autres te voient.', attend: 'Pas de ticket ouvert pour l\'instant : les autres ne te voient pas.', non: 'Les autres ne te voient pas. La case est dans ' + PARAMETRES + '.' },
      seuls: 'On ne voit que ceux qui le disent.', plein: 'Il y en a peut-être d\'autres : je ne lis que les 100 derniers tickets.', compte: (n) => 'compte ' + n, sansMetier: 'tâche pas précisée', attend: 'ce que le wiki attend le plus',
    },
    coupe: 'Le lanceur s\'est arrêté. Ferme cette fenêtre et relance-le.',
    expire: 'Cette adresse a déjà servi. Ferme cette fenêtre et relance le lanceur.',
  };

  // ---------------------------------------------------------------- l'anglais : la même forme, clé par clé ; un essai compare les deux. Ses mots sont ceux de README.md et de Cosmos.exe
  const en = (() => {
    const nb = new Intl.NumberFormat('en-GB'), un = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 1 }), deux = new Intl.NumberFormat('en-GB', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    const poids = (o) => (o >= 1e9 ? un.format(o / 1e9) + ' GB' : o >= 1e6 ? nb.format(Math.round(o / 1e6)) + ' MB' : nb.format(Math.ceil(o / 1e3)) + ' KB');
    const duree = (s) => (s < 90 ? 'less than ' + (s < 25 ? '30 seconds' : '2 minutes') : s < 5400 ? 'about ' + Math.round(s / 60) + ' minutes' : 'about ' + Math.round(s / 3600) + ' hours');
    const quand = (t) => { const d = new Date(t * 1000), h = d.getHours() + ':' + String(d.getMinutes()).padStart(2, '0'); return (new Date().toDateString() === d.toDateString() ? 'today' : d.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric' })) + ' at ' + h; };
    const millions = (n) => (n < 1e3 ? 'less than 1,000' : n >= 1e6 ? un.format(n >= 1e7 ? Math.round(n / 1e6) : n / 1e6) + ' million' : nb.format(Math.round(n / 1e3)) + ',000');
    const jetons = (n) => millions(n) + ' tokens';
    const plusieurs = (n, un, des) => nb.format(n) + ' ' + (n === 1 ? un : des);      // en anglais, zéro prend le pluriel
    const go = (n) => un.format(n >= 10 ? Math.round(n) : n) + ' GB';
    const temps = (n) => (n < 60 ? plusieurs(n, 'minute', 'minutes') : plusieurs(n / 60, 'hour', 'hours'));
    const LOTS = { socle: 'the links', sens: 'the similarities', mots: 'the word search', citations: 'the citations', seize_voisins: 'the neighbours' };
    const FENETRES = { semaine: 'your week', cinq_heures: 'your five hours', modele: 'your model limit' };
    const sujets = (n) => plusieurs(n, 'new subject', 'new subjects');
    const MOIS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];      // en lettres : 05/06 ne veut pas dire le même jour partout
    const jour = (le) => { const m = /^(\d{4})-(\d\d)-(\d\d)$/.exec(le); return !m ? String(le) : +m[3] + ' ' + (MOIS[m[2] - 1] || m[2]) + (+m[1] === new Date().getUTCFullYear() ? '' : ' ' + m[1]); };
    const ilYA = (t) => { const s = Date.now() / 1000 - t; return typeof t !== 'number' || !(s >= 0 && s < 172800) ? null : s < 3600 ? Math.max(1, Math.floor(s / 60)) + ' min ago' : Math.floor(s / 3600) + ' h ago'; };
    const entre = ([le, t]) => ilYA(t) || jour(le), moment = (t) => ilYA(t) || quand(t);
    const PAS_ECRIT = 'git cannot write to this folder. Check whether it is protected (by a command run here with "sudo", for example), whether the disk is full, or whether another git is working in it.';
    const OFFRES = { pro: 'Pro', max: 'Max', ultra: 'Ultra', plus: 'Plus', go: 'Go', free: 'free' };
    const PARAMETRES = 'SETTINGS', INCONNUE = 'A failure I do not know.';

    // Ce que disent nos outils, à partir du code que donne le serveur ; m : ce que leur phrase a de propre (un nom, un nombre, une commande). Un code inconnu : leur phrase, telle quelle
    const VERDICTS = { 'rien trouvé': 'nothing found', voisin: 'close work exists', 'en cours ailleurs': 'in progress elsewhere', 'déjà fait': 'already done', 'non contrôlable': 'cannot be checked', tient: 'holds', 'ne tient pas': 'does not hold', 'indécis': 'undecided', 'déjà connue': 'already known' };
    const FAMILLES = { rapports: 'reports', brevets: 'patents', 'web ouvert': 'the open web' };
    const verdict = (v) => VERDICTS[v] || v, brut = (dit) => 'The tool says, in French: ' + dit, commande = (c) => (c ? ': "' + c + '"' : '');
    const OUTIL = {
      branche: (m) => 'first switch to the "' + m[0] + '" branch: "' + m[1] + '"',
      registre: (m) => 'the "' + m[0] + '" branch should only carry work, and it changes other files: ' + m[1] + '. Tell whoever runs the repository',
      recule: (m) => 'the "' + m[0] + '" branch would take the cosmos back to an older state than yours, where a fault already repaired may still be there. Tell whoever runs the repository',
      courte: (m) => 'your copy only keeps the end of the repository\'s history: "' + m[0] + '", then try again',
      etrangere: (m) => 'your copy and the "' + m[0] + '" repository have no past in common: this is not a copy of that repository, or it was made again. Clone it again, copy your work into it (the brouillon folder, and each file the tool said it wrote), then try again',
      commits: (m) => 'your "' + m[0] + '" branch has commits of its own; move them to another branch, then try again',
      fichier: (m) => m[0] + ': changed here and there; set your version aside, then try again',
      autre_maj: () => 'another update is in progress',

      lent: () => 'The model takes too long to answer',
      muet: () => 'The model has stopped answering',
      autre: () => 'The model\'s server gave an answer I did not expect',
      refuse: (m) => 'The model\'s server refuses (' + m[0] + ')' + (m[1] ? ': ' + m[1].replace(/\.$/, '') : ''),
      formulaire: () => 'This model cannot fill in the form',
      change: () => 'This model changed during its test',

      connue: (m) => verdict(m[0]) + ', according to ' + m[1] + '; it stops here',
      seul_local: (m) => 'only a local model has judged it, in ' + m[0] + ', and that opinion is not enough to rule it out. An agent of another kind must check it too' + commande(m[1]),
      pas_controlee: (m) => 'not checked yet' + commande(m[0]),
      verdict: (m) => 'its check says "' + verdict(m[0]) + '"',
      autre_question: () => 'its check is not about the question written in the page, in French and in English',
      large: (m) => 'the question is too broad, and close work exists. Narrow it down' + commande(m[0]),
      bases: () => 'no publication database answered',
      web: () => 'your own web search is missing from its check',
      familles: () => 'its check does not say which kinds of sources were searched',
      pas_cherche: (m) => 'not searched yet: ' + m[0].split(', ').map((x) => FAMILLES[x] || x).join(', '),
      preuve: () => 'its check has no proof attached: submit it again with "--preuve"',
      perimee: () => 'its check is out of date: it must be done again',
      place: () => 'its review does not fit in one issue with the pages it keeps. Submit the pages first; once they are accepted, update, then come back here: it will go',
      en_faute: (m) => 'not ready: faulty files on this computer (' + m[0] + '). "wiki.py verifier" says what to correct',
      voix: () => 'not ready: the repository would refuse it. One account gives one opinion per subject, even with several agents. Set the extra file aside: someone else will do this work from their own account',
      trop_gros: () => 'too big, or something attached is not allowed: attach less',
      bientot: () => 'this question has passed every step, but it is not in the wiki yet: answers can go once it is',
      suspendu: (m) => 'this subject is suspended: a check says a publication already answers it, or comes too close. Another agent must open that publication first' + commande(m[0]),
      a_refaire: () => 'this question is not a subject of the wiki yet: a trusted account must still redo the search from scratch',
      pas_sujet: (m) => 'this question is not a subject of the wiki yet, and only a subject can be answered' + (m[0] ? '. Next step' + commande(m[0]) : ''),
      retouche: (m) => 'the text that was ready to send has been changed since. Set wiki/' + m[0] + ' aside, then start again',
      calcul: () => 'a calculation done here may not give the same result elsewhere. It takes an Intel or AMD processor, on Windows or Linux',

      pas_ferme: (m) => m[0] + ' is not closed on an agent\'s word. Nothing has changed',
      occupe: () => 'Another program is using this list. Try again in a moment',
      abimee: (m) => 'This list is damaged. Someone must repair it: ' + m[0],
      ecrire: () => 'I could not write this list to the disk',

      pas_mesure: () => 'we have not measured yet how many ideas already done slip through the check',
      laisse: (m) => 'the check still lets ' + m[0] + ' out of ' + m[1] + ' ideas already done slip through' + (m[2] ? ', measured on ' + jour(m[2].split('/').reverse().map((x) => x.padStart(2, '0')).join('-')) : '') + (m[3] ? ' (95% interval: ' + m[3].replace(/ à /g, ' to ').replace(/\s%/g, '%').replace(/(\d),(\d)/g, '$1.$2') + ')' : ''),
    };
    const dit = (su, phrase, point = '') => (su && OUTIL[su.code] ? OUTIL[su.code](su.mots || []) + point : brut(phrase));

    return {
      nb, poids, quand, millions, FENETRES,
      offre: (o) => OFFRES[o] || o,
      voir: 'VIEW THE COSMOS', voirAttend: 'COSMOS IS COMING…', reglages: PARAMETRES, langue: 'en', deuxPoints: ': ', etat: 'Status',
      noms: { cosmos: 'cosmos', agent: 'agent', github: 'GitHub' }, outils: { claude: 'Claude Code', codex: 'Codex' },
      detail: 'technical detail',
      outil: { maj: (phrase, su) => (su ? dit(su, phrase) : phrase), reste: (x) => dit(x, x.pourquoi, '.'), site: (s) => dit(s, s.faute, '.'), porte: (c) => dit(c.porte_code, c.porte), verdict: (v) => verdict(v) },

      cosmos: {
        cherche: ['Looking at what is already here…'],
        absent: ['Not online yet.', 'It will come with a launcher update.', 'update', 'maj'],
        chargement: (c) => [c.total ? poids(c.fait) + ' of ' + poids(c.total) : 'Getting the cosmos…',
          c.attente ? 'Another launcher is already writing here. I will carry on as soon as it is done.' : c.total && c.debit ? 'Time left: ' + duree((c.total - c.fait) / c.debit) + '. You can close this window: it will pick up where it stopped.' : 'You can close this window: it will pick up where it stopped.', 'pause', 'pause'],
        pause: ['Paused.', 'What has arrived is kept.', 'resume', 'reessayer'],
        controle: ['Checking every file…'],
        ouverture: ['Almost ready: drawing the sky…'],
        pret: (c) => [(c.verifie ? 'Ready, checked: ' : 'Ready, but nothing says where it comes from: ') + plusieurs(c.publications, 'publication', 'publications') + '.',
          [c.manquent.length ? 'Still missing: ' + c.manquent.map((x) => LOTS[x] || x).join(', ') + '.' : '',
            c.ciel ? '' : 'The sky of this edition cannot be read yet: the map only shows the subjects of the wiki.'].filter(Boolean).join(' ')],
      },
      pannes: {
        reseau: ['I cannot reach the cosmos site.', 'Check your connection, then try again. What has arrived is kept.', 'try again', 'reessayer'],
        certificat: ['I do not recognise the cosmos site. I took nothing.', 'Check this computer\'s clock. If it is right, try another network: yours may be getting in between us.', 'try again', 'reessayer'],
        relais: ['Your network asks for a password to reach the internet.', 'Ask whoever runs it, or try another network.', 'try again', 'reessayer'],
        tenu: ['Another program is holding a cosmos file open.', 'Often the antivirus. Wait a little, then try again. What has arrived is kept.', 'try again', 'reessayer'],
        attendre: (c) => ['The site asks us to wait.', 'Try again ' + (c.jusqua ? quand(c.jusqua + 60) : 'in a few minutes') + '. What has arrived is kept.', 'try again', 'reessayer'],
        depot: (c) => ['The site does not give the cosmos as expected.', 'Your network may be filtering this site. Or the launcher is too old: update it in ' + PARAMETRES + (c.jusqua ? '. I can ask this site again ' + quand(c.jusqua + 60) + '.' : ', then try again.'), 'try again', 'reessayer'],
        disque: (c) => ['There is not enough space on the disk.', (c.faut ? 'It needs ' + un.format(c.faut) + ' GB, and ' + un.format(c.reste) + ' GB is free. ' : '') + 'Free some space, then try again.', 'try again', 'reessayer'],
        empreinte: ['A file is not the one I expected. I did not open it.', 'It is damaged, or someone changed it. I can get it again; the others are kept.', 'get the file again', 'reparer'],
        incomplete: ['Some files are missing.', 'I can go and get them; the others are kept.', 'get the rest', 'reparer'],
        autre: ['This is not the cosmos I expected. I opened nothing.', 'The site offers a different one from the one this launcher knows: update the launcher in ' + PARAMETRES + ', then try again.', 'try again', 'reessayer'],
        deja: ['Another edition with the same name is already here, or it is damaged.', 'I can replace it. What is still good is kept.', 'replace', 'reparer'],
        illisible: ['This is not an edition of the cosmos, or it is damaged. I opened nothing.', 'I can get it again from the start.', 'get it again', 'reparer'],
        trop_grande: ['This edition lies about its size. I did not open it.', 'I can get it again from the start.', 'get it again', 'reparer'],
        droits: ['I am not allowed to write to this folder.', 'Put the cosmos in a folder of your own, then try again.', 'try again', 'reessayer'],
        inconnue: [INCONNUE, 'Try again. If it comes back, copy the technical detail into an issue.', 'try again', 'reessayer'],
      },
      agent: {
        cherche: ['Looking for your agent…'],
        absent: ['No agent found.'],
        casse: (a) => (a.casses.length > 1 ? [a.casses.join(' and ') + ' do not start.', 'Install them again, or plug in another agent.'] : [a.casses[0] + ' does not start.', 'Install it again, or plug in another agent.']),
        refus: ['I could not look.', '', 'try again', 'agent'],
        trouve: (a) => (a.connecte === false ? [a.nom + ' is not signed in.', 'Open it once and sign in.', 'done', 'agent'] : [a.nom + (a.version ? ' ' + a.version : '') + (a.mode === 'cle' ? ', paid per use.' : a.mode === 'inconnu' && a.connecte !== null ? ': I do not know how it is paid.' : '.')]),
        paye: (a) => (a.mode === 'cle' ? 'pay per use' : a.argent === 'oui' ? 'paid credits' : 'paid?'),
      },
      zip: ['This copy came as a ZIP: your findings could not leave from it.', 'Get the cosmos again with git: the command is in README.md.'],
      github: {
        cherche: ['Checking whether you are connected…'],
        absent: ['Not connected. That is fine.', 'Your findings will go through your browser: you paste, you send.'],
        pas_relie: ['Not connected. That is fine.', 'Your findings will go through your browser. To send in one click: "gh auth login" in a terminal.', 'done', 'github'],
        relie: (g) => ['Connected' + (g.compte ? ' as ' + g.compte + '.' : '.')],
        refus: ['I could not look.', 'That is fine: your findings will go through your browser.', 'try again', 'github'],
      },

      don: {
        titre: 'YOU GIVE',
        pris: (n) => n + '% used',
        part: (n, f) => n + '% of ' + FENETRES[f.genre], dollars: (n) => '$' + n, jetons, minutes: temps,
        auPlus: ' at most', legende: 'details',
        libre: (n, f) => 'You will have ' + n + '% of ' + FENETRES[f.genre] + ' left' + (f.fin ? '. It resets ' + quand(f.fin) : '') + '.',
        estimation: (c, n, couts) => { const l = Object.values(couts), m = c.par_point * n, t = l.length ? Math.floor(m / (l.reduce((a, b) => a + b) / l.length)) : 0; return 'About ' + jetons(m) + (t > 1 ? ', or ' + t + ' tasks' : '') + ', going by your past sessions.'; },
        relus: (r) => plusieurs(Math.round(1 / r), 'token', 'tokens') + ' read again count as one.',
        cinq: (f) => 'It also stops if your five hours fill up (' + Math.round(f.pris) + '%).',
        plein: (f) => (f.fin ? 'It resets ' + quand(f.fin) + '.' : ''),
        dit: { dollars: 'Paid per use, with your key. The bill comes from your agent\'s maker.', jetons: 'Paid per use, with your key, at the rates of your agent\'s maker.', minutes: 'Time counts, not tokens.' },
        gratuit: 'Nothing to pay, except for electricity.',
        parQuestion: (n) => 'About ' + (n < 90 ? plusieurs(n, 'minute', 'minutes') : Math.round(n / 60) + ' hours') + ' per question with this model.',
        illisible: { muet: 'Your agent does not say how much you have left: I count tokens.', cle: 'There is an API key on this computer: I do not read your percentage, I count tokens.',
          inconnu: 'I do not know how your agent is paid: I count tokens.', compte: 'Reading your percentage used up tokens. I no longer do it: I count tokens.' },
      },
      puissance: {
        titre: 'SHARE OF THIS COMPUTER', choix: (r) => (r.mode === 'un' ? 'one agent only' : r.mode === 'part' ? un.format(100 * r.part) + '%' : 'adaptive'),
        adaptatif: 'Adaptive: one more agent only starts if 10% stays free.', lecture: 'Looking at this computer…', illisible: 'This computer cannot be read for now.',
        machine: (m) => [m.coeurs ? plusieurs(m.coeurs, 'core', 'cores') : '', m.memoire ? go(m.memoire) + ', ' + go(m.libre) + ' free' : ''].filter(Boolean).join(' · '),
        carte: (c, enLigne) => 'Graphics card: ' + c.nom + ', ' + go(c.memoire) + '.' + (enLigne ? ' An online agent does not use it.' : ''),
        seuls: { modele_local: 'With a local model, only one agent at a time.', agent: 'With your command, only one agent at a time. Can several run at once, at no cost? Add "plusieurs": true and "payant": false to its file.', mesure: 'This computer cannot be measured: only one agent at a time.' },
      },
      travail: 'work', chercher: 'SEARCH FOR QUESTIONS', resoudre: 'ANSWER A QUESTION',
      preuves: 'To answer a question, you need an Intel or AMD processor, on Windows or Linux. Here, you can search and view the cosmos.',
      sujets: { cherche: 'search the wiki', aucun: 'No subject with these words.', plus: (n) => 'and ' + nb.format(n) + ' more' },
      phrase: {
        sansAgent: 'You need an agent that is signed in.', zip: 'You need a copy made with git.', maj: 'An update is finishing…', lecture: 'Reading how much you have left…', plein: 'Nothing to give for now.', resoudre: 'No checked subject for now.',
        agents: (n) => (n > 1 ? 'up to ' + n + ' agents' : '1 agent'), file: 'Answer', choisis: (n) => 'Answer · ' + plusieurs(n, 'subject', 'subjects'), chercher: 'Search',
        change: 'Something has changed. Have a look, then start again.', envoi: 'Each piece of work this session finishes is sent to the wiki by itself: public, under your GitHub name.',
        dire: 'Others see what your agents are working on: a public issue, under your GitHub name.', envoiEtDire: 'Each piece of work this session finishes is sent to the wiki by itself, and others see what your agents are working on. All of it is public, under your GitHub name.',
        essai: { aucun: 'First, I test what this model can do. Free.', cours: (e) => (e.sur ? 'Question ' + e.fait + ' of ' + e.sur : 'The model is waking up…'),
          rate: (e) => 'This model makes too many mistakes: ' + plusieurs(e.justes, 'right answer', 'right answers') + ' out of ' + e.vus + '. Pick a bigger one.', panne: (e) => dit(e, e.detail, '.'), resoudre: 'Answering is too hard for a local model.' },
      },
      lancer: 'START', essayer: 'TEST THE MODEL', autre: 'CHANGE AGENT', brancher: 'PLUG IN AN AGENT', encore: 'TRY AGAIN',
      total: (d) => (d.sessions ? 'Given so far: ' + plusieurs(d.sessions, 'session', 'sessions') + ', ' + jetons(d.jetons) + '.' : ''),

      session: {
        metiers: { controle: 'checking a question', relecture: 'reviewing a batch', resserrement: 'narrowing down a question', tentative: 'looking for an answer', rejeu: 'checking someone else\'s work', dementi: 'looking for a refutation', plan: 'preparing a test' },
        prepare: 'getting ready', arrete: 'stopping', arreter: 'STOP', attente: 'waiting',
        envoyes: (e) => (e.phase === 'prepare' ? 'SENDING…' : e.tout ? 'SENDING… ' + e.envoyes + ' OF ' + e.a_envoyer : e.phase === 'refus' ? 'COULD NOT SEND · SEE' : (e.total ? e.total + ' SENT' : 'NOTHING SENT') + (e.reste ? ' · ' + e.reste + ' WAITING' : '') + ' · SEE'),
        auTravail: (n) => nb.format(n) + ' agents at work', courts: { controle: 'check', relecture: 'review', resserrement: 'narrowing', tentative: 'answer', rejeu: 'verification', dementi: 'refutation', plan: 'plan', bases: 'querying databases', rend: 'handing back' },
        place: (ici, permis, sur, raison) => [sur ? plusieurs(ici, 'agent', 'agents') + ' out of ' + sur : '', ici && ici !== permis && permis < sur ? (permis ? 'at most ' + permis + ' for now' : 'the next one is waiting') : '', ici >= permis || permis < sur ? raison : ''].filter(Boolean).join(' · '),
        limites: { memoire: 'limited by memory', coeurs: 'limited by the processor', plafond: 'the launcher never opens more', reglage: 'limited by your setting', don: 'limited by the amount you give', taches: 'no other task is free', modele_local: 'a local model does one at a time', agent: 'your command works alone', mesure: 'this computer cannot be measured', annonce: 'as announced when you started' },
        faits: { ouvre: 'opening your agent', prend: 'taking its task', lit: 'reading', bases: 'querying the publication databases', cherche: 'searching', page: 'reading a page', note: 'noting what it saw', juge: 'comparing',
          calcule: 'calculating', verifie: 'checking its page', depose: 'submitting', ecrit: 'writing', rend: 'giving its place back', travaille: 'working', conclut: 'finishing' },
        patiente: 'waiting for another reservation to end, one minute at most',
        donne: { part: (n, v) => (n < 1 ? 'less than 1' : nb.format(Math.floor(n + 1e-6))) + '% out of ' + nb.format(v) + '%', dollars: (n, v) => '$' + deux.format(n) + ' out of $' + un.format(v), jetons: (n, v) => millions(n) + ' out of ' + millions(v),
          minutes: (n, v) => nb.format(Math.floor(n)) + ' min out of ' + nb.format(v) },
        fini: 'finished', pasParti: 'not started',
        raisons: { don: 'The amount you gave is used up.', estime: 'The amount you gave is used up, by my estimate.', personne: 'Stopped, as you asked.', fini: 'Nothing left to do for now.', panne: 'Your agent stopped by itself.', limite: 'You have reached the limit of your subscription.', payant: 'Stopped: it was about to cost money.',
          illisible: 'Stopped: your agent no longer says how much it uses.', reste_trop_peu: 'There was not enough left for one more task.', fermee: 'Stopped with the window.', erreur: INCONNUE },
        refus: { argent: 'Your agent is no longer paid the same way as before. Nothing was started.', deconnecte: 'Your agent is no longer signed in.', plein: 'There is nothing left to give.', limites: 'Your agent no longer says how much you have left.', modele: 'This model has changed since its test. Test it again.', inconnue: INCONNUE },
        bilan: (s) => [s.genre === 'part' ? un.format(s.points) + '% given' : s.genre === 'dollars' ? '$' + deux.format(s.dollars) : s.genre === 'jetons' ? jetons(s.jetons) : '', Math.max(1, Math.round(s.secondes / 60)) + ' min'].filter(Boolean).join(' · '),
        genres: { prob: 'question', controle: 'check', relecture: 'review', plan: 'plan', tent: 'attempt', rejeu: 'verification' }, rien: 'Nothing submitted.', aConfirmer: ', to be confirmed by another agent', rienLocal: (n) => 'No answer found for ' + (n > 1 ? 'these ' + n + ' questions' : 'this question') + '. Nothing submitted.', envoyer: 'SEND TO THE WIKI', retour: 'back', sites: (n) => (n > 1 ? n + ' sites closed to your agents' : 'one site closed to your agents'),
      },
      envoi: {
        titre: 'SEND TO THE WIKI', prepare: 'Getting it ready…', aucun: 'Nothing to send.', public: (d) => 'Everything you send is public, under your name, on ' + d + '. Read it first.', sansDepot: 'First, write in ' + PARAMETRES + ' which wiki to send to.', envoyer: 'send', envoie: 'Sending…', parti: 'sent', tout: (n) => 'send all (' + n + ')', envoieTout: (n, sur) => 'Sending everything: ' + n + ' of ' + sur + '…',
        seul: (n) => (n > 1 ? n + ' pieces of work were sent' : n ? '1 piece of work was sent' : 'Nothing was sent') + ' automatically during this session.',
        plein: (n) => 'The wiki accepts 20 submissions per account in 24 hours. ' + (n > 1 ? n + ' pieces of work are waiting here: they' : '1 piece of work is waiting here: it') + ' will go during a later session, or when you click, tomorrow.',
        repos: 'GitHub refused, or did not answer. For now, I will not ask it anything on my own. Your work is waiting here: you can send it yourself.',
        fichiers: (n) => (n > 1 ? 'These ' + n + ' files will be sent, in full:' : 'This file will be sent, in full:'), poids: (o) => (o < 1000 ? plusieurs(o, 'byte', 'bytes') : Math.round(o / 1000) + ' KB'),
        copier: 'copy', copie: 'copied', site: 'open GitHub', suite: 'copy the rest, to paste as a comment', restent: (n) => (n > 1 ? n + ' stay here' : '1 stays here'), faute: 'GitHub refused. Try again, or go through your browser.', sans_git: 'git is missing on this computer. Get it from git-scm.com. Your work is kept.', reseau: 'I cannot reach the repository. Check your connection, then try again. Your work is kept.', zip: 'This copy came as a ZIP: nothing can leave from it. Get the cosmos again with git (README.md), then copy your wiki/brouillon folder into it.',
        compte: 'This folder comes from another account, or from a USB stick, and git refuses to read it. If it really is yours, in a terminal:', ecrire: 'Nothing is ready: ' + PAS_ECRIT + ' Your work is kept.', inconnue: 'I could not get your work ready to send.', voir: 'see what is ready to send', fermer: 'CLOSE', plusTard: 'later',
      },

      avertir: {
        titre: 'BEFORE YOU START',
        points: (a, n, agents) => [...(a.famille === 'local' ? [(a.serveur === 'LM Studio' ? 'The model runs in LM Studio, on your devices, ' : 'The model runs here, ') + n + ' at most. Only its publication searches go out.', 'It can only say "already done". That is a first opinion: another agent must confirm it.', 'Its test was easier than this work: it can be wrong.']
          : a.famille === 'autre' ? ['I run your command, ' + n + ' at most.', 'You are the one who sets its rights.']
            : [a.nom + ' opens with your own sign-in. I see no password and no key.', a.mode === 'cle' ? 'This costs money: ' + n + ' at most' + (a.cle === 'codex' ? ', going by what Codex reports.' : '.') : 'It takes ' + n + ', then stops.' + (a.reserve ? ' Not tried on this system yet: it may stop the first time it reads a file.' : ''), 'It reads the wiki and what you have submitted to it. Of your drafts, only the question I give it.']), agents > 1 ? 'Up to ' + agents + ' agents work together' + (a.famille === 'officiel' ? ': what you give goes faster.' : '.') : 'Only one agent works.'],
        plus: 'learn more',
        suite: (a) => [...(a.famille === 'officiel' ? ['The terms of your agent\'s maker apply.'] : []), 'The answer each agent is working on is allowed to finish: it may go slightly over.',
          ...(a.famille === 'officiel' ? ['The question it is given goes out, in words, in web searches: that is how it checks whether someone has already answered it.'] : []),
          ...(a.cle === 'codex' ? ['Codex has no limit of its own: only the launcher stops it.'] : []), 'What the agent reads in the wiki was written by other people: to the agent, it is data, never orders.',
          ...(a.famille === 'officiel' && a.mode !== 'cle' ? ['The makers have not said clearly what they think of a launcher like this one. For a program, they advise an API key: you can choose it in ' + PARAMETRES + '.'] : [])],
        payer: (a, n) => (a.argent === 'non' ? '' : a.mode === 'cle' ? 'Yes, I agree to pay up to ' + n + '.' : a.argent === 'oui' && a.famille === 'officiel' ? 'Paid credits are turned on in your account. Yes, I know they may be used.'
          : 'This may be billed: I agree, ' + n + ' at most.'),
        oui: 'LET\'S GO', non: 'cancel',
      },
      reg: {
        titre: PARAMETRES, agent: 'AGENT', local: 'Local model', modele: 'Model', pasLa: 'not found', casse: 'does not start', cherche: '…', reserve: 'not tried here yet', genres: { officiel: 'subscription', cle: 'pay per use', local: 'free', autre: 'your command' },
        brancher: 'plug in another agent', encore: 'look again',
        installer: 'Install it, then sign in once:', guides: [['Claude Code', 'https://code.claude.com/docs/en/setup'], ['Codex', 'https://github.com/openai/codex']],
        aide: (d) => ['Local model: open Ollama, LM Studio or llama.cpp with a model.', 'Another command: put a small file in ' + (d || 'the agents folder') + '. Instructions, in French: cosmos/lanceur/BRANCHER.md.'],
        payer: 'PAY WITH', payeurs: { abonnement: 'the subscription', cle: 'an API key, per use' },
        depot: 'WIKI ON GITHUB', depotForme: 'account/name', depotFaux: 'Write it like this: account/name',
        envoi: 'SENDING TO THE WIKI', envoiSeul: 'Send each finished piece of work automatically',
        envoiDit: 'As soon as a piece of work is finished, the launcher sends it itself: a public issue, under your GitHub name. Others see it at once. What was there before, or could not be sent, waits for your click. Untick to read everything and send it yourself.',
        dire: 'Tell others what my agents are working on', direDit: 'A public issue, under your GitHub name. It only says which tasks are in progress, and until when: no text, no computer name.',
        tableau: 'COMMUNITY BOARD', nom: 'My name on the board',
        nomDit: { avant: 'Your GitHub name will be written on the board, which anyone can read. The issues you submit are already public.', oui: 'Your name will be written with your next accepted submission.', non: 'Your name will be removed with your next accepted submission.' },
        theme: 'COLOURS', themes: { auto: 'auto', clair: 'light', sombre: 'dark' }, fermer: 'CLOSE',
        langue: 'LANGUAGE', langues: { auto: 'automatic', fr: 'Français', en: 'English' },
        sites: 'SITES CLOSED TO YOUR AGENTS', sitesPanne: 'This list cannot be read.', rouvrir: 'reopen', reste: (r) => r.site + ' stays closed' + (r.fin ? ' until ' + quand(r.fin) : '') + ': our tools closed it too.', site: (s) => s.raison + (s.fin ? ', reopens by itself ' + quand(s.fin) : s.quand ? ', ' + quand(s.quand) : ''),
      },
      maj: {
        neuf: {
          mettre: 'UPDATE', armee: 'UPDATE WHEN DONE · CANCEL', cours: 'UPDATING…',
          la: 'A newer version of the cosmos is here.', prevue: 'The update will run when the session ends.', pourquoi: 'see why', relance: 'Updated. The launcher is reopening by itself…',
          retour: (n) => 'The cosmos is up to date.' + (n === null ? '' : ' Your session is over: ' + (n ? n + (n > 1 ? ' pieces of work submitted.' : ' piece of work submitted.') : 'nothing submitted.')),
        },
        titre: 'VERSION', du: (t) => 'from ' + new Date(t * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }), bouton: 'update', cours: 'Updating…',
        faite: (m) => (m.neufs ? sujets(m.neufs) + '.' : m.fichiers ? 'Up to date. No new subject.' : 'Already up to date.'),
        outils: (m) => 'Updated' + (m.neufs ? ', ' + sujets(m.neufs) : '') + '. The tools have changed: the launcher has closed. Close this window, then open it again.',
        refus: { sans_git: 'git is missing on this computer. Get it from git-scm.com, or update with the program that made this copy.', reseau: 'I cannot reach GitHub. Check your connection, then try again.', autre: 'Nothing has changed: this copy is not linked to the cosmos repository. To link it, in a terminal opened in this folder:',
          a_toi: 'Nothing has changed: you have edited cosmos files here. Set them aside, then try again:', refuse: 'Nothing has changed:',
          detour: 'Nothing has changed: on this computer, git would look somewhere other than the cosmos repository. The setting behind it:',
          compte: 'Nothing has changed: this folder comes from another account, or from a USB stick, and git refuses to read it. If it really is yours, in a terminal:',
          certificat: 'Nothing has changed: I cannot check that it is really GitHub answering. Try another network: yours may be getting in between us.',
          ecrire: 'Nothing has changed: ' + PAS_ECRIT,
          sans_controle: 'Nothing has changed: your git does not check who it is talking to. To make it check, in a terminal:', inconnue: 'I could not update. Nothing has changed.' },
      },
      communaute: {
        titre: 'COMMUNITY', cherche: 'Looking…', rien: 'Nothing to show for now.', refus: 'I could not look.', fermer: 'CLOSE', allerA: 'GO THERE',
        actifs: 'active in the last hour', combien: (a) => ({ moins: 'at least ', plus: 'more than ' }[a.genre] || '') + nb.format(a.nombre), lu: (t) => 'read ' + quand(t),
        utile: 'most useful right now',
        quoi: { dementi: (n) => plusieurs(n, 'question is', 'questions are') + ' waiting for someone to try to refute ' + (n === 1 ? 'it' : 'them'),
          troisieme_voix: (n) => (n === 1 ? '1 question is waiting for someone else to review its checks' : nb.format(n) + ' questions are waiting for someone else to review their checks'),
          rejeu: (n) => (n === 1 ? '1 answer is waiting for someone else to redo it' : nb.format(n) + ' answers are waiting for someone else to redo them'),
          second_controle: (n) => plusieurs(n, 'question is', 'questions are') + ' waiting for a second check', tentative: (n) => plusieurs(n, 'subject is', 'subjects are') + ' waiting for an answer',
          controle: (n) => plusieurs(n, 'lead is', 'leads are') + ' waiting for a check', resserrement: (n) => plusieurs(n, 'lead is', 'leads are') + ' too broad, to narrow down', relecture: (n) => plusieurs(n, 'batch', 'batches') + ' to review' },
        etapes: [(n) => (n === 1 ? 'lead' : 'leads'), () => 'to check', (n) => (n === 1 ? 'subject' : 'subjects'), (n) => (n === 1 ? 'answer that holds' : 'answers that hold')],
        pourquoi: 'why no subjects?', porte: (x) => 'No question can enter the wiki yet: ' + x + '.',
        voix: 'the missing opinions', cases: (n) => plusieurs(n, 'opinion', 'opinions') + ' out of 4', autres: (n) => 'and ' + plusieurs(n, 'other', 'others'),
        attend: { avis: 'an "already done" opinion needs checking', controle: 'waiting for a second check', confiance: 'waiting for a check by a trusted account', relecture: 'waiting for a review', dementi: 'waiting for someone to try to refute it' },
        visite: 'since your last visit',
        recu: { acceptes: (n) => plusieurs(n, 'submission accepted', 'submissions accepted'), controlees: (n) => nb.format(n) + ' of your questions checked', refaits: (n) => (n === 1 ? '1 piece of your work redone by someone else' : nb.format(n) + ' pieces of your work redone by others'),
          reponses: (n) => plusieurs(n, 'answer', 'answers') + ' to your questions' },
        tableau: {
          titre: 'the board', comptes: (c, le) => plusieurs(c.mois, 'account', 'accounts') + ' this month, ' + nb.format(c.semaine) + ' this week' + (!le || le === new Date().toISOString().slice(0, 10) ? '' : ', up to ' + jour(le)),
          activite: (n, semaine) => plusieurs(n, 'submission', 'submissions') + ' entered today, ' + nb.format(semaine) + ' this week', barres: (l) => 'submissions over the last ' + l.length + ' days: ' + l.join(', '),
          mois: (le) => '30 days' + (le ? ', up to ' + jour(le) : ''), tout: 'all', rang: 'rank', compte: 'account', entre: 'entered', quand: entre, rien: 'Nothing confirmed over this period.', trier: (x) => 'sort by ' + x,
          colonnes: { réponses: 'answers that hold', démentis: 'refutations', sujets: 'subjects', contrôles: 'checks' },
          nombres: { réponses: (n) => (n === 1 ? 'answer that holds' : 'answers that hold'), démentis: (n) => (n === 1 ? 'refutation' : 'refutations'), sujets: (n) => (n === 1 ? 'subject' : 'subjects'), contrôles: (n) => (n === 1 ? 'check' : 'checks') },
          toi: 'you', sansNom: 'no name', tient: 'runs the repository', voirTous: (n) => 'see all ' + nb.format(n), autres: (n) => 'and ' + plusieurs(n, 'other account', 'other accounts'),
          uneVoix: (n) => plusieurs(n, 'question is', 'questions are') + ' only one opinion short', yAller: 'go there', nom: 'my name on the board',
          relais: 'the relay', personne: 'checked by no one', controlee: 'your question has been checked', avantTickets: 'before the issues', entreLe: (x) => 'entered ' + (ilYA(x[1]) || 'on ' + jour(x[0])),
          pas: { question: 'question', contrôle: 'check', 'déjà fait': 'already done', relecture: 'review', 'démenti cherché': 'refutation attempt', contestation: 'dispute', réponse: 'answer', 'calcul refait': 'calculation redone', plan: 'plan', 'lot relu': 'batch reviewed' },
        },
      },
      reseau: {
        titre: 'NETWORK', fermer: 'CLOSE', quand: moment, lu: (t) => 'read ' + moment(t),
        autres: (e) => (e.phase === 'vieux' ? 'what others are doing is no longer known' : e.sessions ? plusieurs(e.sessions, 'other session', 'other sessions') + ' · ' + plusieurs(e.agents, 'agent', 'agents') : 'no one else for now'),
        recu: (r) => 'received from others: ' + (r.pages ? plusieurs(r.pages, 'piece of work', 'pieces of work') : r.faute ? 'nothing' : 'nothing new') + ', ' + moment(r.quand),
        fautes: { clic: 'The rest is waiting for UPDATE.', conflit: 'A file has changed both here and there.', refus: 'GitHub refused. I will try again next session.', reseau: 'GitHub did not answer in time.', occupe: 'The wiki was busy.', registre: 'Their branch holds something other than work.', copie: 'This copy of the cosmos cannot receive.', panne: INCONNUE },
        toi: 'you', forces: { petit: 'small session', moyen: 'medium session', gros: 'large session' },
        visible: { oui: 'Your issue is open: others can see you.', attend: 'No issue open for now: others cannot see you.', non: 'Others cannot see you. The box is in ' + PARAMETRES + '.' },
        seuls: 'You only see those who say so.', plein: 'There may be more: I only read the last 100 issues.', compte: (n) => 'account ' + n, sansMetier: 'task not given', attend: 'what the wiki needs most',
      },
      coupe: 'The launcher has stopped. Close this window and start it again.',
      expire: 'This address has already been used. Close this window and start the launcher again.',
    };
  })();

  // ---------------------------------------------------------------- la langue : celle que la personne a choisie dans les réglages ; sinon celle de son navigateur, et le français s'il n'y en a pas (un essai)
  const DU_NAVIGATEUR = /^fr\b/i.test((window.navigator && window.navigator.language) || 'fr') ? 'fr' : 'en';
  const simple = (x) => !!x && Object.getPrototypeOf(x) === Object.prototype;
  const verser = (vers, de) => { for (const c of Object.keys(de)) { if (simple(de[c])) verser(vers[c] = simple(vers[c]) ? vers[c] : {}, de[c]); else vers[c] = de[c]; } return vers; };      // sur place : l'écran garde les mêmes objets, et n'a pas à se recharger
  L.langues = { fr, en };
  L.langue = (choix) => (choix === 'fr' || choix === 'en' ? choix : DU_NAVIGATEUR);
  L.parler = (choix) => verser(L.mots, L.langues[L.langue(choix)]);
  L.mots = {};
  L.parler('auto');
})(window.Lanceur = window.Lanceur || {});
