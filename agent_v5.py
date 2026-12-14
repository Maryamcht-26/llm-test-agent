import csv
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path
import sys

from llm import demander_au_llm

DEBUT = time.perf_counter()
FICHIER_RESULTATS = Path(__file__).resolve().parent / "resultats.csv"
appels_llm = 0
tentatives_utilisees = 0

if len(sys.argv) not in (3, 4):
    print("Usage : python agent_v5.py <dossier_projet> <chemin_classe_dans_le_projet> [A|B|C]")
    print("Exemple : python agent_v5.py projet-cible src/main/java/com/exemple/Calculatrice.java C")
    raise SystemExit

PROJET = Path(sys.argv[1])
FICHIER_SOURCE = PROJET / sys.argv[2]
code_lu = FICHIER_SOURCE.read_text(encoding="utf-8")

trouve_package = re.search(r"^package\s+([\w.]+);", code_lu, re.MULTILINE)
if trouve_package is None:
    print(f"Erreur : pas de ligne 'package ...;' dans {FICHIER_SOURCE}. Classe dans le package par défaut non supportée.")
    raise SystemExit(1)
PACKAGE = trouve_package.group(1)
NOM_CLASSE = FICHIER_SOURCE.stem   
NOM_TEST = NOM_CLASSE + "Test"
FICHIER_TEST = PROJET / "src/test/java" / PACKAGE.replace(".", "/") / f"{NOM_TEST}.java"
FICHIER_TEST.parent.mkdir(parents=True, exist_ok=True)



RAPPORT_JACOCO = PROJET / "target/site/jacoco/jacoco.csv"
RAPPORT_PIT = PROJET / "target/pit-reports/mutations.csv"

MODES = {"A": (1, 0), "B": (3, 0), "C": (3, 2)}
MODE = sys.argv[3].upper() if len(sys.argv) > 3 else "C"
if MODE not in MODES:
    print("Mode inconnu. Choisis A, B ou C.")
    raise SystemExit
MAX_TENTATIVES, MAX_AMELIORATIONS = MODES[MODE]
print(f"Mode {MODE} : {MAX_TENTATIVES} tentative(s) de correction, {MAX_AMELIORATIONS} amélioration(s)")

# Explication de chaque type de faux bug, pour aider l'IA
EXPLICATIONS = {
    "ConditionalsBoundaryMutator": "une limite a été déplacée (< devient <=, > devient >=)",
    "NegateConditionalsMutator": "une condition a été inversée (== devient !=)",
    "MathMutator": "une opération a été changée (+ devient -, / devient *)",
    "PrimitiveReturnsMutator": "la méthode renvoie 0 au lieu du vrai résultat",
    "EmptyObjectReturnValsMutator": "la méthode renvoie une valeur vide",
}


# ================= OUTILS (déjà vus) =================

def appeler_llm(prompt):
    global appels_llm
    appels_llm += 1
    return demander_au_llm(prompt)


def ecrire_resultat(tests_passent, mesure=None, score_initial=None):
    """Ajoute une ligne à resultats.csv ; sans mesure, les scores restent vides."""
    nouveau = not FICHIER_RESULTATS.exists()
    scores = ["", "", "", ""]
    if mesure is not None:
        scores = [f"{v:.1f}" for v in (mesure["lignes"], mesure["branches"],
                                       score_initial, mesure["score"])]
    with open(FICHIER_RESULTATS, "a", encoding="utf-8", newline="") as fichier:
        ecrivain = csv.writer(fichier)
        if nouveau:
            ecrivain.writerow(["date", "projet", "classe", "mode", "tests_passent",
                               "tentatives_utilisees", "appels_llm", "couverture_lignes",
                               "couverture_branches", "score_initial", "score_final",
                               "temps_secondes"])
        ecrivain.writerow([datetime.now().isoformat(sep=" ", timespec="seconds"),
                           PROJET.resolve().name, NOM_CLASSE, MODE,
                           "yes" if tests_passent else "no",
                           tentatives_utilisees, appels_llm, *scores,
                           f"{time.perf_counter() - DEBUT:.1f}"])


