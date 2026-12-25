// Cosmos.exe : le premier démarrage de Cosmos sous Windows, en une fenêtre.
//
//   La première fois : il demande à git de copier le dépôt dans un dossier, puis ouvre Cosmos.cmd.
//   Ensuite          : il retrouve ce dossier et ouvre Cosmos.cmd.
//   AVEC MON AGENT   : il écrit la marche à suivre dans un fichier, ouvre l'agent de la personne dessus, et attend la copie pour proposer d'ouvrir Cosmos.
//
// Il n'écrit que trois choses : le dossier choisi, un petit fichier texte qui retient ce dossier
// (%LOCALAPPDATA%\cosmos-open\installation.txt), et la marche à suivre de l'agent (installer-avec-agent.md, au même endroit).
// Une copie arrêtée en route reste à côté, sous un autre nom.
// Il ne télécharge rien lui-même, n'installe rien,
// ne demande aucun droit d'administrateur et n'ouvre aucun port.
//
// Se compile avec le compilateur C# livré avec Windows : voir construire.cmd.

using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("Cosmos")]
[assembly: AssemblyProduct("cosmos-open")]
[assembly: AssemblyDescription("Copie le dépôt cosmos-open avec git, puis ouvre le lanceur.")]
[assembly: AssemblyVersion("1.1.0.0")]
[assembly: AssemblyFileVersion("1.1.0.0")]
[assembly: ComVisible(false)]
// Les bibliothèques de Windows appelées plus bas se prennent dans son dossier système. Cela ne protège pas de tout : au départ, Windows lit aussi un
// « Cosmos.exe.config » posé à côté du programme, qui peut faire tourner autre chose avant lui. Il n'y peut rien : LISEZMOI.md dit de le ranger seul.
[assembly: DefaultDllImportSearchPaths(DllImportSearchPath.System32)]

namespace CosmosOpen
{
    // ------------------------------------------------------------------ la langue

    static class Langue
    {
        public static bool Francais = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "fr";

        public static string T(string fr, string en) { return Francais ? fr : en; }
    }

    // ------------------------------------------------------------------ le journal (option --journal)

    static class Journal
    {
        static string fichier;
        static readonly object verrou = new object();

        public static void Ouvrir(string chemin)
        {
            string entier = Path.GetFullPath(chemin);
            if (!entier.EndsWith(".txt", StringComparison.OrdinalIgnoreCase)) throw new ArgumentException();      // ni un programme, ni un fichier que l'agent lirait comme un ordre
            fichier = entier;
            Ecrire("Cosmos.exe " + Assembly.GetExecutingAssembly().GetName().Version);
        }

        // Une ligne reste une ligne : un nom de dossier ne peut pas en ajouter d'autres.
        public static void Ecrire(string texte)
        {
            if (fichier == null) return;
            texte = Regex.Replace(texte, @"[\p{Cc}\p{Zl}\p{Zp}]", " ");
            lock (verrou)
                File.AppendAllText(fichier, DateTime.Now.ToString("HH:mm:ss", CultureInfo.InvariantCulture) + "  " + texte + "\r\n", new UTF8Encoding(false));
        }
    }

    // ------------------------------------------------------------------ l'adresse du dépôt

    static class Adresse
    {
        public const string Officielle = "https://github.com/armineba/cosmos-open";

        static readonly Regex forme = new Regex(@"\Ahttps://github\.com/([A-Za-z0-9][A-Za-z0-9._-]*)/([A-Za-z0-9._-]+?)(?:\.git)?\z", RegexOptions.CultureInvariant);

        // L'adresse remise au propre, ou null si elle n'a pas la forme https://github.com/compte/dépôt.
        public static string Lire(string texte)
        {
            Match m = forme.Match(texte ?? "");
            if (!m.Success || texte.Length > 200) return null;
            string depot = m.Groups[2].Value;
            if (depot == "." || depot == ".." || depot == ".git") return null;
            string propre = "https://github.com/" + m.Groups[1].Value + "/" + depot;
            return EstOfficielle(propre) ? Officielle : propre;
        }

        // GitHub ne distingue pas les majuscules dans un nom de compte ou de dépôt.
        public static bool EstOfficielle(string propre)
        {
            return string.Equals(propre, Officielle, StringComparison.OrdinalIgnoreCase);
        }
    }

    // ------------------------------------------------------------------ le dossier

    enum Contenu { Libre, Installation, AMoitie, Refuse }

    class Dossier
    {
        public string Chemin;                                    // entier, sans barre finale ; null s'il n'a pas de sens
        public Contenu Contenu;
        public string Refus;                                     // pourquoi, si Contenu vaut Refuse
        public string Origine;                                   // l'adresse d'où vient l'installation, ou null

        public static string ParDefaut()
        {
            string docs = Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments);
            if (string.IsNullOrEmpty(docs)) docs = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            return Path.Combine(docs, "cosmos-open");
        }

        static Dossier Non(string chemin, string fr, string en)
        {
            return new Dossier { Chemin = chemin, Contenu = Contenu.Refuse, Refus = Langue.T(fr, en) };
        }

        public static Dossier Regarder(string texte)
        {
            string chemin = (texte ?? "").Trim().Trim('"');
            if (chemin == "") return Non(null, "Choisis un dossier.", "Choose a folder.");
            // Une lettre de disque et un chemin complet : Cosmos.cmd ne marche pas depuis une adresse de réseau (\\machine\...).
            if (!Regex.IsMatch(chemin, @"\A[A-Za-z]:[\\/]"))
                return Non(null, "Il faut un chemin complet, comme C:\\Dossier\\cosmos-open.", "A full path is needed, such as C:\\Folder\\cosmos-open.");
            try
            {
                if (chemin.IndexOf(':', 2) >= 0) throw new ArgumentException();
                chemin = Path.GetFullPath(chemin).TrimEnd('\\', '/');
            }
            catch (PathTooLongException) { return Non(null, "Ce chemin est trop long.", "This path is too long."); }
            catch (Exception) { return Non(null, "Ce nom de dossier n'est pas possible.", "This folder name is not possible."); }
            if (chemin.Length <= 2)
                return Non(null, "Choisis un dossier, pas le disque entier.", "Choose a folder, not the whole drive.");
            try
            {
                if (File.Exists(chemin)) return Non(chemin, "C'est un fichier, pas un dossier.", "This is a file, not a folder.");
                if (!Directory.Exists(chemin)) return new Dossier { Chemin = chemin, Contenu = Contenu.Libre };
                string git = Path.Combine(chemin, ".git");
                bool copie = Directory.Exists(git);
                // git écrit « index » en tout dernier : sans lui, la copie s'est arrêtée en route.
                if (copie && !File.Exists(Path.Combine(git, "index")))
                    return new Dossier { Chemin = chemin, Contenu = Contenu.AMoitie, Origine = LireOrigine(git) };
                if (File.Exists(Path.Combine(chemin, "Cosmos.cmd")) && File.Exists(Path.Combine(chemin, @"cosmos\lanceur\lanceur.py")))
                    return new Dossier { Chemin = chemin, Contenu = Contenu.Installation, Origine = copie ? LireOrigine(git) : null };
                foreach (string reste in Directory.EnumerateFileSystemEntries(chemin))
                    return Non(chemin, "Ce dossier contient déjà autre chose.", "This folder already contains something else.");
                return new Dossier { Chemin = chemin, Contenu = Contenu.Libre };
            }
            catch (Exception) { return Non(chemin, "Windows ne laisse pas lire ce dossier.", "Windows does not allow reading this folder."); }
        }

        // L'adresse de « origin », lue dans .git\config.
        static string LireOrigine(string git)
        {
            try
            {
                bool ici = false;
                foreach (string brute in File.ReadLines(Path.Combine(git, "config")))
                {
                    string ligne = brute.Trim();
                    if (ligne.StartsWith("[", StringComparison.Ordinal)) ici = ligne == "[remote \"origin\"]";
                    else if (ici && Regex.IsMatch(ligne, @"\Aurl\s*=")) return ligne.Substring(ligne.IndexOf('=') + 1).Trim();
                }
            }
            catch (Exception) { }
            return null;
        }

