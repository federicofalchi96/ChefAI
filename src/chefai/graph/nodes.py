from .state import ChefState
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser
from ..config import llm, redis_client, recipe_semantic_cache
from langchain_core.messages import AIMessage
import json
from hashlib import md5

recipe_parser = JsonOutputParser()

def get_exact_cache_key(prefs:dict, ingredients:list[str]) -> str:
    key_str = json.dumps(prefs, sort_keys=True) + json.dumps(sorted(ingredients))
    return "ricetta_exact: " + md5(key_str.encode()).hexdigest()

def generate_recipe_node(state: ChefState):
    # Costruiamo un prompt contestualizzato
    prefs = state.get("preferences", {})
    ingredients = state.get("available_ingredients", [])

    # proviamo cache esatta
    exact_key = get_exact_cache_key(prefs, ingredients)
    cached_exact = redis_client.get(exact_key)

    if cached_exact:
        print("HIT! Cache esatta")
        recipe = json.loads(cached_exact)
        return {
            "messages": [AIMessage(content="Ricetta trovata in cache! Ecco la proposta:")],
            "proposed_recipe": recipe,
            "needs_review": True
        }
    
    # proviamo semantic
    query_text = f"Ricetta {prefs.get('diet', 'normal')} con ingredienti: {', '.join(ingredients)}"
    cached_semantic = recipe_semantic_cache.check(query_text)
    
    if cached_semantic:
        print("Semantic cache HIT!")    
        # Con value_serializer/deserializer impostati, cached_semantic è già un dict
        recipe = cached_semantic
        # Debug per vedere cosa arriva
        print("Recipe recuperata dalla cache semantica:", recipe.get("title", "senza titolo"))
        # Salva anche in cache esatta per velocità futura (opzionale ma utile)
        redis_client.setex(exact_key, 86400 * 3, json.dumps(recipe))
        return {
            "messages": [AIMessage(content="Ricetta simile trovata in cache!")],
            "proposed_recipe": recipe,
            "needs_review": True
        } 
        # genero ricetta -> spendo token

    system_prompt = """Sei un cuoco esperto italiano.
        Genera una ricetta REALISTICA e dettagliata basata su:
        - Preferenze utente: {preferences}
        - Ingredienti disponibili: {ingredients}

        Output SOLO JSON strutturato:
        {{
        "title": "Nome della ricetta",
        "description": "Breve intro",
        "ingredients": ["ingrediente 1 con quantità", ...],
        "steps": ["Passo 1...", "Passo 2..."],
        "time": "30 minuti",
        "servings": 4,
        "notes": "eventuali consigli o varianti"
        }}
        Non aggiungere altro testo fuori dal JSON."""

    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt),
        ("placeholder", "{messages}"),  # include storico chat
    ])

    chain = prompt | llm | recipe_parser   # ← forza output JSON

    # Input: ultimo messaggio utente + contesto
    response = chain.invoke({
        "preferences": prefs,
        "ingredients": ", ".join(ingredients) if ingredients else "nessuno specificato",
        "messages": state["messages"]
    })

    # response è già dict grazie a JsonOutputParser
    print("Tipo di response:", type(response))
    print("Chiavi di response:", response.keys() if hasattr(response, 'keys') else "non ha keys")
    print("Esempio contenuto:", response)

    recipe = dict(response)

    print("Tipo di recipe dopo dict:", type(recipe))
    print("Chiavi di recipe:", recipe.keys())
    print("Esempio recipe:", recipe)

    #salvo in cache
    redis_client.setex(exact_key, 86400 * 3, json.dumps(recipe))
    # Salva in semantic cache – dict puro per evitare errori CacheEntry
    recipe_semantic_cache.store(query_text, recipe)

    return {
        "messages": [AIMessage(content=f"Ricetta proposta: **{recipe['title']}**\n\n{recipe['description']}", name="Chef")],
        "proposed_recipe": recipe,
        "needs_human_review": True,          # attiva interrupt
        "approved": None,                    # resetta se c'era un vecchio valore
        "feedback": None
    }


def human_review_node(state: ChefState):
    # Questo nodo viene eseguito SOLO DOPO che l'utente ha fatto resume con approved/feedback
    approved = state.get("approved", False)
    feedback = state.get("feedback", "")

    if approved:
        msg = "Ricetta **approvata** dall'utente! Procediamo con questa versione."
    else:
        msg = f"Ricetta **rifiutata**. Feedback: {feedback}\nTornerò a generarne una nuova se necessario."

    return {
        "messages": [AIMessage(content=msg, name="Chef")],
        # Puoi decidere se resettare proposed_recipe o meno
        # "proposed_recipe": None if not approved else state["proposed_recipe"]
    }

def finalize_node(state: ChefState):
    # Nodo finale: riassunto + saluti
    recipe = state.get("proposed_recipe", {})
    title = recipe.get("title", "Ricetta finale")

    summary = f"""Ottimo! Ecco la tua ricetta finale:
        **{title}**
        Ingredienti: {', '.join(recipe.get('ingredients', []))}
        Passi: {len(recipe.get('steps', []))} step

        Buon appetito! Se vuoi altre varianti dimmi pure."""

    return {
        "messages": [AIMessage(content=summary, name="Chef")],
        "needs_human_review": False
    }