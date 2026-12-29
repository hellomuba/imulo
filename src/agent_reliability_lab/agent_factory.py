"""Built-in adapter selection. Live model execution requires explicit CLI opt-in."""
from .adapters import AGENTS

AGENT_NAMES = (*AGENTS, "model")


def create_agent(name: str):
    if name in AGENTS:
        return AGENTS[name]()
    if name == "model":
        from .gateway import ModelConfig, OpenAICompatibleProvider
        from .model_agent import ModelAgent
        config = ModelConfig.from_env()
        return ModelAgent(OpenAICompatibleProvider(config), config)
    raise ValueError("unknown adapter")