def extraire_code(reponse):
    # Cas normal : le code est entre ``` au début et ``` à la fin
    trouve = re.search(r"```(?:java)?\s*\n(.*?)```", reponse, re.DOTALL)
    if trouve:
        return trouve.group(1).strip()

    # Cas d'une réponse coupée : un ``` au début, mais pas de ``` à la fin
    texte = reponse.strip()
    if texte.startswith("```"):
        # On garde tout ce qui vient APRÈS la première ligne (```java)
        texte = texte.split("\n", 1)[1] if "\n" in texte else ""
    return texte.strip()

SIGNES_ERREUR_DE_TESTS = ("COMPILATION ERROR", "Compilation failure",
                          "There are test failures", "Tests run:",
                          "No tests were executed", "No tests matching pattern",
                          "No tests to run")


def panne_environnement(sortie):
    """Vrai si Maven a échoué pour une raison qui ne vient pas des tests."""
    return not any(signe in sortie for signe in SIGNES_ERREUR_DE_TESTS)

def nettoyer_rapports():
    """Supprime seulement les anciens résultats (pas tout target/)."""
    for fichier in (PROJET / "target/jacoco.exec", RAPPORT_JACOCO, RAPPORT_PIT):
        for essai in range(3):
            try:
                fichier.unlink(missing_ok=True)
                break
            except PermissionError:
                time.sleep(2)  # fichier occupé : on attend un peu
        else:
            print(f"\n🛑 Impossible de supprimer {fichier.name} (fichier bloqué par un autre programme).")
            raise SystemExit(1)


def lancer_tests():
    nettoyer_rapports()
    resultat = subprocess.run(
        ["cmd", "/c", "mvnw.cmd", "test", f"-Dtest={NOM_TEST}"],
        cwd=PROJET, capture_output=True,
        text=True, encoding="utf-8", errors="replace",
    )
    succes = resultat.returncode == 0
    if not succes and panne_environnement(resultat.stdout):
        print("\n🛑 Panne de l'environnement (pas une erreur dans les tests) :")
        print(extraire_erreurs(resultat.stdout) or resultat.stderr[-500:])
        print("On arrête : l'IA ne peut pas corriger ça.")
        raise SystemExit(1)
    return succes, resultat.stdout

def extraire_erreurs(sortie):
    # Morceaux de lignes qui n'aident pas l'IA à corriger
    bruit = ("Time elapsed", "Re-run Maven", "re-run Maven", "For more information",
             "cwiki.apache.org", "See dump files", "surefire-reports")
    lignes = []
    for ligne in sortie.splitlines():
        if "[ERROR]" not in ligne:
            continue
        # Sauter le bruit : temps des tests, conseils de Maven, lignes vides
        if any(mot in ligne for mot in bruit) or ligne.strip() in ("[ERROR]", "[ERROR] -> [Help 1]"):
            continue
        # Enlever le dossier devant le nom du fichier
        ligne = re.sub(r"/?(?<![A-Za-z])[A-Za-z]:[\\/](?:[^\\/:\n]+[\\/])*", "", ligne)
        # Ne pas garder deux fois la même erreur
        if ligne not in lignes:
            lignes.append(ligne)
    return "\n".join(lignes[:15])


def lancer_pit():
    resultat = subprocess.run(
       ["cmd", "/c", "mvnw.cmd", "test-compile",
 "org.pitest:pitest-maven:mutationCoverage",
 f"-DtargetClasses={PACKAGE}.{NOM_CLASSE}",
 f"-DtargetTests={PACKAGE}.{NOM_TEST}"],
        cwd=PROJET, capture_output=True,
        text=True, encoding="utf-8", errors="replace",
    )
    return resultat.returncode == 0


def lire_couverture(nom_classe):
    with open(RAPPORT_JACOCO, encoding="utf-8") as fichier:
        for ligne in csv.DictReader(fichier):
            if ligne["CLASS"] == nom_classe:
                l_ok, l_ko = int(ligne["LINE_COVERED"]), int(ligne["LINE_MISSED"])
                b_ok, b_ko = int(ligne["BRANCH_COVERED"]), int(ligne["BRANCH_MISSED"])
                pct_lignes = 100 * l_ok / (l_ok + l_ko)
                pct_branches = 100.0 if b_ok + b_ko == 0 else 100 * b_ok / (b_ok + b_ko)
                return pct_lignes, pct_branches
    return 0.0, 0.0


