import re
import subprocess
from pathlib import Path

from llm import demander_au_llm

PROJET = Path("projet-cible")
FICHIER_SOURCE = PROJET / "src/main/java/com/exemple/Calculatrice.java"
FICHIER_TEST = PROJET / "src/test/java/com/exemple/CalculatriceTest.java"

MAX_TENTATIVES = 3
SABOTAGE_DEMO = True   # mettre False une fois la démo terminée


# ---------- Les outils (déjà vus dans la v1) ----------

def extraire_code(reponse):
    trouve = re.search(r"```(?:java)?\s*\n(.*?)```", reponse, re.DOTALL)
    if trouve:
        return trouve.group(1).strip()
    return reponse.strip()


def lancer_tests():
    resultat = subprocess.run(
        ["cmd", "/c", "mvnw.cmd", "test"],
        cwd=PROJET, capture_output=True,
        text=True, encoding="utf-8", errors="replace",
    )
    return resultat.returncode == 0, resultat.stdout


# ---------- Les nouveautés ----------

def extraire_erreurs(sortie):
    """Garde seulement les lignes [ERROR] de Maven (max 40)."""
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


# ---------- La boucle de l'agent ----------

code_source = FICHIER_SOURCE.read_text(encoding="utf-8")
prompt = prompt_generation(code_source)

for tentative in range(1, MAX_TENTATIVES + 1):
    print(f"\n--- Tentative {tentative}/{MAX_TENTATIVES} ---")

    code_test = extraire_code(demander_au_llm(prompt))

    # Sabotage volontaire, seulement à la 1re tentative (pour la démo)
    if SABOTAGE_DEMO and tentative == 1 and "assertEquals(" in code_test:
        code_test = code_test.replace("assertEquals(", "assertEquals(999 + ", 1)
        print("(démo) J'ai saboté un assertEquals pour provoquer un échec.")

    FICHIER_TEST.write_text(code_test, encoding="utf-8")
    succes, sortie = lancer_tests()

    if succes:
        print(f"✅ SUCCÈS à la tentative {tentative} !")
        break

    erreurs = extraire_erreurs(sortie)
    print("❌ Échec. Erreurs envoyées à l'IA :")
    print(erreurs)

    # La prochaine tentative sera une CORRECTION, pas une nouvelle génération
    prompt = prompt_correction(code_source, code_test, erreurs)

else:
    print(f"\n🛑 Abandon : toujours en échec après {MAX_TENTATIVES} tentatives.")