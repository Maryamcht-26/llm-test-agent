import os
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

def demander_au_llm(prompt):
    client = Groq(api_key=os.getenv("LLM_API_KEY"))
    reponse = client.chat.completions.create(
        model=os.getenv("LLM_MODEL"),
        messages=[{"role": "user", "content": prompt}],
    )
    return reponse.choices[0].message.content
