import json
import os
import random
import time

n = int(os.environ.get("SIZE", "200"))
seed = int(os.environ.get("SEED", "42"))

random.seed(seed)
print(f"[matrix] moltiplico due matrici {n}x{n} (seed={seed})", flush=True)

a = [[random.random() for _ in range(n)] for _ in range(n)]
b = [[random.random() for _ in range(n)] for _ in range(n)]
bt = list(zip(*b))  # trasposta: rende il prodotto più veloce

start = time.perf_counter()
c = [[sum(x * y for x, y in zip(row, col)) for col in bt] for row in a]
elapsed = time.perf_counter() - start

trace = sum(c[i][i] for i in range(n))
print(
    json.dumps(
        {
            "job": "matrix",
            "size": n,
            "seed": seed,
            "trace": round(trace, 4),
            "seconds": round(elapsed, 2),
        }
    )
)
