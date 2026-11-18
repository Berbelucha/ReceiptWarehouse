import tomllib
from pathlib import Path

from pydantic import BaseModel, ValidationError

SETTINGS_PATH = "settings.toml"


class ModelSettings(BaseModel):
    name: str
    quant: str


class EngineParams(BaseModel):
    device: str
    gpu_layers: int
    temperature: float
    top_p: float
    top_k: int
    np: int
    reasoning_budget: int
    jinja: bool
    split_mode: int
    tensor_split: list[float]
    flash_attn: str
    context: int


class EngineSettings(BaseModel):
    type: str
    host: str
    port: str
    params: EngineParams


class DocumentSettings(BaseModel):
    scan: str
    parsed: str
    fixed: str
    metadata: str


class Settings(BaseModel):
    documents_dir: DocumentSettings
    model: ModelSettings
    alt_model: ModelSettings
    engine: EngineSettings


def load():
    config_path = Path(SETTINGS_PATH)
    if not config_path.exists():
        print(f"Error: Configuration file '{config_path}' not found.")
        return None

    try:
        with open(config_path, "rb") as f:
            config_data = tomllib.load(f)
        return Settings(**config_data)
    except ValidationError as e:
        print(f"Configuration validation error:\n{e}")
        return None
    except Exception as e:  # noqa: BLE001
        print(f"An unexpected error occurred while loading configuration: {e}")
        return None


settings = load()
