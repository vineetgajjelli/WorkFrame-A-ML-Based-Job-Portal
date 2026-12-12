import hashlib
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen
from django.conf import settings
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Fetch pinned MiniLM tokenizer and ONNX artifacts from Hugging Face."

    def handle(self, *args, **options):
        root = Path(os.getenv("SEMANTIC_MODEL_DIR", settings.BASE_DIR / "artifacts" / "minilm"))
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        base = f"https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/{settings.SEMANTIC_REVISION}"
        for remote in ("tokenizer.json", "onnx/model.onnx"):
            target = root / Path(remote).name
            digest = hashlib.sha256()
            with urlopen(f"{base}/{remote}", timeout=60) as response, NamedTemporaryFile(dir=root, delete=False) as temp:
                try:
                    for chunk in iter(lambda: response.read(1024 * 1024), b""):
                        digest.update(chunk)
                        temp.write(chunk)
                    temp.flush()
                    os.replace(temp.name, target)
                finally:
                    Path(temp.name).unlink(missing_ok=True)
            self.stdout.write(f"{target.name} sha256={digest.hexdigest()}")
