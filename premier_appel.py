import os
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

# ---------------------------------------------------------
# La SEULE partie qui dépend du fournisseur d'IA.
# Pour changer de fournisseur, on ne modifie que cette fonction.
# ---------------------------------------------------------
def demander_au_llm(prompt):
    client = Groq(api_key=os.getenv("LLM_API_KEY"))
    reponse = client.chat.completions.create(
        model=os.getenv("LLM_MODEL"),
        messages=[{"role": "user", "content": prompt}],
    )
    return reponse.choices[0].message.content


# ---------------------------------------------------------
# Le reste du programme ne sait pas QUI répond. Il appelle juste la fonction.
# ---------------------------------------------------------
code_java = """
public class Calculatrice {
    public int diviser(int a, int b) {
        if (b == 0) {
            throw new IllegalArgumentException("Division par zéro");
        }
        return a / b;
    }
}
"""

prompt = f"""Écris des tests JUnit 5 pour cette classe Java.
Réponds uniquement avec le code Java, sans explication.

{code_java}"""

print(demander_au_llm(prompt))