def lire_mutations():
    total, tues, survivants = 0, 0, []
    with open(RAPPORT_PIT, encoding="utf-8") as fichier:
        for colonnes in csv.reader(fichier):
            total += 1
            if colonnes[5] in ("KILLED", "TIMED_OUT", "MEMORY_ERROR"):
                tues += 1
            else:
                survivants.append({
                    "type": colonnes[2].split(".")[-1],
                    "methode": colonnes[3],
                    "ligne": colonnes[4],
                    "statut": colonnes[5],
                })
    if total == 0:
        return 100.0, []
    return 100 * tues / total, survivants

def trouver_dependances():
    """Code des classes du projet utilisées par la classe testée (imports + même package)."""
    MAX_FICHIERS = 6
    MAX_CARACTERES = 9000
    candidats = []

    # 1) classes importées ("import a.b.C;") qui existent dans src/main/java
    for nom in re.findall(r"^import\s+([\w.]+);", code_lu, re.MULTILINE):
        fichier = PROJET / "src/main/java" / (nom.replace(".", "/") + ".java")
        if fichier.is_file():
            candidats.append(fichier)

    # 2) classes du même package citées par leur nom
    for fichier in sorted(FICHIER_SOURCE.parent.glob("*.java")):
        if re.search(rf"\b{fichier.stem}\b", code_lu):
            candidats.append(fichier)

    morceaux, vus, total = [], {FICHIER_SOURCE.resolve()}, 0
    for fichier in candidats:
        if fichier.resolve() in vus:
            continue
        vus.add(fichier.resolve())
        texte = f"// {fichier.name}\n" + fichier.read_text(encoding="utf-8")
        if len(morceaux) >= MAX_FICHIERS or total + len(texte) > MAX_CARACTERES:
            continue
        morceaux.append(texte)
        total += len(texte)
    return "\n\n".join(morceaux)
# ================= LES PROMPTS =================

def prompt_generation(code_source):
    return f"""Écris des tests JUnit 5 pour cette classe Java.
Le test doit commencer par : package {PACKAGE};
La classe de test doit s'appeler {NOM_TEST}.
Écris au maximum 10 tests courts et ciblés.
Si la classe a des dépendances (repository, autre service), simule-les avec Mockito : @ExtendWith(MockitoExtension.class), @Mock et @InjectMocks. Réponds uniquement avec le code Java.

{code_source}"""


def prompt_correction(code_source, code_test, erreurs):
    return f"""Tes tests JUnit 5 échouent. Corrige-les.

Règles :
- Écris au maximum 10 tests courts et ciblés.
- Ne modifie PAS la classe testée : elle est la référence.
- Si un test attend une mauvaise valeur, corrige la valeur attendue.
- Garde : package {PACKAGE}; et le nom {NOM_TEST}.
- Si la classe a des dépendances (repository, autre service), simule-les avec Mockito : @ExtendWith(MockitoExtension.class), @Mock et @InjectMocks. Réponds uniquement avec le code Java complet corrigé.

Classe testée :
{code_source}

Tes tests actuels :
{code_test}

Erreurs Maven :
{erreurs}"""


def prompt_amelioration(code_source, code_test, survivants):
    liste = "\n".join(
        f"- méthode {s['methode']}(), ligne {s['ligne']} : "
        f"{EXPLICATIONS.get(s['type'], s['type'])}"
        for s in survivants
    )
    return f"""Tes tests JUnit 5 passent, mais ils ne détectent pas ces faux bugs
(mutation testing avec PIT) :

{liste}

Ajoute des tests qui échoueraient si ces changements étaient faits dans le code.
Pense aux valeurs limites exactes.

Règles :
- Ne supprime AUCUN test existant, ajoute seulement.
- Ajoute au maximum 5 nouveaux tests courts.
- Ne modifie PAS la classe testée.
- Garde : package {PACKAGE}; et le nom {NOM_TEST}.
- Si la classe a des dépendances (repository, autre service), simule-les avec Mockito : @ExtendWith(MockitoExtension.class), @Mock et @InjectMocks. Réponds uniquement avec le code Java complet.

Classe testée :
{code_source}

Tes tests actuels :
{code_test}"""


