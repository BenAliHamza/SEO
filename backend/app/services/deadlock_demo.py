from __future__ import annotations

import multiprocessing as mp
import threading
import time
from dataclasses import dataclass

from backend.app.models.schemas import (
    DeadlockDemoCaseResult,
    DeadlockDemoRequest,
    DeadlockDemoResponse,
)


# Esprit : Point d’entrée API : exécute le scénario deadlock “buggy” puis “fixed” et renvoie les timings + si ça s’est bloqué.
def run_deadlock_demo(req: DeadlockDemoRequest) -> DeadlockDemoResponse:
    if req.iterations < 1:
        raise ValueError("iterations must be >= 1")
    if req.hold_ms < 0:
        raise ValueError("hold_ms must be >= 0")
    if req.timeout_ms < 50:
        raise ValueError("timeout_ms must be >= 50")

    # Esprit : Buggy = les 2 threads prennent les verrous dans un ordre opposé → risque de blocage.
    buggy = _run_in_process(
        iterations=req.iterations,
        hold_ms=req.hold_ms,
        timeout_ms=req.timeout_ms,
        fixed=False,
    )

    # Esprit : Fixed = les 2 threads prennent toujours les verrous dans le même ordre → pas de deadlock.
    fixed = _run_in_process(
        iterations=req.iterations,
        hold_ms=req.hold_ms,
        timeout_ms=req.timeout_ms,
        fixed=True,
    )

    return DeadlockDemoResponse(
        iterations=req.iterations,
        hold_ms=req.hold_ms,
        timeout_ms=req.timeout_ms,
        buggy=DeadlockDemoCaseResult(deadlocked=buggy.deadlocked, timing_ms=buggy.timing_ms),
        fixed=DeadlockDemoCaseResult(deadlocked=fixed.deadlocked, timing_ms=fixed.timing_ms),
    )


# Esprit : Lance la démo dans un *process séparé* pour pouvoir tuer le process si les threads se bloquent (sinon le serveur resterait coincé).
def _run_in_process(*, iterations: int, hold_ms: int, timeout_ms: int, fixed: bool) -> _ChildResult:
    ctx = mp.get_context("spawn")
    q: mp.Queue = ctx.Queue(maxsize=1)

    p = ctx.Process(
        target=_deadlock_child,
        kwargs={
            "iterations": iterations,
            "hold_ms": hold_ms,
            "timeout_ms": timeout_ms,
            "fixed": fixed,
            "q": q,
        },
        daemon=True,
    )
    p.start()

    # Esprit : On laisse au process enfant le temps d’envoyer un résultat (timeout + petit buffer).
    wait_s = (timeout_ms / 1000.0) + 0.25

    try:
        res = q.get(timeout=wait_s)
        p.join(timeout=0.2)
        return _ChildResult(deadlocked=bool(res.deadlocked), timing_ms=int(res.timing_ms))
    except Exception:
        # Esprit : Si on n’a rien reçu, c’est souvent que l’enfant est bloqué → on le kill et on annonce “deadlocked”.
        if p.is_alive():
            p.kill()
            p.join(timeout=0.5)
        return _ChildResult(deadlocked=True, timing_ms=int(timeout_ms))


# Esprit : Le “moteur” de la démo : 2 threads + 2 verrous, et on force un ordre d’acquisition qui crée (ou évite) le deadlock.
def _deadlock_child(*, iterations: int, hold_ms: int, timeout_ms: int, fixed: bool, q: mp.Queue) -> None:
    lock_a = threading.Lock()
    lock_b = threading.Lock()

    # Esprit : Barrière pour démarrer les 2 threads exactement en même temps (et rendre le deadlock plus probable).
    barrier = threading.Barrier(3)

    # Esprit : Chaque worker essaie de prendre 2 verrous. Le bug vient quand chacun les prend dans un ordre différent.
    def worker(order: int) -> None:
        barrier.wait()

        for _ in range(iterations):
            # Esprit : FIXED = même ordre pour tout le monde (A puis B).
            # Esprit : BUGGY = ordre inversé selon le thread (Thread0: A→B, Thread1: B→A).
            if fixed:
                first, second = lock_a, lock_b
            else:
                first, second = (lock_a, lock_b) if order == 0 else (lock_b, lock_a)

            first.acquire()
            try:
                # Esprit : On “garde” le premier verrou un petit moment → ça augmente la chance que l’autre thread prenne l’autre verrou.
                if hold_ms > 0:
                    time.sleep(hold_ms / 1000.0)

                # Esprit : Ici est le moment dangereux :
                # - si l’autre thread tient déjà "second", chacun attend l’autre → deadlock.
                second.acquire()
                try:
                    pass
                finally:
                    second.release()
            finally:
                first.release()

    t1 = threading.Thread(target=worker, args=(0,), daemon=True)
    t2 = threading.Thread(target=worker, args=(1,), daemon=True)
    t1.start()
    t2.start()

    barrier.wait()
    t0 = time.perf_counter()

    # Esprit : On ne veut PAS bloquer le serveur : on attend seulement un temps max, puis on décide si ça a deadlock.
    timeout_s = max(0.05, timeout_ms / 1000.0)

    t1.join(timeout=timeout_s)
    t2.join(timeout=timeout_s)

    elapsed_ms = int(round((time.perf_counter() - t0) * 1000))
    deadlocked = t1.is_alive() or t2.is_alive()

    # Esprit : On renvoie le verdict au parent via une queue.
    q.put(_ChildResult(deadlocked=deadlocked, timing_ms=elapsed_ms))


# Esprit : Petit conteneur interne pour renvoyer (deadlock oui/non) + temps mesuré depuis le process enfant.
@dataclass(frozen=True)
class _ChildResult:
    deadlocked: bool
    timing_ms: int
