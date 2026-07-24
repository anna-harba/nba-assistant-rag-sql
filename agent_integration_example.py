from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from sql_tool import get_sql_tool

model = ChatOpenAI(model="gpt-4o-mini", temperature=0)

tools = [get_sql_tool()]

system_prompt = """
Tu es l'assistant RAG du Projet 10.
- Pour les questions chiffrées, statistiques, classements, comparaisons domicile/extérieur, moyennes ou pourcentages, utilise basketball_sql_tool.
- Pour les questions documentaires ou explicatives, utilise le RAG existant.
- Quand le Tool SQL retourne un résultat, synthétise en français et mentionne les valeurs importantes.
- Ne montre la requête SQL que si l'utilisateur la demande ou si elle aide à justifier la réponse.
"""

agent = create_agent(model=model, tools=tools, system_prompt=system_prompt)

# Exemple:
# response = agent.invoke({"messages": [{"role": "user", "content": "Qui est le meilleur shooter à 3 points à domicile ?"}]})
# print(response)
