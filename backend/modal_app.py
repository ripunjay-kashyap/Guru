"""Modal deployment for the Guru FastAPI backend."""

from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parent

app = modal.App("guru-api")

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install(
        "alembic>=1.14",
        "fastapi>=0.115",
        "httpx>=0.27",
        "pillow>=11.0",
        "pydantic>=2.9",
        "pydantic-settings>=2.6",
        "python-multipart>=0.0.12",
        "sqlalchemy>=2.0.36",
        "sympy>=1.13",
        "uvicorn[standard]>=0.32",
    )
    .env({"PYTHONPATH": "/root"})
    .add_local_dir(str(ROOT / "app"), remote_path="/root/app")
    .add_local_dir(str(ROOT / "migrations"), remote_path="/root/migrations")
)

volume = modal.Volume.from_name("guru-data", create_if_missing=True)


@app.function(
    image=image,
    volumes={"/data": volume},
    secrets=[modal.Secret.from_name("guru-env")],
    min_containers=1,
    max_containers=1,
    scaledown_window=3600,
    timeout=300,
    cpu=2.0,
    memory=2048,
)
@modal.concurrent(max_inputs=64)
@modal.asgi_app()
def web():
    from app.main import app as fastapi_app

    return fastapi_app
