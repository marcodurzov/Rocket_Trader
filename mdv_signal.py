"""Copied verbatim from marcodurzov/mdv-ps-jefe-maestro core/system/mdv_signal.py @ bafb0bf (2026-12-03).
Contrato común de sugerencias MDV Predictive Systems — `mdv-signal-v1`.

Todos los motores (MDV PS Loterías, Rocket Bet, Rocket Trader y los que vengan) entregan sus
sugerencias con ESTE formato, para que la futura plataforma MDV Predictive Systems las lea sin
adaptar nada. Documento: docs/MDV_SIGNAL_CONTRACT.md. Este archivo no depende de nada fuera
de la biblioteca estándar: se puede copiar tal cual a otro repositorio.

Reglas del contrato (resumen):
  1. Una señal se SELLA (sha256 de su JSON canónico) antes del evento; nunca se edita después.
     Correcciones = nueva señal con `supersedes`.
  2. `evidence.status` dice honestamente qué tan probada está la idea:
     VALIDATED (pasó prerregistro + Holm/holdout/prospectivo), DESCRIPTIVE (cálculo exacto, p. ej.
     valor esperado; no es una predicción), EXPLORATORY (sin validar: nunca se vende como recomendación).
  3. `action` es una de: PLAY, SKIP, WATCH, BET, BUY, SELL, HOLD, INFO.
  4. El resultado se registra aparte (`outcome` en una línea nueva de la bitácora, misma `signal_id`).
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "mdv-signal-v1"
ACTIONS = {"PLAY", "SKIP", "WATCH", "BET", "BUY", "SELL", "HOLD", "INFO"}
DOMAINS = {"loteria", "deportes", "bolsa", "otro"}
EVIDENCE = {"VALIDATED", "DESCRIPTIVE", "EXPLORATORY"}
RISK = {"bajo", "medio", "alto", "muy_alto"}
REQUIRED = ("schema", "signal_id", "engine", "domain", "market", "event", "action", "selection",
            "metrics", "evidence", "risk", "created_at", "expires_at", "sealed_sha256")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _canonical(obj: dict) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def make_signal(*, engine: str, domain: str, market: str, event: dict, action: str, selection: dict,
                metrics: dict, evidence: dict, risk: dict, expires_at: str, stake_guidance: dict | None = None,
                summary: str = "", supersedes: str | None = None, created_at: str | None = None) -> dict:
    """Crea y sella una señal. `event` debe traer al menos id y name; `evidence` al menos status y ref."""
    body = {
        "schema": SCHEMA, "engine": engine, "domain": domain, "market": market, "event": event,
        "action": action, "selection": selection, "stake_guidance": stake_guidance or {},
        "metrics": metrics, "evidence": evidence, "risk": risk, "summary": summary,
        "supersedes": supersedes, "created_at": created_at or _now(), "expires_at": expires_at,
    }
    key = f"{engine}|{market}|{event.get('id')}|{action}|{_canonical(selection)}"
    body["signal_id"] = hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
    body["sealed_sha256"] = hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest()
    validate(body)
    return body


def verify_seal(sig: dict) -> bool:
    body = {k: v for k, v in sig.items() if k != "sealed_sha256"}
    return hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest() == sig.get("sealed_sha256")


def validate(sig: dict) -> None:
    missing = [k for k in REQUIRED if k not in sig]
    if missing:
        raise ValueError(f"señal incompleta, faltan: {missing}")
    if sig["schema"] != SCHEMA:
        raise ValueError("schema desconocido")
    if sig["action"] not in ACTIONS:
        raise ValueError(f"action inválida: {sig['action']}")
    if sig["domain"] not in DOMAINS:
        raise ValueError(f"domain inválido: {sig['domain']}")
    if sig["evidence"].get("status") not in EVIDENCE:
        raise ValueError("evidence.status inválido")
    if not sig["evidence"].get("ref"):
        raise ValueError("evidence.ref obligatorio (dónde está la prueba)")
    if sig["risk"].get("level") not in RISK:
        raise ValueError("risk.level inválido")
    for k in ("id", "name"):
        if not sig["event"].get(k):
            raise ValueError(f"event.{k} obligatorio")
    if sig["evidence"]["status"] == "EXPLORATORY" and sig["action"] in {"PLAY", "BET", "BUY", "SELL"}:
        raise ValueError("una señal EXPLORATORY no puede recomendar jugar/apostar/comprar/vender")


def write_signals(signals: list, latest_path: Path, ledger_path: Path) -> int:
    """Escribe `latest` (las vigentes) y agrega a la bitácora inmutable las de signal_id nuevo. Devuelve cuántas."""
    latest_path.parent.mkdir(parents=True, exist_ok=True)
    # La primera versión sellada de cada signal_id es la oficial: las corridas posteriores no la reescriben.
    seen = set()
    if ledger_path.exists():
        for line in ledger_path.read_text(encoding="utf-8").splitlines():
            try:
                seen.add(json.loads(line)["signal_id"])
            except Exception:
                continue
    new = [s for s in signals if s["signal_id"] not in seen]
    with ledger_path.open("a", encoding="utf-8") as fh:
        for s in new:
            fh.write(_canonical(s) + "\n")
    latest_path.write_text(json.dumps({"schema": SCHEMA + "-bundle", "generated_utc": _now(),
                                       "signals": signals}, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(new)
