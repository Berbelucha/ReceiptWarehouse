import logging
import os
import re
import time
import traceback
from datetime import datetime
from pathlib import Path

import requests
from anyio import open_file
from llama_cpp import Llama, llama_cpp

from src.document_processing.schemas import DocumentProcessingResult, Status
from src.helpers import print_percent_done
from src.settings import settings

logger = logging.getLogger(__name__)

LLAMA_API_URL = "http://localhost:8080"
LLAMA_API_URL_CHAT = f"{LLAMA_API_URL}/chat/completions"
LLAMA_API_URL_MODELS = f"{LLAMA_API_URL}/models"
LLAMA_MODEL = "unsloth/gemma-4-26B-A4B-it-GGUF:UD-Q2_K_XL"


class DocumentOcrFixService:
    def __init__(self):
        self.validation_attempts = 0

    async def fix_ocr_directory(
        self,
        directory: str,
        force: bool = False,
        limit: int = 0,
    ) -> list[DocumentProcessingResult]:
        results = []
        directory_path = Path(directory)
        self._setup_llm()

        if not directory_path.exists():
            raise ValueError(f"Directory does not exist: {directory}")

        file_paths: list[Path] = []
        for item in directory_path.iterdir():
            if item.is_file() and item.suffix.lower() == ".md":
                file_paths.append(item)

        for i, file_path in enumerate(sorted(file_paths)):
            try:
                self.validation_attempts = 0
                result = await self._fix_ocr_file(file_path, force)
                results.append(result)
                print_percent_done(i, limit if limit > 0 else len(file_paths))
                if limit > 0 and i >= limit - 1:
                    break
            except Exception as e:
                logger.exception(f"Error fixing OCR for {file_path}")
                results.append(
                    DocumentProcessingResult(
                        file_path=str(file_path),
                        filename=file_path.name,
                        status=Status.ERROR,
                        error_message=str(e),
                        processed_at=datetime.now(),
                    )
                )

        self.llm.close()
        return results

    async def _fix_ocr_file(
        self, file_path: Path, force=False
    ) -> DocumentProcessingResult:
        try:
            fixed_path = Path(settings.documents_dir.fixed)
            if not fixed_path.exists():
                fixed_path.mkdir(parents=True, exist_ok=True)

            new_file_path = fixed_path / f"{file_path.name}"

            if new_file_path.exists() and not force:
                logger.info(f"File {new_file_path} already fixed, skipping")
                return DocumentProcessingResult(
                    file_path=str(new_file_path),
                    filename=new_file_path.name,
                    status=Status.SUCCESS,
                    processed_at=datetime.now(),
                )

            markdown_content = file_path.read_text(encoding="utf-8", errors="ignore")
            print(file_path.name)
            completion = self._process_ocr_text(markdown_content)
            if not completion:
                DocumentProcessingResult(
                    file_path=str(new_file_path),
                    filename=new_file_path.name,
                    status=Status.ERROR,
                    error_message="Failed to fix OCR",
                    processed_at=datetime.now(),
                )
            else:
                async with await open_file(new_file_path, "w") as f:
                    await f.write(completion)

            return DocumentProcessingResult(
                file_path=str(new_file_path),
                filename=new_file_path.name,
                status=Status.SUCCESS,
                processed_at=datetime.now(),
            )

        except Exception as e:
            logger.exception(f"Error fixing OCR for {file_path}")
            logger.error(traceback.format_exc())
            return DocumentProcessingResult(
                file_path=str(file_path),
                filename=file_path.name,
                status=Status.ERROR,
                error_message=str(e),
                processed_at=datetime.now(),
            )

    def _wait_for_model(self, model_name: str, timeout: int = 60) -> None:
        url = f"{LLAMA_API_URL_MODELS}"
        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            response = requests.get(url, timeout=5)
            response.raise_for_status()

            models = response.json().get("data", [])
            model = next(
                (m for m in models if m.get("id") == model_name),
                None,
            )

            if model and model.get("status").get("value") == "loaded":
                return

            time.sleep(2)

        raise TimeoutError(
            f"Model {model_name} nie załadował się w ciągu {timeout} sekund."
        )

    def _process_ocr_text(self, ocr_text: str) -> str:
        prompt = Path("src/document_processing/GEMMA_PROMPT_EN.md").read_text()
        template = Path("src/document_processing/OutputTemplate.md").read_text()
        prompt = prompt.replace("{{template}}", template).replace(
            "{{current_date}}", datetime.now().strftime("%d/%m/%Y %H:%M:%S")
        )

        response = self.llm.create_chat_completion(
            messages=[
                {
                    "role": "system",
                    "content": prompt,
                },
                {
                    "role": "user",
                    "content": f"Parse this OCR output according to system rules:\n\n{ocr_text}",
                },
            ],
            max_tokens=4096,
            stream=True,
            # temperature=0.7,
        )

        collected_messages = []

        # iterate through the stream of events
        for chunk in response:
            if not chunk.get("choices"):
                continue

            choice = chunk["choices"][0]
            delta = choice.get("delta", {})

            # Capture reasoning separately
            reasoning = delta.get("reasoning_content", "")
            if reasoning:
                logger.debug("REASONING: %s", reasoning)

            # Capture actual answer
            content = delta.get("content", "")
            if content:
                collected_messages.append(content)

            # Capture termination reason
            if choice.get("finish_reason"):
                logger.info(
                    "Generation finished: %s",
                    choice["finish_reason"],
                )

        if not collected_messages:
            logger.error("No valid response received from the model")

        full_reply_content = "".join(collected_messages)
        if not self._validate_llm_output(full_reply_content) and self.validation_attempts < 3:
            self.validation_attempts += 1
            print("Invalid LLM output containing <unused*> or excessive empty lines")
            return self._process_ocr_text(ocr_text)

        print("Output length:", len(full_reply_content))
        logger.debug("Full conversation received: %s", full_reply_content)

        self.llm.reset()

        return full_reply_content

    def _setup_llm(self):
        os.environ["HF_HOME"] = "~/.cache/huggingface/"
        model = settings.model
        self.llm = Llama.from_pretrained(
            repo_id=model.name,
            filename=f"*{model.quant}.gguf",
            chat_format="gemma",
            n_gpu_layers=settings.engine.params.gpu_layers,
            n_ctx=settings.engine.params.context,
            split_mode=llama_cpp.LLAMA_SPLIT_MODE_LAYER,
            tensor_split=settings.engine.params.tensor_split,
            flash_attn=settings.engine.params.flash_attn,
            verbose=False,
        )

    def _validate_llm_output(self, llm_output: str) -> bool:
        regex = r"(<unused|\n{3,})"
        found = re.finditer(regex, llm_output, re.IGNORECASE)
        for match in found:
            print(match)
            return False
        return True