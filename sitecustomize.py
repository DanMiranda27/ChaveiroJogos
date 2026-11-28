"""Early process bootstrap for stable Arrow memory allocation.

Python imports sitecustomize during interpreter startup, before Streamlit starts
its ScriptRunner threads. This is intentionally earlier than app.py.
"""
import os

os.environ["ARROW_DEFAULT_MEMORY_POOL"] = "system"

try:
    import pyarrow as pa

    # Initialize Arrow on the main interpreter thread and force the system pool.
    pa.set_memory_pool(pa.system_memory_pool())
    print(
        f"[ChaveiroJogos bootstrap] PyArrow {pa.__version__} initialized with system memory pool.",
        flush=True,
    )
except ImportError:
    # PyArrow is installed as a Streamlit dependency in the Cloud environment.
    pass
