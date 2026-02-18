import jwt
from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer  # ← IMPORT MANCANTE
from pydantic import BaseModel
from passlib.context import CryptContext
from sqlalchemy.orm import Session
from chefai.database import get_db, User

SECRET_KEY = "secretkey"  # metti in .env in produzione
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 1440  # 24 ore

pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")

credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

class TokenData(BaseModel):
    username: str | None = None

def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

# def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
#     print("Token ricevuto in get_current_user:", token[:30] + "..." if token else "NESSUN TOKEN")
#     try:
#         payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
#         username: str = payload.get("sub")
#         if username is None:
#             raise credentials_exception
#     except jwt.ExpiredSignatureError:
#         raise HTTPException(status_code=401, detail="Token scaduto")
#     except jwt.InvalidTokenError:
#         raise credentials_exception
    
#     user = db.query(User).filter(User.username == username).first()
#     if not user:
#         raise credentials_exception
#     return user