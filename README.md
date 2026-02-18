# ChefAI – Personal AI Chef

Agente AI per generare ricette personalizzate con memoria delle preferenze utente, cache semantica (RedisVL), interrupt umano per approvazione, autenticazione JWT e rate limiting.

## Tecnologie principali

- FastAPI
- LangGraph (per il flusso agente)
- LangChain / LLM (OpenAI / Grok / altro)
- Redis + RedisVL (cache esatta + semantica)
- SQLite (utenti e checkpoint conversazioni)
- Poetry (gestione dipendenze)
- LangGraph Studio (debug visuale)

## Installazione

1. Clona il repo

```bash
git clone https://github.com/tuo-username/chefai.git
cd chefai

Installa dipendenze

Bashpoetry install

Avvia Redis (persistente)

Bashdocker run -d --name redis-chefai -p 6379:6379 -v chefai-redis-data:/data redis/redis-stack:latest redis-server --protected-mode no --appendonly yes --save 60 1
docker update --restart=unless-stopped redis-chefai

Avvia l’app

Bashpoetry run uvicorn chefai.main:app --reload --port 8080
Vai su http://127.0.0.1:8080/docs
Struttura del progetto

src/chefai/main.py – FastAPI app + endpoint
src/chefai/graph/ – grafo LangGraph (workflow, nodi, stato)
src/chefai/auth.py – JWT + registrazione/login
src/chefai/config.py – LLM, Redis, cache semantica
tests/ – test pytest


Descrizione

ChefAI è un assistente personale per la cucina basato su un agente AI conversazionale avanzato, progettato per generare ricette personalizzate tenendo conto delle preferenze dell'utente, ingredienti disponibili, restrizioni dietetiche e storico delle conversazioni.

Caratteristiche principali

- Conversazione con memoria
  Ricorda preferenze alimentari, allergie, ingredienti preferiti/evitati e feedback precedenti grazie a LangGraph + checkpoint persistenti (SQLite)
- Generazione ricette strutturata
  Output sempre in formato JSON ben definito (titolo, descrizione, ingredienti con quantità, passi, tempo, porzioni, note)
  Usa LLM con structured output (Pydantic + JsonOutputParser)
- Approvazione umana obbligatoria
  Dopo aver proposto una ricetta, l'agente si interrompe e aspetta approvazione/revisione dall'utente (interrupt + resume)
- Autenticazione e personalizzazione
  Registrazione / login con JWT
  Tier utente (free/pro) → limiti diversi di richieste/ora
- Rate limiting intelligente
  SlowAPI + Redis (limiti diversi per tier: es. 10/ora free, 60/ora pro)
- Cache a due livelli
  Cache esatta (Redis DB 0): ricette identiche → hit velocissimo
  Cache semantica (RedisVL DB 1): ricette simili → embeddings vettoriali + ricerca approssimata

- Debug visuale
  Supporto LangGraph Studio per visualizzare grafo, testare rami condizionali (es. diversi percorsi in base a which), interrupt e stato
