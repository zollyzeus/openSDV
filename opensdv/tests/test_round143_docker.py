"""Round 143: Docker hardening — multi-stage build, non-root user, health check, secret key."""
import re
from pathlib import Path

DOCKERFILE = Path(__file__).parents[2] / "Dockerfile"


def _lines():
    return DOCKERFILE.read_text().splitlines()


def test_dockerfile_exists():
    assert DOCKERFILE.exists(), "Dockerfile not found at project root"


def test_dockerfile_multi_stage():
    text = DOCKERFILE.read_text()
    stages = re.findall(r"^FROM\s+\S+\s+AS\s+(\w+)", text, re.MULTILINE)
    assert len(stages) >= 2, f"Expected >= 2 build stages, got {stages}"
    assert "builder" in stages
    assert "runtime" in stages


def test_dockerfile_non_root_user():
    text = DOCKERFILE.read_text()
    assert re.search(r"^USER\s+(?!root)", text, re.MULTILINE), \
        "Dockerfile must switch to a non-root USER"


def test_dockerfile_healthcheck():
    text = DOCKERFILE.read_text()
    assert "HEALTHCHECK" in text, "Dockerfile must define a HEALTHCHECK"
    assert "/health" in text or "health" in text.lower()


def test_dockerfile_exposes_port():
    text = DOCKERFILE.read_text()
    assert re.search(r"^EXPOSE\s+\d+", text, re.MULTILINE), \
        "Dockerfile must EXPOSE a port"


def test_dockerfile_runtime_data_dir():
    text = DOCKERFILE.read_text()
    assert "OPENSDV_RUNTIME" in text, "Dockerfile should set OPENSDV_RUNTIME env var"


def test_dockerfile_no_hardcoded_secret_key():
    text = DOCKERFILE.read_text()
    assert "OPENSDV_SECRET_KEY" not in text, \
        "Dockerfile must NOT set OPENSDV_SECRET_KEY — operator must supply it at runtime"


def test_dockerfile_entrypoint_uses_module():
    text = DOCKERFILE.read_text()
    # Matches both shell form ("-m opensdv") and JSON array form ("-m", "opensdv")
    assert re.search(r'"-m".*"opensdv"|"-m opensdv"|-m opensdv', text), \
        "ENTRYPOINT should invoke 'python3 -m opensdv serve'"


def test_dockerignore_exists():
    di = Path(__file__).parents[2] / ".dockerignore"
    assert di.exists(), ".dockerignore not found"


def test_dockerignore_excludes_git():
    di = Path(__file__).parents[2] / ".dockerignore"
    content = di.read_text()
    assert ".git" in content


def test_dockerfile_no_cache_pip():
    text = DOCKERFILE.read_text()
    assert "--no-cache-dir" in text, "pip installs should use --no-cache-dir to keep image lean"
