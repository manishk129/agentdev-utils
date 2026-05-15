import os
import yaml
import shutil
import argparse
from pathlib import Path
from datetime import datetime
from jinja2 import Environment, FileSystemLoader, StrictUndefined

class PromptManager:
    def __init__(self, prompt_dir=None, config_dir=None):
        base_dir = Path(__file__).resolve().parent.parent.parent
        default_prompt_dir = base_dir / "assets" / "prompts"

        self.prompt_dir = str(Path(prompt_dir).resolve()) if prompt_dir else str(default_prompt_dir)
        self.config_dir = str(Path(config_dir).resolve()) if config_dir else self.prompt_dir

        os.makedirs(self.prompt_dir, exist_ok=True)
        os.makedirs(self.config_dir, exist_ok=True)

        self.env = Environment(
            loader=FileSystemLoader(self.prompt_dir),
            undefined=StrictUndefined,
            autoescape=False
        )

    # -----------------------------
    # CONFIG HANDLING
    # -----------------------------
    def _config_path(self):
        print(f"Config dir: {os.path.join(self.config_dir, 'prompts.yaml')}")
        return os.path.join(self.config_dir, "prompts.yaml")

    def _load_config(self):
        path = self._config_path()
        if not os.path.exists(path):
            print(f"Config file path not :{path} found, initializing new config")
            return {"prompts": {}}, path

        with open(path, "r") as f:
            return yaml.safe_load(f), path

    def _save_config(self, config):
        path = self._config_path()
        with open(path, "w") as f:
            yaml.dump(config, f, sort_keys=False)

    # -----------------------------
    # VERSION RESOLUTION
    # -----------------------------
    def _resolve_version(self, prompt_name, version=None):
        config, _ = self._load_config()
        print(f"Loaded config: {config}")
        if prompt_name not in config["prompts"]:
            raise ValueError(f"Prompt '{prompt_name}' not found")

        prompt_data = config["prompts"][prompt_name]
        versions = prompt_data["versions"]

        # explicit version
        if version:
            if version not in versions:
                raise ValueError(f"Version '{version}' not found")
            return version

        # active version
        if "active_version" in prompt_data:
            return prompt_data["active_version"]

        # fallback → latest PROD
        prod_versions = [
            (v, data) for v, data in versions.items()
            if data.get("env") == "prod"
        ]

        if not prod_versions:
            raise ValueError("No prod version available")

        prod_versions.sort(
            key=lambda x: x[1].get("created_at", ""),
            reverse=True
        )

        return prod_versions[0][0]

    # -----------------------------
    # GET + BUILD
    # -----------------------------
    def get_prompt(self, prompt_name, version=None):
        config, _ = self._load_config()
        version = self._resolve_version(prompt_name, version)

        template_path = config["prompts"][prompt_name]["versions"][version]["template"]
        return self.env.get_template(template_path)

    def build_prompt(self, prompt_name, params=None, version=None):
        if params is None:
            params = {}
        template = self.get_prompt(prompt_name, version)
        return template.render(**params)

    # -----------------------------
    # CREATE PROMPT
    # -----------------------------
    def create_prompt(self, prompt_name, initial_version="v1", env="dev"):
        config, _ = self._load_config()

        if prompt_name in config["prompts"]:
            raise ValueError(f"Prompt '{prompt_name}' already exists")

        # create folder
        prompt_folder = os.path.join(self.prompt_dir, prompt_name)
        os.makedirs(prompt_folder, exist_ok=True)

        # create template
        template_file = f"{initial_version}.jinja"
        template_path = os.path.join(prompt_folder, template_file)

        with open(template_path, "w") as f:
            f.write("")

        # update config
        config["prompts"][prompt_name] = {
            "versions": {
                initial_version: {
                    "template": f"{prompt_name}/{template_file}",
                    "env": env,
                    "created_at": datetime.utcnow().isoformat(),
                    "description": "initial version"
                }
            }
        }

        self._save_config(config)

        return template_path

    # -----------------------------
    # CREATE VERSION
    # -----------------------------
    def create_version(
        self,
        prompt_name,
        new_version,
        base_version=None,
        env="dev",
        description=""
    ):
        config, _ = self._load_config()

        if prompt_name not in config["prompts"]:
            raise ValueError(f"Prompt '{prompt_name}' not found")

        prompt_data = config["prompts"][prompt_name]
        versions = prompt_data["versions"]

        if new_version in versions:
            raise ValueError(f"Version '{new_version}' already exists")

        prompt_folder = os.path.join(self.prompt_dir, prompt_name)
        os.makedirs(prompt_folder, exist_ok=True)

        new_template_file = f"{new_version}.jinja"
        new_template_path = os.path.join(prompt_folder, new_template_file)

        # copy base version
        if base_version:
            if base_version not in versions:
                raise ValueError(f"Base version '{base_version}' not found")

            base_template = versions[base_version]["template"]
            shutil.copy(
                os.path.join(self.prompt_dir, base_template),
                new_template_path
            )
        else:
            open(new_template_path, "w").close()

        # update config
        versions[new_version] = {
            "template": f"{prompt_name}/{new_template_file}",
            "env": env,
            "created_at": datetime.utcnow().isoformat(),
            "description": description
        }

        self._save_config(config)

        return new_template_path

    # -----------------------------
    # SET ACTIVE VERSION
    # -----------------------------
    def set_active_version(self, prompt_name, version):
        config, _ = self._load_config()

        if version not in config["prompts"][prompt_name]["versions"]:
            raise ValueError("Version not found")

        config["prompts"][prompt_name]["active_version"] = version
        self._save_config(config)

    # -----------------------------
    # LIST
    # -----------------------------
    def list_versions(self, prompt_name):
        config, _ = self._load_config()
        return config["prompts"][prompt_name]["versions"]


# =============================
# CLI SUPPORT
# =============================
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Prompt Manager CLI")
    subparsers = parser.add_subparsers(dest="command")

    # create prompt
    p1 = subparsers.add_parser("create-prompt")
    p1.add_argument("--name", required=True)
    p1.add_argument("--version", default="v1")
    p1.add_argument("--env", default="dev")

    # create version
    p2 = subparsers.add_parser("create-version")
    p2.add_argument("--name", required=True)
    p2.add_argument("--version", required=True)
    p2.add_argument("--base")
    p2.add_argument("--env", default="dev")
    p2.add_argument("--desc", default="")

    args = parser.parse_args()
    pm = PromptManager()

    if args.command == "create-prompt":
        path = pm.create_prompt(args.name, args.version, args.env)
        print(f"Created prompt at {path}")

    elif args.command == "create-version":
        path = pm.create_version(
            prompt_name=args.name,
            new_version=args.version,
            base_version=args.base,
            env=args.env,
            description=args.desc
        )
        print(f"Created version at {path}")

    else:
        parser.print_help()