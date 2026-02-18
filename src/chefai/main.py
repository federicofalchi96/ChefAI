from fastapi import FastAPI, HTTPException, Request, Depends, Form
from fastapi.responses import StreamingResponse
from fastapi.security import OAuth2PasswordBearer  # ← per token Bearer
from contextlib import asynccontextmanager
import json
import uuid
import jwt  # ← per creare/verificare token JWT
from passlib.context import CryptContext  # ← per hash password
from sqlalchemy.orm import Session
from chefai.graph.graph import workflow
from chefai.schemas.request import ChatRequest, ResumeRequest
from chefai.schemas.auth import UserRegister, UserLogin  # crea questo se non c'è
from chefai.database import get_db, User  # il tuo database.py
from chefai.config import DB_PATH, RATE_LIMIT_REDIS_URL
from langfuse.langchain import CallbackHandler
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from chefai.config import SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES
from chefai.auth import create_access_token, credentials_exception, oauth2_scheme
# slowapi vuole sempre request nelle chiamate

langfuse_handler = CallbackHandler()


def rate_limit_key(request: Request):
    return request.state.rate_limit or "5/minute"  # fallback se non settato

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    print("Token ricevuto in get_current_user:", token + "..." if token else "NESSUN TOKEN")
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")  # ← qui prende "falchi"
        print(username)
        if username is None:
            raise credentials_exception
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "Token scaduto")
    except jwt.InvalidTokenError:
        raise credentials_exception
    
    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise credentials_exception
    return user  # restituisce oggetto User con username="falchi", tier, ecc.

limiter = Limiter(
    key_func=rate_limit_key, # limite per username
    storage_uri=RATE_LIMIT_REDIS_URL
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Avvio → inizializzo checkpointer e compilo grafo UNA VOLTA")
    async with AsyncSqliteSaver.from_conn_string(DB_PATH) as checkpointer:
        compiled_graph = workflow.compile(
            checkpointer=checkpointer,
            interrupt_before=["human_review"]
        )
        app.state.graph = compiled_graph
        print("Grafo compilato e salvato in app.state.graph")
        yield 
    print("Shutdown → checkpointer chiuso automaticamente")

app = FastAPI(
    title="Personal AI Chef - LangGraph + FastAPI",
    description="Agente chef che ricorda preferenze, restituisce ricette e richiede approvazione umana",
    version="0.1.0",
    lifespan=lifespan
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

pwd_context = CryptContext(schemes=['argon2'], deprecated="auto")

@app.middleware("http")
async def auth_and_db_middleware(request: Request, call_next):
    # default per utenti anonimi
    request.state.user = None
    request.state.rate_limit = "5/minute"

    # DB
    db = next(get_db())
    request.state.db = db

    # JWT
    auth = request.headers.get("Authorization")
    if auth and auth.startswith("Bearer "):
        token = auth.replace("Bearer ", "")
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
            username = payload.get("sub")
            request.state.user = username

            user = db.query(User).filter(User.username == username).first()
            if user:
                request.state.rate_limit = (
                    "60/hour" if user.tier == "pro" else "10/hour"
                )
        except jwt.PyJWTError:
            pass

    response = await call_next(request)
    db.close()
    return response


@app.post("/register")
def register(user: UserRegister, db: Session = Depends(get_db)):
    if db.query(User).filter(User.username == user.username).first():
        raise HTTPException(400, "Username già registrato")
    
    hashed_password = pwd_context.hash(user.password)
    new_user = User(
        username=user.username,
        hashed_password=hashed_password,
        tier="free"
    )
    db.add(new_user)
    db.commit()
    return {"message": "Registrazione completata"}

@app.post("/login")
def login(user: UserLogin, db:Session = Depends(get_db)):
    db_user = db.query(User).filter(User.username == user.username).first()
    if not db_user or not pwd_context.verify(user.password, db_user.hashed_password):
        raise HTTPException(401, "Credenziali Errate!")
    access_token = create_access_token(data={"sub": user.username})
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "tier": db_user.tier
    }

# def get_user_tier_limit():
#     request = Limiter._current_request
#     username = getattr(request.state, "user", None)

#     if not username:
#         return "5/minute"

#     db: Session = request.state.db
#     user = db.query(User).filter(User.username == username).first()

#     return "60/hour" if user and user.tier == "pro" else "10/hour"


@app.post("/chat")
@limiter.limit("10/hour")  # limite base, ma key_func decide il vero limite per utente/tier
async def chat(request: Request, body: ChatRequest, current_user = Depends(get_current_user), db: Session = Depends(get_db)):

    graph = app.state.graph
    user_id = current_user.username or "anonymous"
    session_id = body.session_id or str(uuid.uuid4())
    thread_id = f"{user_id}__{session_id}"  # Meglio con doppio underscore per chiarezza

    config = {"configurable": {"thread_id": thread_id}, "callbacks": [langfuse_handler]}

    async def event_generator():
        try:
            events = graph.astream(
                {"messages": [{"role": "user", "content": body.message}]},
                config=config,
                stream_mode="updates"  # O "messages" se preferisci solo nuovi messaggi
            )

            async for event in events:
                if "messages" in event:
                    msg = event["messages"][-1]
                    if msg.content:  # Evita messaggi vuoti
                        yield f"data: {json.dumps({'content': msg.content})}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as e:
            yield f"data: {{'error': '{str(e)}'}}\n\n"  

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.post("/resume/{thread_id}")
@limiter.limit("10/hour")  # limite base, ma key_func decide il vero limite per utente/tier
async def resume(request: Request, thread_id: str, req: ResumeRequest):
    graph = app.state.graph

    config = {"configurable": {"thread_id": thread_id}, "callbacks": [langfuse_handler]}

    try:
        state = await graph.aget_state(config)

        if not state or not state.next or state.next[0] != "human_review":
            raise HTTPException(400, "Nessun interrupt attivo o non in fase di review")

        update_values = {
            "approved": req.approved,
            "feedback": req.feedback,
            "needs_human_review": not req.approved
        }

        await graph.aupdate_state(config, update_values, as_node="human_review")  
        async def resume_generator():
            async for event in graph.astream(None, config, stream_mode="updates"):
                if "messages" in event and event["messages"]:
                    msg = event["messages"][-1]
                    if msg.content:
                        yield f"data: {json.dumps({'content': msg.content})}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(resume_generator(), media_type="text/event-stream")

    except Exception as e:
        raise HTTPException(500, detail=str(e))
    

@app.get("/state/{thread_id}")
async def get_state(thread_id: str):
    graph = app.state.graph
    config = {"configurable": {"thread_id": thread_id}, "callbacks": [langfuse_handler]}

    try:
        state = await graph.aget_state(config)
        if not state:
            return {"error": "Sessione non trovata"}
        return state.values
    except Exception as e:
        return {"error": str(e)}
    
# CLIENT
#   |
#   |  Authorization: Bearer JWT
#   v
# MIDDLEWARE
#   ├─ apre DB
#   ├─ decodifica JWT
#   ├─ trova user
#   ├─ legge tier
#   └─ decide rate_limit
#   |
#   v
# SLOWAPI DECORATOR
#   ├─ legge request.state.rate_limit
#   ├─ usa Redis
#   └─ blocca se superato
#   |
#   v
# ROUTE
#   ├─ usa graph
#   ├─ usa thread_id
#   └─ stream risposta