# ================= LES GRANDES ÉTAPES =================

def generer_tests_qui_passent(code_source):
    """Étape 1 : la boucle de correction. Renvoie le code du test, ou None."""
    global tentatives_utilisees
    prompt = prompt_generation(code_source)
    for tentative in range(1, MAX_TENTATIVES + 1):
        print(f"\n--- Tentative {tentative}/{MAX_TENTATIVES} ---")
        tentatives_utilisees = tentative
        code_test = extraire_code(appeler_llm(prompt))
        FICHIER_TEST.write_text(code_test, encoding="utf-8")
        succes, sortie = lancer_tests()
        if succes:
            print(f"✅ Les tests passent (tentative {tentative})")
            return code_test
        erreurs = extraire_erreurs(sortie)
        print("❌ Échec. Erreurs envoyées à l'IA :")
        print(erreurs)
        prompt = prompt_correction(code_source, code_test, erreurs)
    return None


def mesurer():
    """Étape 2 : couverture (JaCoCo) + mutation (PIT). Renvoie un dictionnaire, ou None."""
    lignes, branches = lire_couverture(NOM_CLASSE)
    print("🧬 Lancement de PIT...")
    if not lancer_pit():
        return None
    score, survivants = lire_mutations()
    return {"lignes": lignes, "branches": branches,
            "score": score, "survivants": survivants}


def afficher(mesure):
    print(f"📊 Lignes : {mesure['lignes']:.0f} %  |  Branches : {mesure['branches']:.0f} %")
    print(f"🧬 Score de mutation : {mesure['score']:.0f} %")
    for s in mesure["survivants"]:
        print(f"   ⚠️ {s['statut']} : {s['type']} dans {s['methode']}(), ligne {s['ligne']}")


# ================= LE PROGRAMME PRINCIPAL =================

code_source = code_lu
dependances = trouver_dependances()
if dependances:
    code_source += "\n\nClasses utilisées par cette classe (pour information, ne pas les tester) :\n" + dependances
# Étape 1 : des tests qui passent
code_test = generer_tests_qui_passent(code_source)
if code_test is None:
    print(f"\n🛑 Abandon : toujours en échec après {MAX_TENTATIVES} tentatives.")
    ecrire_resultat(False)
    raise SystemExit

# Étape 2 : première mesure
print("\n📏 Mesure de la qualité...")
mesure = mesurer()
if mesure is None:
    print("⚠️ PIT n'a pas pu s'exécuter.")
    ecrire_resultat(True)
    raise SystemExit
afficher(mesure)
score_initial = mesure["score"]

# Étape 3 : la boucle d'amélioration
for essai in range(1, MAX_AMELIORATIONS + 1):
    if not mesure["survivants"]:
        print("\n🎯 Aucun mutant survivant : rien à améliorer.")
        break

    print(f"\n--- Amélioration {essai}/{MAX_AMELIORATIONS} ---")
    prompt = prompt_amelioration(code_source, code_test, mesure["survivants"])
    nouveau_test = extraire_code(appeler_llm(prompt))
    FICHIER_TEST.write_text(nouveau_test, encoding="utf-8")

    succes, _ = lancer_tests()
    if not succes:
        print("❌ Les nouveaux tests échouent : on garde les anciens.")
        FICHIER_TEST.write_text(code_test, encoding="utf-8")
        continue

    nouvelle_mesure = mesurer()
    if nouvelle_mesure is None:
        print("⚠️ PIT n'a pas pu s'exécuter : on garde les anciens tests.")
        FICHIER_TEST.write_text(code_test, encoding="utf-8")
        continue
    afficher(nouvelle_mesure)

    if nouvelle_mesure["score"] > mesure["score"]:
        print("👍 Meilleur score : on garde les nouveaux tests.")
        code_test, mesure = nouveau_test, nouvelle_mesure
    else:
        print("👎 Pas mieux : on remet les anciens tests.")
        FICHIER_TEST.write_text(code_test, encoding="utf-8")

print(f"\n🏁 Score de mutation : {score_initial:.0f} % → {mesure['score']:.0f} %")
ecrire_resultat(True, mesure, score_initial)