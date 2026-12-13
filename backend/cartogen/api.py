"""API FastAPI. Squelette des contrats ; l'implémentation est branchée par l'orchestrateur."""
from __future__ import annotations

from fastapi import FastAPI, HTTPException

from .schemas import (
    AddressHit, CommuneInfo, CommuneSuggestion, Filament, GenerateResponse,
    Preview2D, Settings, DEFAULT_FILAMENTS,
)

app = FastAPI(title="Cartogen", version="0.1.0")


def _todo():
    raise HTTPException(501, "Non implémenté")


@app.get("/api/communes", response_model=list[CommuneSuggestion])
def communes(q: str):
    _todo()


@app.get("/api/addresses", response_model=list[AddressHit])
def addresses(q: str, insee: str | None = None):
    _todo()


@app.post("/api/load/{insee}", response_model=CommuneInfo)
def load(insee: str, force: bool = False):
    _todo()


@app.get("/api/filaments/defaults", response_model=list[Filament])
def filament_defaults():
    return DEFAULT_FILAMENTS


@app.post("/api/preview2d", response_model=Preview2D)
def preview2d(settings: Settings):
    _todo()


@app.post("/api/generate", response_model=GenerateResponse)
def generate(settings: Settings):
    _todo()
