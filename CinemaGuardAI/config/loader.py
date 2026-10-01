"""
CinemaGuard AI — Configuration Loader
Loads and validates modular YAML configuration files.
"""

import os
from typing import Any, Dict, Optional
import yaml


class ConfigLoader:
    """Singleton-friendly configuration manager for CinemaGuard AI."""

    def __init__(self, base_dir: Optional[str] = None):
        if base_dir is None:
            # Resolves to the CinemaGuardAI root directory
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.base_dir = os.path.abspath(base_dir)
        self.config_dir = os.path.join(self.base_dir, "config")
        self.config: Dict[str, Any] = {}
        self.load_all()

    def _load_yaml(self, file_path: str) -> Dict[str, Any]:
        """Safely loads a YAML file if it exists."""
        if not os.path.exists(file_path):
            return {}
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = yaml.safe_load(f)
                return content if isinstance(content, dict) else {}
        except Exception as e:
            print(f"[WARN] Failed to parse {file_path}: {e}")
            return {}

    def load_all(self) -> Dict[str, Any]:
        """Loads master config.yaml and merges modular overrides."""
        master_file = os.path.join(self.config_dir, "config.yaml")
        self.config = self._load_yaml(master_file)

        # Merge individual config files if present
        for module in ["camera", "ai", "seats", "esp32"]:
            module_file = os.path.join(self.config_dir, f"{module}.yaml")
            override = self._load_yaml(module_file)
            if module in override:
                if module not in self.config:
                    self.config[module] = {}
                self.config[module].update(override[module])

        return self.config

    def get(self, key_path: str, default: Any = None) -> Any:
        """
        Retrieves a nested configuration value using dot notation.
        Example: config.get('camera.width', 640)
        """
        keys = key_path.split(".")
        val = self.config
        for k in keys:
            if isinstance(val, dict) and k in val:
                val = val[k]
            else:
                return default
        return val

    def set(self, key_path: str, val: Any) -> None:
        """Sets a nested configuration value using dot notation."""
        keys = key_path.split(".")
        d = self.config
        for k in keys[:-1]:
            if k not in d or not isinstance(d[k], dict):
                d[k] = {}
            d = d[k]
        d[keys[-1]] = val

    def save_master(self) -> bool:
        """Saves current master configuration to config.yaml."""
        master_file = os.path.join(self.config_dir, "config.yaml")
        try:
            with open(master_file, "w", encoding="utf-8") as f:
                yaml.safe_dump(self.config, f, default_flow_style=False, sort_keys=False)
            return True
        except Exception as e:
            print(f"[WARN] Failed to write {master_file}: {e}")
            return False

    def resolve_path(self, relative_path: str) -> str:
        """Resolves a path relative to the CinemaGuardAI root directory."""
        if os.path.isabs(relative_path):
            return relative_path
        return os.path.normpath(os.path.join(self.base_dir, relative_path))


# Global default instance
_default_loader: Optional[ConfigLoader] = None


def get_config(base_dir: Optional[str] = None) -> ConfigLoader:
    global _default_loader
    if _default_loader is None or base_dir is not None:
        _default_loader = ConfigLoader(base_dir)
    return _default_loader
