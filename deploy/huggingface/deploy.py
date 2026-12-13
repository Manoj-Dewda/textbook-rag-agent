"""Deploy the demo to a Hugging Face Docker Space.

    uv run python deploy/huggingface/deploy.py [--space NAME] [--private]

Needs `hf auth login` first (a token with write access). What it does:
1. Assembles the Space in a temporary folder: the committed code
   (`git archive HEAD`, so nothing uncommitted or git-ignored, such as .env,
   can leak), with this folder's Dockerfile and README.md at the root.
2. Creates the Space if it doesn't exist.
3. Sets GEMINI_API_KEY as a Space secret, read from the environment or .env.
   The key is never printed.
4. Uploads the files. The Space then builds the image and starts.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

from dotenv import load_dotenv
from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
# The Space only needs what the image build copies.
KEEP = ("pyproject.toml", "uv.lock", "src/")


def assemble(dest: Path) -> None:
    archive = dest / "code.tar"
    subprocess.run(
        ["git", "-C", str(ROOT), "archive", "--format=tar", "-o", str(archive), "HEAD"],
        check=True,
    )
    with tarfile.open(archive) as tar:
        members = [m for m in tar.getmembers() if m.name.startswith(KEEP)]
        tar.extractall(dest, members=members, filter="data")
    archive.unlink()
    shutil.copy(HERE / "Dockerfile", dest / "Dockerfile")
    shutil.copy(HERE / "README.md", dest / "README.md")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--space", default="textbook-rag-agent")
    parser.add_argument("--private", action="store_true")
    args = parser.parse_args()

    if subprocess.run(
        ["git", "-C", str(ROOT), "status", "--porcelain", "--", "src", "pyproject.toml", "uv.lock"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip():
        print("warning: uncommitted changes in src/ or the lock file are NOT deployed")

    load_dotenv(ROOT / ".env", override=False)
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        print("error: GEMINI_API_KEY is not set (in the environment or .env)")
        return 1

    api = HfApi()
    user = api.whoami()["name"]
    repo_id = f"{user}/{args.space}"
    api.create_repo(
        repo_id, repo_type="space", space_sdk="docker", private=args.private, exist_ok=True
    )
    api.add_space_secret(
        repo_id, "GEMINI_API_KEY", key, description="Gemini API key for answers (free tier)"
    )
    print(f"secret GEMINI_API_KEY set on {repo_id}")

    with tempfile.TemporaryDirectory() as tmp:
        assemble(Path(tmp))
        api.upload_folder(
            folder_path=tmp,
            repo_id=repo_id,
            repo_type="space",
            commit_message="Deploy from GitHub HEAD",
        )
    print(f"uploaded. Build logs: https://huggingface.co/spaces/{repo_id}")
    print(f"app: https://{user.lower()}-{args.space}.hf.space")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
