import os
import sys
import time

import groq
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

def demander_au_llm(prompt):
    client = Groq(api_key=os.getenv("LLM_API_KEY"))

    # On essaie jusqu'à 3 fois
    for essai in range(1, 4):
        try:
            reponse = client.chat.completions.create(
                model=os.getenv("LLM_MODEL"),
                messages=[{"role": "user", "content": prompt}],
            )
            break  # ça a marché : on sort de la boucle

        except groq.RateLimitError:
            # Erreur 429 : trop de tokens CETTE minute -> on attend
            print(f"⏳ Limite Groq atteinte, j'attends 60 s ({essai}/3)...")
            time.sleep(60)

        except groq.APIStatusError as erreur:
            if erreur.status_code == 413:
                # Erreur 413 : CE message est trop gros -> attendre ne sert à rien
                print("🛑 Message trop gros pour Groq gratuit (limite 8000 tokens/min) :")
                print(erreur.message)
                sys.exit(2)
            raise  # une autre erreur : on la laisse remonter

    else:
        # On arrive ici seulement si les 3 essais ont échoué (jamais de "break")
        print("🛑 Groq refuse toujours après 3 essais.")
        sys.exit(2)

    choix = reponse.choices[0]
    if choix.finish_reason == "length":
        print("⚠️ Réponse de l'IA coupée : elle était trop longue.")
    print(f"🔢 Tokens utilisés : {reponse.usage.total_tokens}")
    return choix.message.content