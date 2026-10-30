import re
import subprocess
from pathlib import Path

from llm import demander_au_llm

# --- Où sont les fichiers ---
PROJET = Path("projet-cible")
FICHIER_SOURCE = PROJET / "src/main/java/com/exemple/Calculatrice.java"
FICHIER_TEST = PROJET / "src/test/java/com/exemple/CalculatriceTest.java"


def extraire_code(reponse):
    """Piège 1 : enlever les balises ```java ... ``` autour du code."""
    trouve = re.search(r"```(?:java)?\s*\n(.*?)```", reponse, re.DOTALL)
    if trouve:
        return trouve.group(1).strip()
    return reponse.strip()   # pas de balises : on garde tout


def lancer_tests():
    """Lance Maven dans le projet cible et renvoie (succès ?, texte affiché)."""
    resultat = subprocess.run(
        ["cmd", "/c", "mvnw.cmd", "test"],
        cwd=PROJET,              # exécuter DANS le dossier projet-cible
        capture_output=True,     # récupérer ce que Maven affiche
        text=True, encoding="utf-8", errors="replace",
    )
    return resultat.returncode == 0, resultat.stdout


# 1. Lire la classe à tester
code_source = FICHIER_SOURCE.read_text(encoding="utf-8")

# 2. Demander les tests (piège 2 : on précise le package)
prompt = f"""Écris des tests JUnit 5 pour cette classe Java.
Le test doit commencer par : package com.exemple;
La classe de test doit s'appeler CalculatriceTest.
Réponds uniquement avec le code Java.

{code_source}"""

print("1. Demande des tests à l'IA...")
reponse = demander_au_llm(prompt)

# 3. Nettoyer et écrire le fichier de test
code_test = extraire_code(reponse)
FICHIER_TEST.write_text(code_test, encoding="utf-8")
print(f"2. Tests écrits dans {FICHIER_TEST}")

# 4. Lancer Maven pour vérifier (piège 4 : on exécute pour de vrai)
print("3. Lancement des tests avec Maven...")
succes, sortie = lancer_tests()

# 5. Afficher le verdict
if succes:
    print("✅ SUCCÈS : les tests compilent et passent !")
else:
    print("❌ ÉCHEC. Fin de la sortie Maven :")
    print("\n".join(sortie.splitlines()[-30:]))