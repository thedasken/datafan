from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    # Startup
    yield
    # Shutdown


app = FastAPI(lifespan=lifespan)

@app.get("/")
async def root() -> dict[str, str]:
    return {"message": "API is up and running."}
