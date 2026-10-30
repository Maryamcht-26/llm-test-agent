import csv
import re
import subprocess
from pathlib import Path

from llm import demander_au_llm

PROJET = Path("projet-cible")
FICHIER_SOURCE = PROJET / "src/main/java/com/exemple/Calculatrice.java"
FICHIER_TEST = PROJET / "src/test/java/com/exemple/CalculatriceTest.java"
RAPPORT_JACOCO = PROJET / "target/site/jacoco/jacoco.csv"
RAPPORT_PIT = PROJET / "target/pit-reports/mutations.csv"

MAX_TENTATIVES = 3


# ---------- Les outils (déjà vus dans la v2) ----------

def extraire_code(reponse):
    trouve = re.search(r"```(?:java)?\s*\n(.*?)```", reponse, re.DOTALL)
    if trouve:
        return trouve.group(1).strip()
    return reponse.strip()


def lancer_tests():
    resultat = subprocess.run(
        ["cmd", "/c", "mvnw.cmd", "clean", "test"],
        cwd=PROJET, capture_output=True,
        text=True, encoding="utf-8", errors="replace",
    )
    return resultat.returncode == 0, resultat.stdout


def extraire_erreurs(sortie):
    lignes = [ligne for ligne in sortie.splitlines() if "[ERROR]" in ligne]
    return "\n".join(lignes[:40])


def prompt_generation(code_source):
    return f"""Écris des tests JUnit 5 pour cette classe Java.
Le test doit commencer par : package com.exemple;
La classe de test doit s'appeler CalculatriceTest.
Réponds uniquement avec le code Java.

{code_source}"""


def prompt_correction(code_source, code_test, erreurs):
    return f"""Tes tests JUnit 5 échouent. Corrige-les.

Règles :
- Ne modifie PAS la classe testée : elle est la référence.
- Si un test attend une mauvaise valeur, corrige la valeur attendue.
- Garde : package com.exemple; et le nom CalculatriceTest.
- Réponds uniquement avec le code Java complet corrigé.

Classe testée :
{code_source}

Tes tests actuels :
{code_test}

Erreurs Maven :
{erreurs}"""


# ---------- NOUVEAU : lire la couverture ----------

def lire_couverture(nom_classe):
    """Lit jacoco.csv et renvoie (% lignes, % branches) pour une classe."""
    with open(RAPPORT_JACOCO, encoding="utf-8") as fichier:
        for ligne in csv.DictReader(fichier): #lit le CSV ligne par ligne, et transforme chaque ligne en dictionnaire
            if ligne["CLASS"] == nom_classe:
                lignes_ok = int(ligne["LINE_COVERED"])
                lignes_ko = int(ligne["LINE_MISSED"])
                branches_ok = int(ligne["BRANCH_COVERED"])
                branches_ko = int(ligne["BRANCH_MISSED"])

                pct_lignes = 100 * lignes_ok / (lignes_ok + lignes_ko)
                if branches_ok + branches_ko == 0:
                    pct_branches = 100.0   # pas de if : rien à couvrir
                else:
                    pct_branches = 100 * branches_ok / (branches_ok + branches_ko)
                return pct_lignes, pct_branches
    return None   # classe introuvable dans le rapport

# ---------- NOUVEAU : PIT ----------

def lancer_pit():
    """Lance PIT dans le projet cible. Renvoie True si ça a marché."""
    resultat = subprocess.run(
        ["cmd", "/c", "mvnw.cmd", "test-compile",
         "org.pitest:pitest-maven:mutationCoverage"],
        cwd=PROJET, capture_output=True,
        text=True, encoding="utf-8", errors="replace",
    )
    return resultat.returncode == 0


def lire_mutations():
    """Lit mutations.csv. Renvoie (score en %, liste des mutants survivants)."""
    total = 0
    tues = 0
    survivants = []

    with open(RAPPORT_PIT, encoding="utf-8") as fichier:
        for colonnes in csv.reader(fichier):
            total += 1
            statut = colonnes[5]

            if statut in ("KILLED", "TIMED_OUT", "MEMORY_ERROR"):
                tues += 1
            else:
                survivants.append({
                    "type": colonnes[2].split(".")[-1],
                    "methode": colonnes[3],
                    "ligne": colonnes[4],
                    "statut": statut,
                })

    if total == 0:
        return 100.0, []
    return 100 * tues / total, survivants

# ---------- La boucle de l'agent ----------

code_source = FICHIER_SOURCE.read_text(encoding="utf-8")
prompt = prompt_generation(code_source)

for tentative in range(1, MAX_TENTATIVES + 1):
    print(f"\n--- Tentative {tentative}/{MAX_TENTATIVES} ---")

    code_test = extraire_code(demander_au_llm(prompt))
    FICHIER_TEST.write_text(code_test, encoding="utf-8")
    succes, sortie = lancer_tests()

    if succes:
        print(f"✅ SUCCÈS à la tentative {tentative} !")
        couverture = lire_couverture("Calculatrice")
        if couverture:
            pct_lignes, pct_branches = couverture
            print(f"📊 Couverture des lignes : {pct_lignes:.0f} %")
            print(f"📊 Couverture des branches : {pct_branches:.0f} %")
        print("🧬 Lancement de PIT (ça peut prendre un peu de temps)...")
        if lancer_pit():
            score, survivants = lire_mutations()
            print(f"🧬 Score de mutation : {score:.0f} %")
            for m in survivants:
                print(f"   ⚠️ {m['statut']} : {m['type']} dans {m['methode']}(), ligne {m['ligne']}")
        else:
            print("⚠️ PIT n'a pas pu s'exécuter.")
        break

    erreurs = extraire_erreurs(sortie)
    print("❌ Échec. Erreurs envoyées à l'IA :")
    print(erreurs)
    prompt = prompt_correction(code_source, code_test, erreurs)

else:
    print(f"\n🛑 Abandon : toujours en échec après {MAX_TENTATIVES} tentatives.")