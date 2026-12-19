import json
import os
import time

seconds = float(os.environ.get("SECONDS", "10"))

print(f"[sleep] dormo per {seconds}s", flush=True)
time.sleep(seconds)
print(json.dumps({"job": "sleep", "slept": seconds}))
