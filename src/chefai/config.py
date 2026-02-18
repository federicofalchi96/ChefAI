import os, json
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langfuse.langchain import CallbackHandler
from redis import Redis
from redisvl.extensions.llmcache import SemanticCache
from redisvl.utils.vectorize import OpenAITextVectorizer
from langchain_openai import OpenAIEmbeddings

# disattivare memurai, non serve più
#  docker run -d --name redis-stack -p 6379:6379 redis/redis-stack:latest
#  docker exec -it redis-stack redis-cli
# il container risulta già attivo ma spento? docker start redis-stack

load_dotenv()


# docker exec -it redis-stack redis-cli
# KEYS *

llm = ChatOpenAI(temperature=0.25, model="gpt-4o-mini",streaming=True)

DB_PATH = os.getenv("CHECKPOINT_DB")

langfuse_handler = CallbackHandler()

# configurazione redis
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

# configurazione slowapi
RATE_LIMIT_REDIS_URL = "redis://localhost:6379/3"

redis_client = Redis.from_url(REDIS_URL)

# embeddings = OpenAIEmbeddings()

embeddings = OpenAIEmbeddings(model="text-embedding-ada-002")

recipe_vectorizer = OpenAITextVectorizer(
    model="text-embedding-ada-002"
)

recipe_semantic_cache = SemanticCache(
    redis_url=REDIS_URL,
    vectorizer=recipe_vectorizer, 
    distance_threshold=0.25,
    ttl=86400*7,
    index_name="chefai:semantic_recipes", # distinguo da exact non posso cambiare redis_url
    value_serializer=lambda v: json.dumps(v),  # ← serializza dict in JSON string
    value_deserializer=lambda v: json.loads(v)  # ← deserializza da JSON string
)

# JWT manuale
SECRET_KEY = "secretkey"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 1440