        // Une copie incomplète change de nom, à côté. Rien n'est effacé. Rend le nouveau chemin, ou null si Windows refuse.
        public static string MettreDeCote(string chemin)
        {
            string cible = chemin + Langue.T(".incomplet-", ".incomplete-") + DateTime.Now.ToString("yyyy-MM-dd-HHmmss", CultureInfo.InvariantCulture);
            for (int essai = 0; essai < 20; essai++)             // un antivirus tient souvent des fichiers qui viennent d'arriver
            {
                try { Directory.Move(chemin, cible); return cible; }
                catch (Exception) { Thread.Sleep(250); }
            }
            return null;
        }
    }

    // ------------------------------------------------------------------ le petit fichier qui retient le dossier

    static class Memoire
    {
        static string Fichier()
        {
            string autre = Environment.GetEnvironmentVariable("COSMOS_EXE_MEMOIRE");
            if (!string.IsNullOrEmpty(autre)) return autre;
            return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"cosmos-open\installation.txt");
        }

        public static string Lire()
        {
            try { return File.ReadAllText(Fichier(), Encoding.UTF8).Trim(); }
            catch (Exception) { return ""; }
        }

        public static void Retenir(string dossier)
        {
            string fichier = Fichier();
            try
            {
                if (Meme(Lire(), dossier)) return;
                Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(fichier)));
                File.WriteAllText(fichier, dossier + "\r\n", new UTF8Encoding(false));
                Journal.Ecrire(Langue.T("dossier retenu dans ", "folder remembered in ") + fichier);
            }
            catch (Exception e) { Journal.Ecrire(Langue.T("dossier non retenu : ", "folder not remembered: ") + e.Message); }
        }

        public static bool Meme(string a, string b)
        {
            return string.Equals((a ?? "").TrimEnd('\\'), (b ?? "").TrimEnd('\\'), StringComparison.OrdinalIgnoreCase);
        }
    }

    // ------------------------------------------------------------------ git

    static class Git
    {
        public const string PageOfficielle = "https://git-scm.com/download/win";

        // Les dossiers du PATH écrits en chemin entier : une entrée vide ou relative voudrait dire le dossier courant.
        public static List<string> DuPath()
        {
            List<string> places = new List<string>();
            foreach (string brut in (Environment.GetEnvironmentVariable("PATH") ?? "").Split(';'))
            {
                string d = brut.Trim().Trim('"');
                if (Regex.IsMatch(d, @"\A[A-Za-z]:[\\/]")) places.Add(d);
            }
            return places;
        }

        // Le chemin entier de git.exe, ou null. Jamais le dossier courant : un fichier téléchargé pourrait y porter ce nom.
        public static string Trouver()
        {
            if (!string.IsNullOrEmpty(Environment.GetEnvironmentVariable("COSMOS_EXE_SANS_GIT"))) return null;      // pour les essais : comme si git manquait
            List<string> places = DuPath();
            // Un git installé pendant que cette fenêtre est ouverte n'est pas encore dans le PATH qu'elle a reçu.
            foreach (string variable in new string[] { "ProgramW6432", "ProgramFiles" })
            {
                string p = Environment.GetEnvironmentVariable(variable);
                if (!string.IsNullOrEmpty(p)) places.Add(Path.Combine(p, @"Git\cmd"));
            }
            places.Add(@"C:\Program Files\Git\cmd");
            places.Add(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Programs\Git\cmd"));
            foreach (string d in places)
            {
                try
                {
                    string f = Path.Combine(d, "git.exe");
                    if (File.Exists(f)) return f;
                }
                catch (ArgumentException) { }                    // une entrée du PATH mal écrite
            }
            return null;
        }

        // Un argument écrit comme les programmes de Windows le relisent (règles de CommandLineToArgvW).
        public static string Citer(string argument)
        {
            if (argument.Length > 0 && argument.IndexOfAny(" \t\n\v\"".ToCharArray()) < 0) return argument;
            StringBuilder s = new StringBuilder("\"");
            int barres = 0;
            foreach (char c in argument)
            {
                if (c == '\\') { barres++; continue; }
                s.Append('\\', c == '"' ? 2 * barres + 1 : barres).Append(c);
                barres = 0;
            }
            return s.Append('\\', 2 * barres).Append('"').ToString();
        }

        public static string[] Arguments(string adresse, string dossier)
        {
            return new string[] {
                "-c", "core.symlinks=false", "-c", "protocol.file.allow=never",
                "-c", "credential.helper=",                      // un dépôt public : aucun mot de passe n'est envoyé, ni demandé
                "-c", "http.sslVerify=true", "-c", "http." + adresse + ".sslVerify=true",
                "-c", "url." + adresse + ".insteadOf=" + adresse, // l'adresse est suivie telle quelle, même si git est réglé pour en changer
                "clone", "--branch", "registre", "--single-branch", "--no-recurse-submodules", "--progress",
                "--", adresse, dossier };
        }

        // Ce qu'on impose à git le temps de la copie (null : la variable est retirée).
        public static readonly string[][] Environnement = {
            new string[] { "LC_ALL", "C" },                      // git parle anglais, et Phrase() le comprend
            new string[] { "GIT_ALLOW_PROTOCOL", "https" },
            new string[] { "GIT_TERMINAL_PROMPT", "0" },
            new string[] { "GIT_ASKPASS", null }, new string[] { "SSH_ASKPASS", null },
            new string[] { "GCM_INTERACTIVE", "never" },
            new string[] { "GIT_HTTP_LOW_SPEED_LIMIT", "1000" }, new string[] { "GIT_HTTP_LOW_SPEED_TIME", "60" },      // un site muet pendant une minute : git abandonne
            new string[] { "GIT_SSL_NO_VERIFY", null }, new string[] { "GIT_CONFIG_PARAMETERS", null }, new string[] { "GIT_CONFIG_COUNT", null },
            new string[] { "GIT_DIR", null }, new string[] { "GIT_WORK_TREE", null }, new string[] { "GIT_INDEX_FILE", null },
            new string[] { "GIT_OBJECT_DIRECTORY", null }, new string[] { "GIT_ALTERNATE_OBJECT_DIRECTORIES", null },
        };

        // Ce qui a arrêté git, d'après ses propres mots, en une phrase.
        public static string Phrase(string dit)
        {
            if (Dit(dit, "certificat|SSL peer|SEC_E_|CERT_|CRYPT_E_"))
                return Langue.T("L'identité de GitHub n'a pas pu être vérifiée. Regarde l'heure de l'ordinateur.", "GitHub's identity could not be verified. Check this computer's clock.");
            if (Dit(dit, "Remote branch .* not found"))
                return Langue.T("Ce dépôt n'a pas de branche « registre ».", "This repository has no \"registre\" branch.");
            if (Dit(dit, "repository .* not found|could not read Username|Authentication failed|returned error: (401|403|404)"))
                return Langue.T("Adresse introuvable : ce dépôt n'existe pas, ou il est privé.", "Address not found: this repository does not exist, or it is private.");
            if (Dit(dit, "no space left|not enough space|disk full"))
                return Langue.T("Le disque est plein.", "The disk is full.");
            if (Dit(dit, "name too long|path too long"))
                return Langue.T("Le chemin de ce dossier est trop long.", "The path of this folder is too long.");
            if (Dit(dit, "unable to access 'https|could not resolve|failed to connect|timed out|early EOF|RPC failed|hung up|disconnect|too slow|Connection"))
                return Langue.T("Pas de réseau, ou GitHub ne répond pas.", "No network, or GitHub is not answering.");
            if (Dit(dit, "Permission denied|Read-only|could not (create|open|lock|write)|(unable|failed) to (create|write)|cannot (create|mkdir|open)"))
                return Langue.T("Impossible d'écrire dans ce dossier.", "Cannot write to this folder.");
            string derniere = "";
            foreach (string l in dit.Split('\n')) if (l.Trim() != "") derniere = l.Trim();
            if (derniere.Length > 90) derniere = derniere.Substring(0, 90) + "...";
            return Langue.T("git s'est arrêté", "git stopped") + (derniere == "" ? "." : Langue.T(" : ", ": ") + derniere);
        }

        static bool Dit(string texte, string motif)
        {
            return Regex.IsMatch(texte, motif, RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
        }
    }

    // Tient git et les programmes qu'il ouvre, pour les arrêter tous ensemble. Si cette fenêtre disparaît, Windows les arrête aussi.
    class Groupe : IDisposable
    {
        [StructLayout(LayoutKind.Sequential)]
        struct Limites                                           // JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        {
            public long TempsProcessus, TempsGroupe;
            public uint Drapeaux;
            public UIntPtr MemoireMin, MemoireMax;
            public uint Processus;
            public UIntPtr Affinite;
            public uint Priorite, Ordonnancement;
            public ulong L1, L2, L3, L4, L5, L6;
            public UIntPtr M1, M2, M3, M4;
        }

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        static extern IntPtr CreateJobObject(IntPtr securite, string nom);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool SetInformationJobObject(IntPtr groupe, int genre, ref Limites limites, int taille);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool AssignProcessToJobObject(IntPtr groupe, IntPtr processus);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool TerminateJobObject(IntPtr groupe, uint code);
        [DllImport("kernel32.dll")]
        static extern bool CloseHandle(IntPtr objet);

        IntPtr objet = CreateJobObject(IntPtr.Zero, null);
        readonly Process processus;

        public Groupe(Process p)
        {
            processus = p;
            Limites l = new Limites();
            l.Drapeaux = 0x2000;                                 // tout s'arrête quand le groupe se ferme
            SetInformationJobObject(objet, 9, ref l, Marshal.SizeOf(typeof(Limites)));
            AssignProcessToJobObject(objet, p.Handle);
        }

        public void Arreter()
        {
            lock (this)
            {
                if (objet != IntPtr.Zero) TerminateJobObject(objet, 1);
                try { if (!processus.HasExited) processus.Kill(); }
                catch (Exception) { }
            }
        }

        public void Dispose()
        {
            lock (this)
            {
                if (objet != IntPtr.Zero) CloseHandle(objet);
                objet = IntPtr.Zero;
            }
        }
    }

    // ------------------------------------------------------------------ l'installation

    static class Code
    {
        public const int Bon = 0, Options = 2, Adresse = 3, Dossier = 4, SansGit = 5, Copie = 6, PasCosmos = 7, Lancement = 8, Arrete = 9,
            SansAgent = 10, Guide = 11, Agent = 12, Place = 13;
    }

    class Resultat
    {
        public int Code;
        public string Phrase;
        public Resultat(int code, string phrase) { Code = code; Phrase = phrase; }
    }

    class Installation
    {
        readonly string adresse, dossier;
        readonly Action<string, int> dire;                       // (étape, pour cent)
        volatile bool arret;
        volatile Groupe groupe;

        public Installation(string adresse, string dossier, Action<string, int> dire)
        {
            this.adresse = adresse;
            this.dossier = dossier;
            this.dire = dire;
        }

        public void Arreter()
        {
            arret = true;
            Groupe g = groupe;
            if (g != null) g.Arreter();
        }

        public Resultat Faire()
        {
            bool seul;
            using (Mutex une = new Mutex(true, @"Local\cosmos-open-installation", out seul))
            {
                if (!seul) return new Resultat(Code.Copie, Langue.T("Une installation est déjà en cours dans une autre fenêtre.", "Another window is already installing."));
                try { return Copier(); }
                catch (Exception e) { return new Resultat(Code.Copie, e.Message); }
                finally { une.ReleaseMutex(); }
            }
        }

        Resultat Copier()
        {
            string git = Git.Trouver();
            if (git == null) return new Resultat(Code.SansGit, Langue.T("Il manque git.", "git is missing."));
            Journal.Ecrire("git : " + git);

            Dossier d = Dossier.Regarder(dossier);
            if (d.Contenu == Contenu.AMoitie)
            {
                string la = Dossier.MettreDeCote(dossier);
                if (la == null) return new Resultat(Code.Dossier, Langue.T("Une copie incomplète est déjà là, et un programme la tient ouverte.", "An incomplete copy is already there, and a program is holding it open."));
                Journal.Ecrire(Langue.T("copie incomplète d'avant mise de côté : ", "earlier incomplete copy set aside: ") + la);
            }
            else if (d.Contenu != Contenu.Libre) return new Resultat(Code.Dossier, d.Refus ?? Langue.T("Déjà installé.", "Already installed."));

            string dit;
            int code = Lancer(git, Git.Arguments(adresse, dossier), out dit);
            Journal.Ecrire(Langue.T("git a fini, code ", "git finished, code ") + code);
            if (arret) return new Resultat(Code.Arrete, Langue.T("Arrêté.", "Stopped.") + Reste());
            if (code != 0)
            {
                foreach (string l in dit.Split('\n')) if (l.Trim() != "") Journal.Ecrire("  git> " + l.Trim());
                return new Resultat(Code.Copie, Git.Phrase(dit) + Reste());
            }
            d = Dossier.Regarder(dossier);
            if (d.Contenu != Contenu.Installation)
                return new Resultat(Code.PasCosmos, Langue.T("Ce dépôt ne contient pas Cosmos.", "This repository does not contain Cosmos.") + Reste());
            Journal.Ecrire(Langue.T("vérifié : Cosmos.cmd et cosmos\\lanceur\\lanceur.py sont là", "checked: Cosmos.cmd and cosmos\\lanceur\\lanceur.py are there"));
            return new Resultat(Code.Bon, "");
        }

        // Après un échec, git retire souvent lui-même ce qu'il avait commencé. S'il reste quelque chose, on le range à côté et on le dit.
        string Reste()
        {
            Dossier d = Dossier.Regarder(dossier);
            if (d.Contenu == Contenu.Libre) return "";
            string la = Dossier.MettreDeCote(dossier) ?? dossier;
            Journal.Ecrire(Langue.T("copie incomplète gardée : ", "incomplete copy kept: ") + la);
            return "\n" + Langue.T("Copie incomplète gardée : ", "Incomplete copy kept: ") + Path.GetFileName(la);
        }

        int Lancer(string git, string[] arguments, out string dit)
        {
            StringBuilder ligne = new StringBuilder();
            foreach (string a in arguments) ligne.Append(ligne.Length == 0 ? "" : " ").Append(Git.Citer(a));
            ProcessStartInfo p = new ProcessStartInfo(git, ligne.ToString());
            p.UseShellExecute = false;                           // git.exe directement, sans interpréteur entre les deux
            p.CreateNoWindow = true;
            p.RedirectStandardInput = true;
            p.RedirectStandardError = true;
            p.StandardErrorEncoding = Encoding.UTF8;
            p.WorkingDirectory = Environment.SystemDirectory;
            Journal.Ecrire(Langue.T("commande : ", "command: ") + Git.Citer(git) + " " + p.Arguments);

            StringBuilder reste = new StringBuilder();
            Process processus;
            string[] avant = new string[Git.Environnement.Length];
            for (int i = 0; i < avant.Length; i++)
            {
                avant[i] = Environment.GetEnvironmentVariable(Git.Environnement[i][0]);
                Environment.SetEnvironmentVariable(Git.Environnement[i][0], Git.Environnement[i][1]);
            }
            try { processus = Process.Start(p); }
            finally
            {
                for (int i = 0; i < avant.Length; i++) Environment.SetEnvironmentVariable(Git.Environnement[i][0], avant[i]);
            }
            using (processus)
            using (Groupe g = new Groupe(processus))
            {
                groupe = g;
                if (arret) g.Arreter();
                processus.StandardInput.Close();
                Thread lecture = new Thread(delegate() { Suivre(processus.StandardError, reste); });
                lecture.IsBackground = true;
                lecture.Start();
                processus.WaitForExit();
                lecture.Join(3000);
                groupe = null;
                lock (reste) dit = reste.ToString();
                return processus.ExitCode;
            }
        }

        static readonly Regex avance = new Regex(@"\A(Receiving objects|Resolving deltas|Updating files|Checking out files):\s+(\d{1,3})%", RegexOptions.CultureInvariant);

        // La sortie de « --progress » : des lignes qui se remplacent, séparées par un retour chariot.
        void Suivre(StreamReader sortie, StringBuilder reste)
        {
            StringBuilder ligne = new StringBuilder();
            string etape = null;
            try
            {
                for (int c = sortie.Read(); c >= 0; c = sortie.Read())
                {
                    if (c != '\r' && c != '\n') { ligne.Append((char)c); continue; }
                    string l = ligne.ToString();
                    ligne.Length = 0;
                    Match m = avance.Match(l);
                    if (!m.Success)
                    {
                        if (!l.StartsWith("remote: ", StringComparison.Ordinal) || l.Contains("not found")) lock (reste) reste.Append(l).Append('\n');
                        continue;
                    }
                    int part = Math.Min(100, int.Parse(m.Groups[2].Value, CultureInfo.InvariantCulture));
                    string quoi = m.Groups[1].Value;
                    if (quoi == "Receiving objects") part = part * 80 / 100;
                    else if (quoi == "Resolving deltas") part = 80 + part * 10 / 100;
                    else part = 90 + part * 10 / 100;
                    if (etape != quoi) Journal.Ecrire("  git> " + l.Trim());
                    etape = quoi;
                    dire(quoi, part);
                }
                if (ligne.Length > 0) lock (reste) reste.Append(ligne);
            }
            catch (Exception) { }                                // git vient d'être arrêté
        }
    }

    // ------------------------------------------------------------------ ouvrir Cosmos.cmd

    static class Lanceur
    {
        public static bool SansLancer;                           // option --sans-lancer : tout, sauf ça

        // Comme un double-clic dans l'explorateur : une fenêtre visible, où Cosmos.cmd peut demander l'accord pour Python. null : ouvert.
        public static string Ouvrir(string dossier)
        {
            string cmd = Path.Combine(dossier, "Cosmos.cmd");
            Memoire.Retenir(dossier);
            Journal.Ecrire((SansLancer ? Langue.T("aurait lancé : ", "would have started: ") : Langue.T("lance : ", "starts: ")) + "\"" + cmd + "\"  "
                + Langue.T("(fenêtre visible, dans ", "(visible window, in ") + dossier + ")");
            if (SansLancer) return null;
            try
            {
                // Un git installé à l'instant n'est pas encore dans le PATH que le lanceur va recevoir.
                string git = Git.Trouver(), chemin = Environment.GetEnvironmentVariable("PATH") ?? "";
                if (git != null && (";" + chemin + ";").IndexOf(";" + Path.GetDirectoryName(git) + ";", StringComparison.OrdinalIgnoreCase) < 0)
                    Environment.SetEnvironmentVariable("PATH", chemin.TrimEnd(';') + ";" + Path.GetDirectoryName(git));
                ProcessStartInfo p = new ProcessStartInfo(cmd);
                p.UseShellExecute = true;
                p.WorkingDirectory = dossier;
                p.WindowStyle = ProcessWindowStyle.Normal;
                using (Process.Start(p)) { }
                return null;
            }
            catch (Exception e)
            {
                Journal.Ecrire(e.Message);
                return Langue.T("Windows n'a pas ouvert Cosmos.cmd : ", "Windows did not open Cosmos.cmd: ") + e.Message;
            }
        }

        public static void OuvrirPageGit()
        {
            Journal.Ecrire((SansLancer ? Langue.T("aurait ouvert : ", "would have opened: ") : Langue.T("ouvre : ", "opens: ")) + Git.PageOfficielle);
            if (SansLancer) return;
            try { using (Process.Start(Git.PageOfficielle)) { } }
            catch (Exception e) { Journal.Ecrire(e.Message); }
        }
    }

    // ------------------------------------------------------------------ AVEC MON AGENT : ouvrir l'agent de la personne sur la marche à suivre

    static class Agent
    {
        // Tout ce qui est dit à l'agent sur sa ligne de commande. Ce qui varie (dossier, langue) est dans le fichier.
        const string Consigne = "Read the file installer-avec-agent.md in this folder and follow it.";

        static readonly string[][] connus = { new string[] { "claude", "Claude Code" }, new string[] { "codex", "Codex" } };

        // Le chemin entier de l'agent, ou null : le premier du PATH qui répond, dans l'ordre du terminal de la personne. Un agent effacé laisse parfois
        // son .cmd derrière lui : l'ouvrir ne montrerait qu'un terminal qui se ferme. « nom », sans réponse : le premier écarté, ou null s'il n'y en a aucun.
        // Les mêmes règles que pour git, et jamais le dossier courant ni celui de Cosmos.exe, même si le PATH les cite.
        static string Trouver(out string nom)
        {
            nom = null;
            List<string> vus = new List<string>();               // le PATH cite souvent deux fois le même dossier
            foreach (string[] agent in connus)
                foreach (string d in Git.DuPath())
                    foreach (string fin in new string[] { ".exe", ".cmd" })
                    {
                        try
                        {
                            string f = Path.GetFullPath(Path.Combine(d, agent[0] + fin)), la = Path.GetDirectoryName(f);
                            if (Memoire.Meme(la, Environment.CurrentDirectory) || Memoire.Meme(la, Path.GetDirectoryName(Moi))) continue;
                            if (fin == ".cmd" && f.IndexOf('%') >= 0) continue;      // Windows y lirait le nom d'une variable
                            if (!File.Exists(f) || vus.Contains(f.ToUpperInvariant())) continue;
                            vus.Add(f.ToUpperInvariant());
                            string panne = Essayer(f);
                            if (panne == null) { nom = agent[1]; return f; }
                            nom = nom ?? agent[1];
                            Journal.Ecrire(Langue.T("agent écarté : ", "agent skipped: ") + f + "  (--version" + Langue.T(" : ", ": ") + panne + ")");
                        }
                        catch (Exception) { }                    // une entrée du PATH mal écrite
                    }
            return null;
        }

        // Lance l'agent avec « --version », sans fenêtre. null : il a rendu 0 à temps. Sinon, ce qui ne va pas ; et tout ce qu'il a lancé est arrêté.
        static string Essayer(string programme)
        {
            const int secondes = 8;
            ProcessStartInfo p = new ProcessStartInfo(programme, "--version");
            p.UseShellExecute = false;
            p.CreateNoWindow = true;
            p.RedirectStandardInput = p.RedirectStandardOutput = p.RedirectStandardError = true;
            p.WorkingDirectory = Environment.SystemDirectory;    // un .cmd cherche d'abord ses programmes dans le dossier de travail
            try
            {
                using (Process processus = Process.Start(p))
                using (Groupe g = new Groupe(processus))
                {
                    processus.StandardOutput.BaseStream.CopyToAsync(Stream.Null);      // lu et jeté : un tuyau plein le bloquerait
                    processus.StandardError.BaseStream.CopyToAsync(Stream.Null);
                    processus.StandardInput.Close();
                    if (processus.WaitForExit(secondes * 1000)) return processus.ExitCode == 0 ? null : "code " + processus.ExitCode;
                    g.Arreter();
                    return Langue.T("pas de réponse en " + secondes + " secondes", "no answer within " + secondes + " seconds");
                }
            }
            catch (Exception e) { return e.Message; }
        }

        // Ce qui ne va pas dans un chemin, ou null. L'agent le recopie dans une commande, entre guillemets : « $ », l'accent grave et les guillemets, même courbes,
        // y deviendraient un ordre. Un signe invisible (contrôle, sens du texte, fin de ligne, moitié de signe) cacherait à la personne ce qu'elle accepte.
        static string Piege(string chemin)
        {
            for (int i = 0; i < chemin.Length; i += char.IsSurrogatePair(chemin, i) ? 2 : 1)
            {
                char c = chemin[i];
                if (c == '$' || c == '`' || c == '"' || c >= '\u2018' && c <= '\u201F') return Langue.T("« " + c + " »", "\"" + c + "\"");
                UnicodeCategory genre = CharUnicodeInfo.GetUnicodeCategory(chemin, i);
                if (genre == UnicodeCategory.Control || genre == UnicodeCategory.Format || genre == UnicodeCategory.LineSeparator
                    || genre == UnicodeCategory.ParagraphSeparator || genre == UnicodeCategory.Surrogate) return Langue.T("un signe invisible", "an invisible character");
            }
            return null;
        }

        static string Moi { get { return Assembly.GetExecutingAssembly().Location; } }

        // Écrit la marche à suivre, puis ouvre l'agent dessus. La phrase rendue est celle que la fenêtre montre.
        public static Resultat Ouvrir(string adresse, string dossier)
        {
            if (!Adresse.EstOfficielle(adresse)) return Dit(Code.Adresse, null);
            string ici = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), quoi = Piege(dossier), nom;
            if (ici != "") ici = Path.Combine(ici, "cosmos-open");
            if (quoi != null) return Dit(Code.Dossier, Langue.T("son chemin contient ", "its path contains ") + quoi);
            if (ici != "" && (dossier + "\\").StartsWith(ici + "\\", StringComparison.OrdinalIgnoreCase)) return Dit(Code.Dossier, Reserve);
            quoi = Piege(Moi);
            if (quoi != null) return Dit(Code.Place, quoi);
            string programme = Trouver(out nom);
            if (programme == null) return Dit(Code.SansAgent, nom);
            try
            {
                if (ici == "") throw new DirectoryNotFoundException();
                Directory.CreateDirectory(ici);
                string fichier = Path.Combine(ici, "installer-avec-agent.md");
                byte[] tete = new UTF8Encoding(false).GetBytes("Programme : " + Moi + "\nDossier choisi : " + dossier + "\nLangue : " + Langue.T("fr", "en") + "\n\n");
                using (Stream guide = Assembly.GetExecutingAssembly().GetManifestResourceStream("INSTALLER.md"))
                using (FileStream f = File.Create(fichier))
                {
                    f.Write(tete, 0, tete.Length);
                    guide.CopyTo(f);
                }
                Journal.Ecrire(Langue.T("marche à suivre écrite dans ", "instructions written to ") + fichier);
            }
            catch (Exception e) { Journal.Ecrire(e.Message); return Dit(Code.Guide, nom); }

            ProcessStartInfo p = new ProcessStartInfo(programme, "\"" + Consigne + "\"");
            p.UseShellExecute = false;                           // ce programme-là, par son chemin entier. Cosmos.exe n'a pas de terminal : Windows en ouvre un
            p.WorkingDirectory = ici;
            Journal.Ecrire((Lanceur.SansLancer ? Langue.T("aurait ouvert ", "would have opened ") : Langue.T("ouvre ", "opens ")) + nom + Langue.T(" : ", ": ")
                + "\"" + programme + "\" " + p.Arguments + Langue.T("  (nouveau terminal, dans ", "  (new terminal, in ") + ici + ")");
            if (Lanceur.SansLancer) return Dit(Code.Bon, nom);
            try { using (Process.Start(p)) { } }
            catch (Exception e) { Journal.Ecrire(e.Message); return Dit(Code.Agent, nom); }
            return Dit(Code.Bon, nom);
        }

        public static string Verification { get { return Langue.T("Vérification de ton agent", "Checking your agent"); } }

        public static string Reserve { get { return Langue.T("Cosmos y range ses fichiers", "Cosmos keeps its own files there"); } }

        // « quoi » : le nom de l'agent, ou ce qui ne va pas dans un chemin.
        public static Resultat Dit(int code, string quoi)
        {
            return new Resultat(code,
                code == Code.Bon ? Langue.T("Ton agent (" + quoi + ") a la main.\nRéponds-lui dans sa fenêtre.\nLaisse celle-ci ouverte.", "Your agent (" + quoi + ") is in charge.\nAnswer it in its own window.\nKeep this one open.")
                : code == Code.Adresse ? Langue.T("Avec ton agent, seule l'adresse officielle est permise.", "With your agent, only the official address is allowed.")
                : code == Code.Dossier ? Langue.T("Avec ton agent, ce dossier ne convient pas : " + quoi + ". Choisis-en un autre.", "This folder will not work with your agent: " + quoi + ". Choose another one.")
                : code == Code.Place ? Langue.T("Avec ton agent, range Cosmos.exe ailleurs et rouvre-le : son chemin contient " + quoi + ".", "To use your agent, move Cosmos.exe elsewhere and reopen it: its path contains " + quoi + ".")
                : code == Code.SansAgent && quoi != null ? Langue.T(quoi + " est installé, mais ne répond pas. Répare-le ou réinstalle-le, puis réessaie.", quoi + " is installed but does not answer. Repair or reinstall it, then try again.")
                : code == Code.SansAgent ? Langue.T("Aucun agent trouvé.\nInstalle Claude Code ou Codex, puis rouvre Cosmos.", "No agent found.\nInstall Claude Code or Codex, then reopen Cosmos.")
                : code == Code.Guide ? Langue.T("Impossible d'écrire la marche à suivre dans %LOCALAPPDATA%\\cosmos-open.", "Cannot write the instructions to %LOCALAPPDATA%\\cosmos-open.")
                : Langue.T("Windows n'a pas ouvert " + quoi + ".", "Windows did not open " + quoi + "."));
        }
    }

    // ------------------------------------------------------------------ les couleurs et les traits

    enum Signe { Rien, Bon, Attention, Faux }

    static class Dessin
    {
        public static readonly Color
            Fond = Color.FromArgb(0x0b, 0x0d, 0x16), Panneau = Color.FromArgb(0x13, 0x16, 0x24), Ciel = Color.FromArgb(0x02, 0x03, 0x08),
            Encre = Color.FromArgb(0xe8, 0xeb, 0xf3), Encre2 = Color.FromArgb(0xa9, 0xb1, 0xc6), Trait = Color.FromArgb(0x39, 0x40, 0x58),
            Soleil = Color.FromArgb(0xff, 0xdf, 0xae), SurSoleil = Color.FromArgb(0x1b, 0x14, 0x08), Creux = Color.FromArgb(0x23, 0x28, 0x40),
            Bon = Color.FromArgb(0x3f, 0xd0, 0xae), Attention = Color.FromArgb(0xff, 0xa3, 0x5c), Faux = Color.FromArgb(0xff, 0x8f, 0x8f), Pris = Color.FromArgb(0x6f, 0x78, 0x90);

        public static float Echelle = 1;                         // 1 à 96 points par pouce, 1,5 à 144...

        public static int S(float x) { return (int)Math.Round(x * Echelle); }

        public static Font Police(float pixels, bool gras)
        {
            return new Font("Consolas", pixels * Echelle, gras ? FontStyle.Bold : FontStyle.Regular, GraphicsUnit.Pixel);
        }

        public const TextFormatFlags Nu = TextFormatFlags.NoPadding | TextFormatFlags.NoPrefix;

        static void Plein(Graphics g, Color c, int x, int y, int l, int h)
        {
            using (SolidBrush b = new SolidBrush(c)) g.FillRectangle(b, x, y, l, h);
        }

        // Un cadre aux coins entamés, comme ceux du lanceur.
        public static void Cadre(Graphics g, Rectangle r, Color trait, Color fond)
        {
            int p = Math.Max(1, S(2));
            Plein(g, trait, r.X + p, r.Y, r.Width - 2 * p, r.Height);
            Plein(g, trait, r.X, r.Y + p, r.Width, r.Height - 2 * p);
            Plein(g, fond, r.X + p, r.Y + p, r.Width - 2 * p, r.Height - 2 * p);
        }

        static readonly string[] coche = { "......#", ".....##", "#...##.", "##.##..", ".###...", "..#....", "......." };
        static readonly string[] alerte = { "..###..", "..###..", "..###..", "..###..", ".......", "..###..", "..###.." };
        static readonly string[] croix = { "##...##", "###.###", ".#####.", "..###..", ".#####.", "###.###", "##...##" };

        public static Color Couleur(Signe s)
        {
            return s == Signe.Bon ? Bon : s == Signe.Attention ? Attention : s == Signe.Faux ? Faux : Encre2;
        }

        public static void Picto(Graphics g, Signe s, int x, int milieu)
        {
            if (s == Signe.Rien) return;
            string[] dessin = s == Signe.Bon ? coche : s == Signe.Attention ? alerte : croix;
            int p = Math.Max(1, S(1.5f)), y = milieu - 7 * p / 2;
            for (int j = 0; j < 7; j++)
                for (int i = 0; i < 7; i++)
                    if (dessin[j][i] == '#') Plein(g, Couleur(s), x + i * p, y + j * p, p, p);
        }
    }

    // ------------------------------------------------------------------ le ciel : COSMOS en caractères, et des étoiles autour

    // Une boucle d'images numérotées. Chacune se calcule de son seul numéro : ni horloge, ni hasard.
    class CielAscii
    {
        // Les réglages de l'animation. Le haut du lanceur bouge selon les mêmes.
        public const int Images = 96, Duree = 125;               // une boucle ; la durée d'une image, en millisecondes
        const double Taches = 0.14;                              // la boule : la force des taches qui passent
        const int Tour = 48;                                     // la planète : images par tour
        const double OrbiteX = 8.5, OrbiteY = 1.7, Cote = 0.3;   // son orbite, en cases ; en dessous de « Cote », elle est vue de côté
        // Les étoiles : une étincelle toutes les 24 images, ou 32... Une liste : un tableau de nombres ferait changer plus d'octets d'une compilation à l'autre.
        static readonly List<int> rythmes = new List<int> { 24, 32, 48, 96 };
        const int Etincelle = 3;                                 // et sa durée
        const int Filante = 60, FilanteFin = 75;                 // l'étoile filante : ses images
        const int FilanteX = 82, FilantePas = 3, FilanteBas = 8; // sa colonne de départ, son pas, et quand elle descend d'une ligne

        public const int Arretee = -1;                           // le numéro du dessin arrêté

        const int Colonnes = 88, Lignes = 11, CelluleL = 7, CelluleH = 12, Haut = 2, BouleX = 20;

        static readonly Color Gris = Color.FromArgb(0x4a, 0x52, 0x72), GrisVif = Color.FromArgb(0x8a, 0x93, 0xb5), Brun = Color.FromArgb(0x8a, 0x5a, 0x2c),
            Pres = Color.FromArgb(0x3f, 0xd0, 0xae), Loin = Color.FromArgb(0x2a, 0x8f, 0x78);

        static readonly string[][] lettres = {
            new string[] { ".###.", "#...#", "#....", "#....", "#....", "#...#", ".###." },      // C
            null,                                                                              // O : la boule
            new string[] { ".####", "#....", "#....", ".###.", "....#", "....#", "####." },      // S
            new string[] { "#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#" },      // M
            new string[] { ".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###." },      // O
            new string[] { ".####", "#....", "#....", ".###.", "....#", "....#", "####." },      // S
        };

        struct Caractere { public char Signe; public Color Teinte; }

        readonly Caractere[,] fixe = new Caractere[Colonnes, Lignes];      // les lettres et les étoiles
        readonly Caractere[,] vus = new Caractere[Colonnes, Lignes];       // tous ceux de l'image du moment
        readonly bool[,] cache = new bool[Colonnes, Lignes];     // les lettres et la boule : elles cachent la planète qui passe derrière
        readonly List<Point> etoiles = new List<Point>();        // dans l'ordre de lecture

        public readonly Bitmap Vue;                              // l'image du moment, peinte
        readonly int[] points;                                   // ses points : écrire ici, c'est écrire dans Vue (la mémoire ne bouge pas, « Pinned »)
        readonly int large = Dessin.S(Colonnes * CelluleL), haute = Dessin.S(Lignes * CelluleH);

        public CielAscii()
        {
            bool[,] pris = new bool[Colonnes, Lignes];
            for (int n = 0, gauche = (Colonnes - 72) / 2; n < 6; gauche += lettres[n] == null ? 14 : 12, n++)
                for (int j = 0; j < 7; j++)
                    for (int i = 0; i < 12; i++)
                    {
                        int x = gauche + i, y = Haut + j;
                        if (lettres[n] == null ? Relief(i, j) <= 0 : i >= 10 || lettres[n][j][i / 2] != '#') continue;
                        if (lettres[n] != null) Poser(fixe, x, y, '#', Dessin.Encre);
                        cache[x, y] = true;
                        for (int a = -1; a <= 1; a++) for (int b = -2; b <= 2; b++)
                                if (x + b >= 0 && x + b < Colonnes && y + a >= 0 && y + a < Lignes) pris[x + b, y + a] = true;
                    }
            string[] palette = { "#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263" };
            Random hasard = new Random(12);                      // toujours le même tirage : les étoiles ne changent pas de place
            for (int y = 0; y < Lignes; y++)
                for (int x = 0; x < Colonnes; x++)
                {
                    double tirage = hasard.NextDouble();
                    string couleur = palette[hasard.Next(palette.Length)];
                    int forme = hasard.Next(10);
                    if (pris[x, y] || x == 0 || x == Colonnes - 1 || tirage >= 0.17) continue;
                    if (tirage < 0.075) Poser(fixe, x, y, '.', Gris);
                    else Poser(fixe, x, y, "....+++**o"[forme], ColorTranslator.FromHtml(couleur));
                    etoiles.Add(new Point(x, y));
                }
            points = new int[large * haute];
            Vue = new Bitmap(large, haute, 4 * large, PixelFormat.Format32bppRgb, GCHandle.Alloc(points, GCHandleType.Pinned).AddrOfPinnedObject());
            Montrer(Arretee);
        }

        static void Poser(Caractere[,] ou, int x, int y, char signe, Color teinte)
        {
            ou[x, y].Signe = signe;
            ou[x, y].Teinte = teinte;
        }

        // Peint l'image « n » dans Vue.
        public void Montrer(int n)
        {
            Array.Copy(fixe, vus, fixe.Length);
            Boule(n);
            if (n != Arretee)
            {
                Scintiller(n);
                if (n >= Filante && n <= FilanteFin) Filer(n - Filante);
                Planete(2 * Math.PI * n / Tour);
            }
            Peindre();
        }

        // -------------------------------------------------------------- les caractères de l'image « n »

        // Au-dessus de zéro : une case de la boule.
        static double Relief(int i, int j)
        {
            double u = (i - 5.5) / 6.0, v = (j - 3) / 3.5;
            return 1 - u * u - v * v;
        }

        static double Borne(double x) { return Math.Max(0, Math.Min(1, x)); }

        static Color Melange(Color a, Color b, double t)
        {
            return Color.FromArgb((int)(a.R + (b.R - a.R) * t), (int)(a.G + (b.G - a.G) * t), (int)(a.B + (b.B - a.B) * t));
        }

        // Une boule éclairée d'en haut à gauche. Des taches y passent de gauche à droite : elle tourne.
        void Boule(int n)
        {
            for (int j = 0; j < 7; j++)
                for (int i = 0; i < 12; i++)
                {
                    double u = (i - 5.5) / 6.0, v = (j - 3) / 3.5, w = Relief(i, j);
                    if (w <= 0) continue;
                    double jour = Borne(0.12 + 0.88 * (-0.50 * u - 0.55 * v + 0.67 * Math.Sqrt(w)));
                    if (n != Arretee) jour = Borne(jour + Taches * Math.Sin(3 * (Math.Atan2(u, Math.Sqrt(w)) - 2 * Math.PI * n / Images) + 2 * Math.Asin(v)));
                    Poser(vus, BouleX + i, Haut + j, ":-=+*oO8"[(int)(jour * 7.99)], Melange(Brun, Dessin.Soleil, Math.Min(1, jour * 1.25)));
                }
        }

        void Scintiller(int n)
        {
            for (int k = 0; k < etoiles.Count; k++)
            {
                int rythme = rythmes[k % rythmes.Count], x = etoiles[k].X, y = etoiles[k].Y;
                if ((n + k * 37 % rythme) % rythme >= Etincelle) continue;
                if (vus[x, y].Teinte == Gris) vus[x, y].Teinte = GrisVif;
                else vus[x, y].Signe = "+*+O"[".+*o".IndexOf(vus[x, y].Signe)];
            }
        }

        void Filer(int k)                                        // une tête, et cinq cases de traîne à sa droite
        {
            for (int i = 0; i < 6; i++)
            {
                int x = FilanteX - FilantePas * k + i;
                if (x > 0 && x < Colonnes - 1) Poser(vus, x, k < FilanteBas ? 0 : 1, "*==---"[i], i == 0 ? Dessin.Encre : i < 3 ? GrisVif : Gris);
            }
        }

        // Elle passe devant la boule par le bas, derrière par le haut.
        void Planete(double angle)
        {
            double devant = Math.Sin(angle);
            int x = (int)Math.Floor(BouleX + 5.5 - OrbiteX * Math.Cos(angle) + 0.5), y = (int)Math.Floor(Haut + 3 + OrbiteY * devant + 0.5);
            if (devant < 0 && cache[x, y]) return;
            Poser(vus, x, y, devant > Cote ? 'O' : devant < -Cote ? '.' : 'o', devant < -Cote ? Loin : Pres);
        }

        // -------------------------------------------------------------- les écrire

        // Windows met du temps à écrire un caractère, et les mêmes reviennent sans cesse : chacun est écrit une fois, puis recopié.
        // Il y en a quelques centaines en tout, car les couleurs de la boule sont prises sur un seul dégradé.
        readonly Dictionary<long, int[]> tampons = new Dictionary<long, int[]>();
        readonly Font police = Dessin.Police(12.7f, true);
        readonly int marge = Dessin.S(3), tamponL = Dessin.S(CelluleL) + 2 * Dessin.S(3), tamponH = Dessin.S(16);      // un caractère déborde un peu de sa case

        int[] Tampon(char signe, Color teinte)
        {
            int[] t;
            long cle = ((long)signe << 32) | (uint)teinte.ToArgb();
            if (tampons.TryGetValue(cle, out t)) return t;
            t = new int[tamponL * tamponH];
            using (Bitmap b = new Bitmap(tamponL, tamponH, PixelFormat.Format24bppRgb))
            {
                using (Graphics g = Graphics.FromImage(b))
                {
                    g.Clear(Dessin.Ciel);
                    TextRenderer.DrawText(g, signe.ToString(), police, new Point(marge, 0), teinte, Dessin.Nu | TextFormatFlags.NoClipping);
                }
                BitmapData d = b.LockBits(new Rectangle(0, 0, tamponL, tamponH), ImageLockMode.ReadOnly, PixelFormat.Format32bppRgb);
                Marshal.Copy(d.Scan0, t, 0, t.Length);
                b.UnlockBits(d);
            }
            int fond = Dessin.Ciel.ToArgb() & 0xffffff;
            for (int i = 0; i < t.Length; i++) t[i] = (t[i] & 0xffffff) == fond ? 0 : t[i] | -0x1000000;      // 0 : rien à recopier ici
            return tampons[cle] = t;
        }

        void Peindre()
        {
            int fond = Dessin.Ciel.ToArgb();
            for (int i = 0; i < points.Length; i++) points[i] = fond;
            for (int y = 0; y < Lignes; y++)
                for (int x = 0; x < Colonnes; x++)
                {
                    if (vus[x, y].Signe == 0) continue;
                    int[] t = Tampon(vus[x, y].Signe, vus[x, y].Teinte);
                    int gauche = Dessin.S(x * CelluleL) - marge, haut = Dessin.S(y * CelluleH - 1.5f);
                    for (int j = Math.Max(0, -haut); j < tamponH && haut + j < haute; j++)
                        for (int i = 0, de = j * tamponL, vers = (haut + j) * large + gauche; i < tamponL; i++)
                            if (t[de + i] != 0) points[vers + i] = t[de + i];
                }
        }
    }

    // ------------------------------------------------------------------ les éléments de la fenêtre

    class Ligne : Label                                          // un texte aligné au pixel, au milieu de sa hauteur, sur plusieurs lignes s'il le faut
    {
        public Ligne() { UseMnemonic = false; AutoSize = false; }

        protected override void OnPaint(PaintEventArgs e)
        {
            e.Graphics.Clear(BackColor);
            TextFormatFlags f = Dessin.Nu | TextFormatFlags.WordBreak;
            Size t = TextRenderer.MeasureText(e.Graphics, Text, Font, new Size(Width, 0), f);
            Rectangle r = new Rectangle(0, Math.Max(0, (Height - t.Height) / 2), Width, Height);
            if (TextAlign == ContentAlignment.MiddleRight) f |= TextFormatFlags.Right;
            TextRenderer.DrawText(e.Graphics, Text, Font, r, ForeColor, f);
        }
    }

    class Bouton : Button
    {
        public bool Creux;                                       // le second rôle : un cadre, sans fond
        bool dessus;

        public Bouton()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer, true);
            UseMnemonic = false;
            Cursor = Cursors.Hand;
        }

        protected override void OnMouseEnter(EventArgs e) { dessus = true; base.OnMouseEnter(e); Invalidate(); }
        protected override void OnMouseLeave(EventArgs e) { dessus = false; base.OnMouseLeave(e); Invalidate(); }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.Clear(BackColor);
            Rectangle tout = new Rectangle(0, 0, Width, Height);
            Color trait, fond, encre;
            if (!Enabled) { trait = Creux ? Dessin.Trait : Dessin.Creux; fond = Creux ? BackColor : Dessin.Creux; encre = Dessin.Pris; }
            else if (Creux) { trait = dessus ? Dessin.Encre2 : Dessin.Trait; fond = Dessin.Fond; encre = Dessin.Encre; }
            else { trait = fond = dessus ? Color.FromArgb(0xff, 0xec, 0xcf) : Dessin.Soleil; encre = Dessin.SurSoleil; }
            Dessin.Cadre(g, tout, trait, fond);
            if (Focused && ShowFocusCues)
            {
                int m = Dessin.S(4);
                using (Pen p = new Pen(encre, Math.Max(1, Dessin.S(1)))) g.DrawRectangle(p, m, m, Width - 2 * m - 1, Height - 2 * m - 1);
            }
            TextRenderer.DrawText(g, Text, Font, tout, encre, Dessin.Nu | TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.SingleLine);
        }
    }

    class Case : CheckBox                                        // [x] une case en caractères
    {
        public Case()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer, true);
            UseMnemonic = false;
            AutoSize = false;
            Cursor = Cursors.Hand;
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            e.Graphics.Clear(BackColor);
            TextFormatFlags f = Dessin.Nu | TextFormatFlags.VerticalCenter | TextFormatFlags.SingleLine;
            int l = TextRenderer.MeasureText(e.Graphics, "[x] ", Font, Size.Empty, f).Width;
            TextRenderer.DrawText(e.Graphics, Checked ? "[x]" : "[ ]", Font, new Rectangle(0, 0, l, Height), Dessin.Soleil, f);
            TextRenderer.DrawText(e.Graphics, Text, Font, new Rectangle(l, 0, Width - l, Height), Dessin.Encre, f);
            if (Focused && ShowFocusCues)
                using (Pen p = new Pen(Dessin.Encre2)) e.Graphics.DrawRectangle(p, 0, Height / 2 - Dessin.S(11), Width - 1, Dessin.S(22));
        }
    }

    // ------------------------------------------------------------------ ce que la fenêtre sait, et ce qu'elle en montre

    class Etat
    {
        public string AdresseTapee = Adresse.Officielle;
        public Dossier Dossier;
        public bool Retenu;                                      // ce dossier a déjà été ouvert d'ici : l'accord a été donné
        public bool Git = true;
        public bool Accord;
        public string Erreur;
        public bool ErreurAgent;                                 // cette erreur vient de l'agent, pas de la copie
        public string RefusAdresse;                              // l'agent demandé avec une autre adresse : la phrase qui refuse
        public string Agent;                                     // l'agent a la main : la phrase qui le dit
        public bool Cherche;                                     // pas encore : on vérifie qu'il répond
        public bool Confie;                                      // il a fini : la copie est là
        public bool Ailleurs;                                    // mais pas dans le dossier choisi au départ
        public int Avance = -1;                                  // pour cent, ou -1 : rien en cours
        public bool Arret;

        public bool Installe { get { return Dossier.Contenu == Contenu.Installation; } }
        public bool EnCours { get { return Avance >= 0; } }
        public string AdresseVue { get { return Installe ? Dossier.Origine ?? "" : AdresseTapee; } }
        public string AdressePropre { get { return Adresse.Lire(AdresseVue); } }
        public bool Officielle { get { return Adresse.EstOfficielle(AdressePropre); } }
        public bool GitManque { get { return !Installe && !Git; } }
        public bool DemandeAccord { get { return !Officielle && (Installe ? !Retenu : AdressePropre != null); } }
        public bool Pret { get { return Dossier.Contenu != Contenu.Refuse && (Installe || AdressePropre != null) && !GitManque && (!DemandeAccord || Accord); } }
    }

    class Fenetre : Form
    {
        const int Large = 672, Haut = 484, Marge = 28;

        readonly CielAscii ciel = new CielAscii();
        readonly Font texte = Dessin.Police(14, false), gras = Dessin.Police(14, true), petit = Dessin.Police(13, false), titre = Dessin.Police(12, true);
        readonly TextBox champAdresse, champDossier;
        readonly Ligne ligneAdresse, ligneDossier, message, pourcent;
        readonly Bouton choisir, agent, second, principal;
        readonly Case accord;
        readonly Rectangle cadreCiel, cadreAdresse, cadreDossier, cadreBas, barre;
        readonly System.Windows.Forms.Timer attente = new System.Windows.Forms.Timer(), battement = new System.Windows.Forms.Timer(), guet = new System.Windows.Forms.Timer();

        Etat etat = new Etat();
        readonly string retenu;
        readonly bool image;                                     // une capture : rien n'est lu sur le disque
        Installation travail;
        bool remplit, fermer;
        int numero;                                              // l'image du ciel, de 0 à 95

        [DllImport("dwmapi.dll")]
        static extern int DwmSetWindowAttribute(IntPtr fenetre, int attribut, ref int valeur, int taille);
        [DllImport("user32.dll")]
        static extern bool SystemParametersInfo(uint quoi, uint nombre, out bool valeur, uint suite);

        static Rectangle R(int x, int y, int l, int h) { return new Rectangle(Dessin.S(x), Dessin.S(y), Dessin.S(x + l) - Dessin.S(x), Dessin.S(y + h) - Dessin.S(y)); }

        public Fenetre(string adresse, string dossier, Etat montre)
        {
            Text = "Cosmos";
            AutoScaleMode = AutoScaleMode.None;                  // toutes les mesures passent déjà par Dessin.S
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(Dessin.S(Large), Dessin.S(Haut));
            BackColor = Dessin.Fond;
            ForeColor = Dessin.Encre;
            Font = texte;
            DoubleBuffered = true;
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); }
            catch (Exception) { }

            int l = Large - 2 * Marge;
            cadreCiel = R(Marge, 24, l, 137);
            cadreAdresse = R(Marge, 202, l, 38);
            cadreDossier = R(Marge, 296, l - 122, 38);
            cadreBas = R(Marge, 376, l, 84);
            barre = R(Marge + 20, 425, l - 40 - 140, 14);

            Titre(Langue.T("ADRESSE DU DÉPÔT", "REPOSITORY ADDRESS"), 180);
            Titre(Langue.T("DOSSIER", "FOLDER"), 274);
            champAdresse = Champ(cadreAdresse, Langue.T("Adresse du dépôt", "Repository address"));
            champDossier = Champ(cadreDossier, Langue.T("Dossier", "Folder"));
            ligneAdresse = UneLigne(R(Marge + 22, 244, l - 22, 20), petit, Dessin.Fond);
            ligneDossier = UneLigne(R(Marge + 22, 338, l - 22, 20), petit, Dessin.Fond);
            message = UneLigne(R(Marge + 42, 382, 382, 72), petit, Dessin.Panneau);
            pourcent = UneLigne(R(Marge + 20 + l - 40 - 140 - 60, 398, 60, 20), gras, Dessin.Panneau);
            pourcent.TextAlign = ContentAlignment.MiddleRight;
            pourcent.ForeColor = Dessin.Soleil;

            accord = new Case { Bounds = R(Marge + 20, 398, 400, 40), Font = texte, BackColor = Dessin.Panneau, Text = Langue.T("Je fais confiance à cette adresse", "I trust this address") };
            choisir = UnBouton(R(Marge + l - 112, 296, 112, 38), Langue.T("CHOISIR", "BROWSE"), true, Dessin.Fond);
            agent = UnBouton(Rectangle.Empty, Langue.T("AVEC MON AGENT", "WITH MY AGENT"), true, Dessin.Panneau);      // sa place dépend de l'état : voir Montrer
            second = UnBouton(R(Marge + l - 20 - 120 - 12 - 130, 396, 130, 44), "", true, Dessin.Panneau);
            principal = UnBouton(R(Marge + l - 20 - 120, 396, 120, 44), "", false, Dessin.Panneau);
            Controls.AddRange(new Control[] { champAdresse, champDossier, choisir, accord, agent, second, principal, ligneAdresse, ligneDossier, message, pourcent });
            for (int i = 0; i < Controls.Count; i++) Controls[i].TabIndex = i;
            AcceptButton = principal;
            ActiveControl = principal;

            image = montre != null;
            if (image) { etat = montre; dossier = montre.Dossier.Chemin; }
            else
            {
                retenu = Memoire.Lire();
                if (dossier == null) dossier = Dossier.Regarder(retenu).Contenu == Contenu.Installation ? retenu : Dossier.ParDefaut();
                if (adresse != null) etat.AdresseTapee = adresse;
            }
            remplit = true;
            champDossier.Text = dossier;
            remplit = false;
            Rafraichir();

            attente.Interval = 250;
            attente.Tick += delegate { Rafraichir(); };
            guet.Interval = 2000;
            guet.Tick += delegate { Guetter(); };
            battement.Interval = CielAscii.Duree;
            battement.Tick += delegate
            {
                numero = (numero + 1) % CielAscii.Images;
                ciel.Montrer(numero);
                Invalidate(cadreCiel);
            };
            champAdresse.TextChanged += delegate
            {
                if (remplit) return;
                etat.AdresseTapee = champAdresse.Text.Trim();
                etat.Accord = false;                             // une autre adresse : l'accord donné ne vaut plus
                etat.Erreur = etat.RefusAdresse = etat.Agent = null;
                Montrer();
            };
            champDossier.TextChanged += delegate
            {
                if (remplit) return;
                etat.Accord = false;
                etat.Erreur = etat.RefusAdresse = etat.Agent = null;
                etat.Confie = etat.Ailleurs = false;
                attente.Stop();
                attente.Start();
            };
            accord.CheckedChanged += delegate { if (!remplit) { etat.Accord = accord.Checked; Montrer(); } };
            choisir.Click += delegate { Choisir(); };
            agent.Click += delegate { Confier(); };
            second.Click += delegate { etat.Erreur = etat.Agent = null; Rafraichir(); };      // RÉESSAYER, ou ANNULER quand l'agent a la main
            principal.Click += delegate { Agir(); };
            foreach (TextBox c in new TextBox[] { champAdresse, champDossier })
            {
                c.GotFocus += delegate { Invalidate(); };
                c.LostFocus += delegate { Invalidate(); };
            }
        }

        void Titre(string mots, int y)
        {
            Ligne t = UneLigne(R(Marge, y, 400, 16), titre, Dessin.Fond);
            t.Text = mots;
            t.ForeColor = Dessin.Encre2;
            Controls.Add(t);
        }

        static Ligne UneLigne(Rectangle r, Font f, Color fond)
        {
            return new Ligne { Bounds = r, Font = f, BackColor = fond, ForeColor = Dessin.Encre };
        }

        TextBox Champ(Rectangle cadre, string nom)
        {
            TextBox t = new TextBox { BorderStyle = BorderStyle.None, Font = texte, BackColor = Dessin.Panneau, ForeColor = Dessin.Encre, AccessibleName = nom };
            int m = Dessin.S(13);
            t.Bounds = new Rectangle(cadre.X + m, cadre.Y + (cadre.Height - t.PreferredHeight) / 2, cadre.Width - 2 * m, t.PreferredHeight);
            return t;
        }

        Bouton UnBouton(Rectangle r, string mots, bool creux, Color fond)
        {
            return new Bouton { Bounds = r, Text = mots, Creux = creux, Font = gras, BackColor = fond };
        }

        // -------------------------------------------------------------- lire, puis montrer

        void Rafraichir()
        {
            attente.Stop();
            if (!image && !etat.EnCours)
            {
                etat.Dossier = Dossier.Regarder(champDossier.Text);
                etat.Retenu = etat.Dossier.Chemin != null && Memoire.Meme(retenu, etat.Dossier.Chemin);
                etat.Git = etat.Installe || Git.Trouver() != null;
            }
            Montrer();
        }

        Signe signeAdresse, signeDossier, signeMessage;
        bool messageVu;

        void Montrer()
        {
            Etat e = etat;
            remplit = true;
            if (champAdresse.Text.Trim() != e.AdresseVue) champAdresse.Text = e.AdresseVue;
            champAdresse.ReadOnly = e.Installe || e.EnCours || e.Agent != null;
            champAdresse.ForeColor = champAdresse.ReadOnly ? Dessin.Encre2 : Dessin.Encre;
            champDossier.ReadOnly = e.EnCours || e.Agent != null;
            champDossier.ForeColor = champDossier.ReadOnly ? Dessin.Encre2 : Dessin.Encre;
            accord.Checked = e.Accord;
            remplit = false;
            choisir.Enabled = !e.EnCours && e.Agent == null;

            if (e.Officielle) Dire(ligneAdresse, out signeAdresse, Signe.Bon, Langue.T("adresse officielle", "official address"));
            else if (e.RefusAdresse != null && !e.Installe) Dire(ligneAdresse, out signeAdresse, Signe.Faux, e.RefusAdresse);
            else if (e.Installe && e.Dossier.Origine == null) Dire(ligneAdresse, out signeAdresse, Signe.Attention, Langue.T("Rien ne dit d'où vient ce dossier.", "Nothing says where this folder comes from."));
            else if (e.AdressePropre == null && !e.Installe) Dire(ligneAdresse, out signeAdresse, Signe.Faux, Langue.T("Il faut une adresse comme https://github.com/compte/depot", "It must look like https://github.com/account/repository"));
            else Dire(ligneAdresse, out signeAdresse, Signe.Attention, Langue.T("Ce n'est pas l'adresse officielle : la copie peut être piégée.", "This is not the official address: the copy may be unsafe."));

            if (e.Dossier.Contenu == Contenu.Refuse) Dire(ligneDossier, out signeDossier, Signe.Faux, e.Dossier.Refus);
            else if (e.Installe && e.Ailleurs) Dire(ligneDossier, out signeDossier, Signe.Attention, Langue.T("Ton agent a changé de dossier : Cosmos est dans celui-ci.", "Your agent changed the folder: Cosmos is in this one."));
            else if (e.Installe) Dire(ligneDossier, out signeDossier, Signe.Bon, Langue.T("déjà installé", "already installed"));
            else if (e.Dossier.Contenu == Contenu.AMoitie && !e.EnCours) Dire(ligneDossier, out signeDossier, Signe.Attention, Langue.T("Une copie incomplète est là : elle sera mise de côté.", "An incomplete copy is there: it will be set aside."));
            else Dire(ligneDossier, out signeDossier, Signe.Rien, "");

            // en bas, une seule chose à la fois : ce qui avance, ce qui a raté, l'agent qui a la main, ce qui manque, l'accord à donner
            string dit = "";
            Signe s = Signe.Rien;
            if (e.EnCours) dit = e.Arret ? Langue.T("Arrêt", "Stopping") : e.Avance >= 100 ? Langue.T("Ouverture", "Opening") : Langue.T("Copie du dépôt", "Copying the repository");
            else if (e.Erreur != null) { dit = e.Erreur; s = Signe.Faux; }
            else if (e.Agent != null) { dit = e.Agent; s = e.Cherche ? Signe.Rien : Signe.Bon; }
            else if (e.GitManque) { dit = Langue.T("Il manque git,\nl'outil qui copie le dépôt.", "git is missing:\nit copies the repository."); s = Signe.Attention; }
            else if (e.Installe) dit = e.Confie ? Langue.T("Cosmos est prêt" + (e.Ailleurs ? ", dans un autre dossier" : "") + ".\nOuvre-le ici, pas depuis ton agent.", "Cosmos is ready" + (e.Ailleurs ? ", in another folder" : "") + ".\nOpen it here, not from your agent.") : Langue.T("Tout est prêt.", "Everything is ready.");
            else dit = Langue.T("Copie le dépôt, puis ouvre Cosmos.", "Copies the repository,\nthen opens Cosmos.");
            // Les boutons se rangent de droite à gauche, et le message prend la place qui reste. Une copie ratée a une longue phrase : pas de bouton de l'agent.
            bool attend = !e.EnCours && e.Agent != null, libre = !e.EnCours && e.Agent == null, refuse = e.Erreur != null && e.ErreurAgent;
            bool reessayer = libre && e.GitManque && !refuse, confier = libre && !e.Installe && (e.Erreur == null || refuse);
            agent.Bounds = R(reessayer ? 220 : 362, 396, 130, 44);
            message.Bounds = e.EnCours ? R(Marge + 20, 398, 300, 20) : s == Signe.Rien ? R(Marge + 20, 382, confier ? 306 : 404, 72)
                : R(Marge + 42, 382, reessayer ? (confier ? 130 : 260) : confier || attend ? 284 : 382, 72);
            accord.Bounds = R(Marge + 20, 398, confier ? 306 : 400, 40);
            message.Font = s == Signe.Rien ? texte : petit;
            Dire(message, out signeMessage, s, dit);
            message.ForeColor = s == Signe.Rien && !e.EnCours && !e.Pret ? Dessin.Encre2 : Dessin.Encre;
            pourcent.Visible = e.EnCours;
            pourcent.Text = Math.Max(0, e.Avance) + (Langue.Francais ? " %" : "%");
            bool demande = !e.EnCours && e.Erreur == null && !e.GitManque && e.DemandeAccord && e.Dossier.Contenu != Contenu.Refuse;
            accord.Visible = demande;                            // « Visible » se relit faux tant que la fenêtre n'est pas affichée : on garde la réponse à part
            message.Visible = messageVu = !demande;

            agent.Visible = confier;
            agent.Enabled = e.Dossier.Contenu != Contenu.Refuse;
            second.Visible = reessayer || attend && !e.Cherche;
            second.Text = attend ? Langue.T("ANNULER", "CANCEL") : Langue.T("RÉESSAYER", "TRY AGAIN");
            guet.Enabled = !image && e.Agent != null && !e.Cherche;
            principal.Creux = e.EnCours;
            principal.Text = e.EnCours ? Langue.T("ARRÊTER", "STOP") : e.Agent != null || e.Installe && e.Confie ? Langue.T("OUVRIR COSMOS", "OPEN COSMOS") : e.GitManque ? Langue.T("PRENDRE GIT", "GET GIT") : e.Installe ? Langue.T("OUVRIR", "OPEN") : Langue.T("INSTALLER", "INSTALL");
            principal.Enabled = e.EnCours ? !e.Arret && e.Avance < 100 : e.Agent == null && (e.GitManque || e.Pret);
            principal.Invalidate();
            Invalidate();
        }

        static void Dire(Ligne l, out Signe signe, Signe s, string mots)
        {
            signe = s;
            l.Text = mots;
            l.ForeColor = s == Signe.Bon ? Dessin.Encre2 : Dessin.Couleur(s);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            Dessin.Cadre(g, cadreCiel, Dessin.Trait, Dessin.Ciel);
            Rectangle dedans = Rectangle.Inflate(cadreCiel, -Dessin.S(2), -Dessin.S(2));
            g.SetClip(dedans);
            g.DrawImageUnscaled(ciel.Vue, cadreCiel.X + (cadreCiel.Width - ciel.Vue.Width) / 2, cadreCiel.Y + (cadreCiel.Height - ciel.Vue.Height) / 2);
            g.ResetClip();
            if (cadreCiel.Contains(e.ClipRectangle)) return;     // seul le ciel a bougé
            Dessin.Cadre(g, cadreAdresse, champAdresse.Focused && !champAdresse.ReadOnly ? Dessin.Soleil : Dessin.Trait, Dessin.Panneau);
            Dessin.Cadre(g, cadreDossier, champDossier.Focused && !champDossier.ReadOnly ? Dessin.Soleil : Dessin.Trait, Dessin.Panneau);
            Dessin.Cadre(g, cadreBas, Dessin.Trait, Dessin.Panneau);
            Dessin.Picto(g, signeAdresse, Dessin.S(Marge + 2), Dessin.S(254));
            Dessin.Picto(g, signeDossier, Dessin.S(Marge + 2), Dessin.S(348));
            if (messageVu) Dessin.Picto(g, signeMessage, Dessin.S(Marge + 20), Dessin.S(418));
            if (!etat.EnCours) return;
            int pas = Dessin.S(6), plein = Dessin.S(4), n = (barre.Width + pas - plein) / pas, faits = n * Math.Min(100, etat.Avance) / 100;
            for (int i = 0; i < n; i++)
                using (SolidBrush b = new SolidBrush(i < faits ? Dessin.Soleil : Dessin.Creux)) g.FillRectangle(b, barre.X + i * pas, barre.Y, plein, barre.Height);
        }

        // -------------------------------------------------------------- le ciel qui bouge

        // La minuterie ne tourne que si la fenêtre se voit. Moins de mouvement demandé dans Windows : le dessin arrêté, sans minuterie.
        void Animer()
        {
            if (image || !IsHandleCreated) return;
            bool permis;
            if (!SystemParametersInfo(0x1042, 0, out permis, 0)) permis = false;      // SPI_GETCLIENTAREAANIMATION
            battement.Enabled = permis && Visible && WindowState != FormWindowState.Minimized;
            ciel.Montrer(permis ? numero : CielAscii.Arretee);
            Invalidate(cadreCiel);
        }

        protected override void OnVisibleChanged(EventArgs e) { base.OnVisibleChanged(e); Animer(); }
        protected override void OnResize(EventArgs e) { base.OnResize(e); Animer(); }
        protected override void OnFormClosed(FormClosedEventArgs e) { battement.Stop(); guet.Stop(); base.OnFormClosed(e); }

        protected override void WndProc(ref Message m)
        {
            base.WndProc(ref m);
            if (m.Msg == 0x1A) Animer();                         // WM_SETTINGCHANGE : un réglage de Windows vient de changer
        }

        // -------------------------------------------------------------- agir

        void Choisir()
        {
            string choix = ChoixDossier.Demander(Handle, etat.Dossier.Chemin);
            if (choix == null) return;
            // « Documents » est déjà plein : on y fait un dossier à part.
            if (Dossier.Regarder(choix).Contenu == Contenu.Refuse) choix = Path.Combine(choix, "cosmos-open");
            champDossier.Text = choix;
            Rafraichir();
        }

        void Agir()
        {
            if (travail != null) { Arreter(); return; }
            Rafraichir();                                        // le disque a pu changer depuis le dernier regard
            if (etat.GitManque) { Lanceur.OuvrirPageGit(); return; }
            if (!etat.Pret) return;
            if (etat.Installe) { Ouvrir(); return; }

            etat.Erreur = null;
            etat.ErreurAgent = false;
            etat.Avance = 0;
            Installation i = travail = new Installation(etat.AdressePropre, etat.Dossier.Chemin, delegate(string quoi, int part) { Ici(delegate { Avancer(part); }); });
            Montrer();
            Thread fil = new Thread(delegate()
            {
                Resultat r = i.Faire();
                Ici(delegate { Finir(r); });
            });
            fil.IsBackground = true;
            fil.Start();
        }

        void Confier()                                           // AVEC MON AGENT
        {
            if (etat.Agent != null) return;                      // un seul à la fois
            Rafraichir();
            if (etat.Installe || etat.EnCours || etat.Dossier.Contenu == Contenu.Refuse) return;
            string adresse = etat.AdressePropre, dossier = etat.Dossier.Chemin;
            etat.Erreur = etat.RefusAdresse = null;
            etat.Agent = Agent.Verification;
            etat.Cherche = UseWaitCursor = true;
            Montrer();
            ActiveControl = null;
            Thread fil = new Thread(delegate()                   // un agent qui ne répond pas prend 8 secondes : la fenêtre ne doit pas se figer
            {
                Resultat r = Agent.Ouvrir(adresse, dossier);
                Ici(delegate { Rendre(r); });
            });
            fil.IsBackground = true;
            fil.Start();
        }

        void Rendre(Resultat r)                                  // l'agent est ouvert, ou refusé
        {
            etat.Cherche = UseWaitCursor = false;
            Journal.Ecrire(r.Phrase.Replace("\n", " "));
            etat.Agent = r.Code == Code.Bon ? r.Phrase : null;
            etat.RefusAdresse = r.Code == Code.Adresse ? r.Phrase : null;
            etat.Erreur = r.Code == Code.Bon || r.Code == Code.Adresse ? null : r.Phrase;
            etat.ErreurAgent = true;
            Montrer();
            if (etat.RefusAdresse != null) champAdresse.Focus();
            else if (principal.Enabled) principal.Focus();
            else ActiveControl = null;                           // plus rien à taper ici, et une touche ne doit pas tomber sur ANNULER
        }

        // L'agent a la main : la copie est-elle là ? Dans le dossier choisi, ou dans celui que Cosmos.exe a retenu depuis, si l'agent a dû en changer.
        // C'est cette fenêtre qui ouvre Cosmos, jamais l'agent : les variables de sa session passeraient au lanceur, puis à l'agent qui lit des pages d'inconnus.
        void Guetter()
        {
            if (etat.Agent == null) return;
            string la = etat.Dossier.Chemin, autre = Memoire.Lire();
            if (Dossier.Regarder(la).Contenu != Contenu.Installation)
            {
                if (Memoire.Meme(autre, retenu) || Dossier.Regarder(autre).Contenu != Contenu.Installation) return;
                la = autre;
                etat.Ailleurs = true;
            }
            Journal.Ecrire(Langue.T("copie trouvée : ", "copy found: ") + la);
            etat.Agent = null;
            etat.Confie = true;
            remplit = true;
            champDossier.Text = la;
            remplit = false;
            Rafraichir();
            if (principal.Enabled) principal.Focus();
        }

        void Ici(MethodInvoker suite)                            // revenir sur le fil de la fenêtre
        {
            try { if (!IsDisposed) BeginInvoke(suite); }
            catch (InvalidOperationException) { }                // la fenêtre vient de se fermer
        }

        void Avancer(int part)
        {
            if (travail == null || part <= etat.Avance) return;
            etat.Avance = Math.Min(99, part);
            pourcent.Text = etat.Avance + (Langue.Francais ? " %" : "%");
            Invalidate(barre);
        }

        void Finir(Resultat r)
        {
            travail = null;
            Journal.Ecrire(r.Code == Code.Bon ? Langue.T("installé", "installed") : r.Phrase.Replace("\n", " "));
            if (r.Code == Code.Bon)
            {
                etat.Avance = 100;
                Montrer();
                Ouvrir();
                return;
            }
            etat.Avance = -1;
            etat.Arret = false;
            etat.Erreur = r.Phrase;
            Rafraichir();
            if (principal.Enabled) principal.Focus();
            if (fermer) Close();
        }

        void Ouvrir()
        {
            string panne = Lanceur.Ouvrir(etat.Dossier.Chemin);
            if (panne == null) { Close(); return; }
            etat.Avance = -1;
            etat.Erreur = panne;
            Rafraichir();
        }

        void Arreter()
        {
            if (etat.Arret) return;
            etat.Arret = true;
            Montrer();
            Installation i = travail;
            ThreadPool.QueueUserWorkItem(delegate { i.Arreter(); });
        }

        // -------------------------------------------------------------- Windows

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            try { int oui = 1; DwmSetWindowAttribute(Handle, 20, ref oui, 4); }      // une barre de titre sombre
            catch (Exception) { }
        }

        protected override void OnActivated(EventArgs e)         // on revient peut-être d'avoir installé git
        {
            base.OnActivated(e);
            if (etat.GitManque && etat.Agent == null) Rafraichir();
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            if (travail != null && e.CloseReason != CloseReason.WindowsShutDown)
            {
                e.Cancel = true;                                 // d'abord arrêter git et ranger ce qu'il a commencé ; la fenêtre se ferme ensuite
                fermer = true;
                Arreter();
            }
            base.OnFormClosing(e);
        }

        // La fenêtre dessinée dans une image, sans jamais être affichée. « n » : le numéro de l'image du ciel.
        public Bitmap Capturer(int n)
        {
            ciel.Montrer(n);
            Creer(this);
            Bitmap tout = new Bitmap(Width, Height, PixelFormat.Format24bppRgb);
            DrawToBitmap(tout, new Rectangle(0, 0, Width, Height));
            Point coin = PointToScreen(Point.Empty);
            using (tout) return tout.Clone(new Rectangle(coin.X - Left, coin.Y - Top, ClientSize.Width, ClientSize.Height), tout.PixelFormat);
        }

        static void Creer(Control c)
        {
            IntPtr poignee = c.Handle;
            foreach (Control dedans in c.Controls) Creer(dedans);
        }
    }

    // ------------------------------------------------------------------ choisir un dossier, avec la fenêtre habituelle de Windows

    static class ChoixDossier
    {
        [ComImport, Guid("DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7")]
        class DialogueOuvrir { }

        [ComImport, Guid("42F85136-DB7E-439C-85F1-E4075D135FC8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IFileDialog
        {
            [PreserveSig] int Show(IntPtr parent);
            void SetFileTypes(uint n, IntPtr types);
            void SetFileTypeIndex(uint i);
            void GetFileTypeIndex(out uint i);
            void Advise(IntPtr evenements, out uint jeton);
            void Unadvise(uint jeton);
            void SetOptions(uint options);
            void GetOptions(out uint options);
            void SetDefaultFolder(IShellItem dossier);
            void SetFolder(IShellItem dossier);
            void GetFolder(out IShellItem dossier);
            void GetCurrentSelection(out IShellItem element);
            void SetFileName([MarshalAs(UnmanagedType.LPWStr)] string nom);
            void GetFileName([MarshalAs(UnmanagedType.LPWStr)] out string nom);
            void SetTitle([MarshalAs(UnmanagedType.LPWStr)] string titre);
            void SetOkButtonLabel([MarshalAs(UnmanagedType.LPWStr)] string texte);
            void SetFileNameLabel([MarshalAs(UnmanagedType.LPWStr)] string texte);
            void GetResult(out IShellItem element);
        }

        [ComImport, Guid("43826D1E-E718-42EE-BC55-A1E261C37BFE"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IShellItem
        {
            void BindToHandler(IntPtr contexte, ref Guid quoi, ref Guid genre, out IntPtr objet);
            void GetParent(out IShellItem parent);
            void GetDisplayName(uint forme, [MarshalAs(UnmanagedType.LPWStr)] out string nom);
        }

        [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
        static extern void SHCreateItemFromParsingName(string chemin, IntPtr contexte, ref Guid genre, out IShellItem element);

        const uint Dossiers = 0x20, VraisFichiers = 0x40, SansChanger = 0x8, NomDeFichier = 0x80058000;

        public static string Demander(IntPtr parent, string depart)
        {
            while (!string.IsNullOrEmpty(depart) && !Directory.Exists(depart)) depart = Path.GetDirectoryName(depart);
            try
            {
                IFileDialog d = (IFileDialog)new DialogueOuvrir();
                uint options;
                d.GetOptions(out options);
                d.SetOptions(options | Dossiers | VraisFichiers | SansChanger);
                d.SetTitle(Langue.T("Où ranger Cosmos ?", "Where should Cosmos go?"));
                IShellItem element;
                Guid genre = typeof(IShellItem).GUID;
                if (!string.IsNullOrEmpty(depart))
                {
                    SHCreateItemFromParsingName(depart, IntPtr.Zero, ref genre, out element);
                    d.SetFolder(element);
                }
                if (d.Show(parent) != 0) return null;            // annulé
                string choix;
                d.GetResult(out element);
                element.GetDisplayName(NomDeFichier, out choix);
                return choix;
            }
            catch (Exception)                                    // l'ancienne fenêtre de Windows, en secours
            {
                using (FolderBrowserDialog f = new FolderBrowserDialog())
                {
                    f.SelectedPath = depart ?? "";
                    return f.ShowDialog() == DialogResult.OK ? f.SelectedPath : null;
                }
            }
        }
    }

    // ------------------------------------------------------------------ le départ

    static class Programme
    {
        //   Cosmos.exe [--langue fr|en] [--adresse URL] [--dossier CHEMIN] [--sans-lancer] [--journal FICHIER.txt]
        //   Cosmos.exe --sans-fenetre --dossier CHEMIN [--adresse URL [--accepter-adresse]] [--sans-lancer] [--journal FICHIER.txt]
        //   Cosmos.exe --sans-fenetre --avec-agent --dossier CHEMIN [--sans-lancer] [--journal FICHIER.txt]
        //   Cosmos.exe --capture FICHIER.png [--etat NOM] [--image 0 à 95] [--echelle 1.5] [--langue fr|en]
        [STAThread]
        static int Main(string[] mots)
        {
            Dictionary<string, string> o = new Dictionary<string, string>();
            string faute = null;
            for (int i = 0; i < mots.Length; i++)
            {
                string m = mots[i];
                if (m == "--sans-fenetre" || m == "--sans-lancer" || m == "--accepter-adresse" || m == "--avec-agent") o[m] = "";
                else if ((m == "--langue" || m == "--adresse" || m == "--dossier" || m == "--journal" || m == "--capture" || m == "--etat" || m == "--image" || m == "--echelle") && i + 1 < mots.Length) o[m] = mots[++i];
                else faute = m;
            }
            if (o.ContainsKey("--langue")) Langue.Francais = o["--langue"] == "fr";
            Lanceur.SansLancer = o.ContainsKey("--sans-lancer");
            try { if (o.ContainsKey("--journal")) Journal.Ouvrir(o["--journal"]); }
            catch (Exception)
            {
                Console.Error.WriteLine(Langue.T("--journal : il faut un fichier .txt, et le droit d'y ajouter du texte", "--journal: it must be a .txt file you are allowed to add text to"));
                return Code.Options;
            }

            if (o.ContainsKey("--sans-fenetre"))
            {
                if (faute != null) return Fin(Code.Options, Langue.T("option inconnue ou incomplète : ", "unknown or incomplete option: ") + faute);
                if (!o.ContainsKey("--dossier")) return Fin(Code.Options, Langue.T("il manque --dossier", "--dossier is missing"));
                return SansFenetre(o.ContainsKey("--adresse") ? o["--adresse"] : Adresse.Officielle, o["--dossier"], o.ContainsKey("--accepter-adresse"), o.ContainsKey("--avec-agent"));
            }

            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            using (Graphics ecran = Graphics.FromHwnd(IntPtr.Zero)) Dessin.Echelle = ecran.DpiX / 96f;
            if (o.ContainsKey("--capture"))
            {
                float e;
                if (o.ContainsKey("--echelle") && float.TryParse(o["--echelle"], NumberStyles.Float, CultureInfo.InvariantCulture, out e) && e >= 1 && e <= 4) Dessin.Echelle = e;
                int n = CielAscii.Arretee;                       // sans --image : le dessin arrêté
                if (o.ContainsKey("--image") && !(int.TryParse(o["--image"], NumberStyles.None, CultureInfo.InvariantCulture, out n) && n < CielAscii.Images)) faute = "--image";
                Etat montre = Exemple(o.ContainsKey("--etat") ? o["--etat"] : "installer");
                if (faute != null || montre == null) return Fin(Code.Options, Langue.T("option ou état inconnu", "unknown option or state"));
                using (Fenetre f = new Fenetre(null, null, montre))
                using (Bitmap b = f.Capturer(n)) b.Save(o["--capture"], ImageFormat.Png);
                return Code.Bon;
            }
            Application.Run(new Fenetre(o.ContainsKey("--adresse") ? o["--adresse"] : null, o.ContainsKey("--dossier") ? o["--dossier"] : null, null));
            return Code.Bon;
        }

        static int Fin(int code, string phrase)
        {
            if (phrase != "") Journal.Ecrire(phrase.Replace("\n", " "));
            Journal.Ecrire("fin, code " + code);
            return code;
        }

        static int SansFenetre(string adresse, string dossier, bool accepte, bool confie)
        {
            Journal.Ecrire(Langue.T("adresse : ", "address: ") + adresse);
            Journal.Ecrire(Langue.T("dossier : ", "folder: ") + dossier);
            string propre = Adresse.Lire(adresse);
            if (propre == null) return Fin(Code.Adresse, Langue.T("adresse refusée : il faut https://github.com/compte/depot", "address refused: it must be https://github.com/account/repository"));
            Dossier d = Dossier.Regarder(dossier);
            if (d.Contenu == Contenu.Refuse) return Fin(Code.Dossier, Langue.T("dossier refusé : ", "folder refused: ") + d.Refus);
            if (d.Contenu == Contenu.Installation)
            {
                Journal.Ecrire(Langue.T("installation trouvée, venue de ", "installation found, from ") + (d.Origine ?? "?") + Langue.T(" : rien à copier", ": nothing to copy"));
                if (Adresse.Lire(d.Origine) != propre) return Fin(Code.Dossier, Langue.T("dossier refusé : cette installation vient d'une autre adresse", "folder refused: this installation comes from another address"));
            }
            if (confie)
            {
                Resultat a = Agent.Ouvrir(propre, d.Chemin);
                return Fin(a.Code, a.Code == Code.Bon ? "" : a.Phrase);
            }
            if (!Adresse.EstOfficielle(propre))
            {
                Journal.Ecrire(Langue.T("attention : ce n'est pas l'adresse officielle, ", "warning: this is not the official address, ") + Adresse.Officielle);
                if (!accepte) return Fin(Code.Adresse, Langue.T("adresse refusée : ajoute --accepter-adresse pour continuer", "address refused: add --accepter-adresse to go on"));
            }
            if (d.Contenu != Contenu.Installation)
            {
                Resultat r = new Installation(propre, d.Chemin, delegate { }).Faire();
                if (r.Code == Code.SansGit) Journal.Ecrire(Langue.T("git se prend ici : ", "git is available here: ") + Git.PageOfficielle);
                if (r.Code != Code.Bon) return Fin(r.Code, r.Phrase);
                Journal.Ecrire(Langue.T("installé", "installed"));
            }
            string panne = Lanceur.Ouvrir(d.Chemin);
            return panne == null ? Fin(Code.Bon, "") : Fin(Code.Lancement, panne);
        }

        // Les états montrés par --capture, avec des données d'exemple.
        static Etat Exemple(string nom)
        {
            Etat e = new Etat { Dossier = new Dossier { Chemin = @"C:\Users\moi\Documents\cosmos-open", Contenu = Contenu.Libre } };
            if (nom == "installer") return e;
            if (nom == "ouvrir") { e.Dossier.Contenu = Contenu.Installation; e.Dossier.Origine = Adresse.Officielle; e.Retenu = true; }
            else if (nom == "sans-git") e.Git = false;
            else if (nom == "autre-adresse") e.AdresseTapee = "https://github.com/quelqu-un/cosmos-open";
            else if (nom == "autre-adresse-acceptee") { e.AdresseTapee = "https://github.com/quelqu-un/cosmos-open"; e.Accord = true; }
            else if (nom == "copie") e.Avance = 45;
            else if (nom == "echec") e.Erreur = Langue.T("Pas de réseau, ou GitHub ne répond pas.\nCopie incomplète gardée : cosmos-open.incomplet-2026-12-25-120500", "No network, or GitHub is not answering.\nIncomplete copy kept: cosmos-open.incomplete-2026-12-25-120500");
            else if (nom == "refus")
            {
                e.AdresseTapee = "https://exemple.org/compte/depot";
                e.Dossier.Contenu = Contenu.Refuse;
                e.Dossier.Refus = Langue.T("Ce dossier contient déjà autre chose.", "This folder already contains something else.");
            }
            else if (nom == "agent-ouvert") e.Agent = Agent.Dit(Code.Bon, "Claude Code").Phrase;
            else if (nom == "agent-ouvert-codex") e.Agent = Agent.Dit(Code.Bon, "Codex").Phrase;
            else if (nom == "agent-fini") { e.Dossier.Contenu = Contenu.Installation; e.Dossier.Origine = Adresse.Officielle; e.Confie = true; }
            else if (nom == "agent-fini-ailleurs") { e.Dossier.Contenu = Contenu.Installation; e.Dossier.Origine = Adresse.Officielle; e.Confie = e.Ailleurs = true; }
            else if (nom == "agent-dossier") { e.ErreurAgent = true; e.Dossier.Chemin = @"C:\jeux$2024\cosmos-open"; e.Erreur = Agent.Dit(Code.Dossier, Langue.T("son chemin contient « $ »", "its path contains \"$\"")).Phrase; }
            else if (nom == "agent-dossier-invisible") { e.ErreurAgent = true; e.Erreur = Agent.Dit(Code.Dossier, Langue.T("son chemin contient un signe invisible", "its path contains an invisible character")).Phrase; }
            else if (nom == "agent-dossier-reserve") { e.ErreurAgent = true; e.Dossier.Chemin = @"C:\Users\moi\AppData\Local\cosmos-open"; e.Erreur = Agent.Dit(Code.Dossier, Agent.Reserve).Phrase; }
            else if (nom == "agent-programme") { e.ErreurAgent = true; e.Erreur = Agent.Dit(Code.Place, Langue.T("un signe invisible", "an invisible character")).Phrase; }
            else if (nom == "agent-cherche") { e.Agent = Agent.Verification; e.Cherche = true; }
            else if (nom == "agent-muet") { e.ErreurAgent = true; e.Erreur = Agent.Dit(Code.SansAgent, "Claude Code").Phrase; }
            else if (nom == "agent-absent") { e.ErreurAgent = true; e.Erreur = Agent.Dit(Code.SansAgent, null).Phrase; }
            else if (nom == "agent-absent-sans-git") { e.Git = false; e.ErreurAgent = true; e.Erreur = Agent.Dit(Code.SansAgent, null).Phrase; }
            else if (nom == "agent-adresse") { e.AdresseTapee = "https://github.com/quelqu-un/cosmos-open"; e.RefusAdresse = Agent.Dit(Code.Adresse, null).Phrase; }
            else if (nom == "agent-fichier") { e.ErreurAgent = true; e.Erreur = Agent.Dit(Code.Guide, null).Phrase; }
            else if (nom == "agent-panne") { e.ErreurAgent = true; e.Erreur = Agent.Dit(Code.Agent, "Claude Code").Phrase; }
            else return null;
            return e;
        }
    }
}
