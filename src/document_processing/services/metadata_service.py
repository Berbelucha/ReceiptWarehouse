import logging
import traceback
from datetime import datetime
from pathlib import Path

from anyio import open_file

from src.document_processing.schemas import DocumentProcessingResult, Status
from src.document_processing.services.receipt import generate_metadata_json
from src.helpers import print_percent_done
from src.receipt_service import ReceiptService
from src.settings import settings

logger = logging.getLogger(__name__)


class DocumentMetadataService:
    def __init__(self):
        pass

    async def generate_metadata_directory(
        self,
        directory: str,
        receipt_service: ReceiptService,
        force: bool = False,
        limit: int = 0,
    ) -> list[DocumentProcessingResult]:
        results: list[DocumentProcessingResult] = []
        directory_path = Path(directory)

        if not directory_path.exists():
            raise ValueError(f"Directory does not exist: {directory}")

        file_paths: list[Path] = []
        for item in directory_path.iterdir():
            if item.is_file() and item.suffix.lower() == ".md":
                file_paths.append(item)

        for i, file_path in enumerate(sorted(file_paths)):
            try:
                result = await self._generate_metadata_file(file_path, receipt_service, force)
                results.append(result)
                print_percent_done(i, limit if limit > 0 else len(file_paths))
                if limit > 0 and i >= limit - 1:
                    break
            except Exception as e:
                logger.exception(f"Error generating metadata for {file_path}")
                results.append(
                    DocumentProcessingResult(
                        file_path=str(file_path),
                        filename=file_path.name,
                        status=Status.ERROR,
                        error_message=str(e),
                        processed_at=datetime.now(),
                    )
                )

        return results

    async def _generate_metadata_file(
        self,
        file_path: Path,
        receipt_service: ReceiptService,
        force: bool = False,
    ) -> DocumentProcessingResult:
        try:
            metadata = generate_metadata_json(file_path)
            metadata_path = Path(settings.documents_dir.metadata)
            if not metadata_path.exists():
                metadata_path.mkdir(parents=True, exist_ok=True)
            new_file_path = metadata_path / f"{file_path.name}".replace(".md", ".json")

            if new_file_path.exists() and not force:
                logger.info(f"File {new_file_path} already fixed, skipping")
                return DocumentProcessingResult(
                    file_path=str(new_file_path),
                    filename=new_file_path.name,
                    status=Status.SUCCESS,
                    processed_at=datetime.now(),
                )

            async with await open_file(new_file_path, "w") as f:
                await f.write(metadata.model_dump_json(indent=2))

            await receipt_service.create_receipt(metadata)

            return DocumentProcessingResult(
                file_path=str(file_path),
                filename=file_path.name,
                status=Status.SUCCESS,
                processed_at=datetime.now(),
            )

        except Exception as e:
            logger.exception(f"Error generating metadata for {file_path}")
            logger.error(traceback.format_exc())
            return DocumentProcessingResult(
                file_path=str(file_path),
                filename=file_path.name,
                status=Status.ERROR,
                error_message=str(e),
                processed_at=datetime.now(),
            )
