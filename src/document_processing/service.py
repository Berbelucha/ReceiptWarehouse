import logging

from src.document_processing.schemas import DocumentProcessingResult
from src.document_processing.services.metadata_service import DocumentMetadataService
from src.document_processing.services.ocr_fix_service import DocumentOcrFixService
from src.document_processing.services.scan_service import DocumentScanService
from src.receipt_service import ReceiptService

logger = logging.getLogger(__name__)


class DocumentProcessingService:
    def __init__(self):
        self.file_extensions = {
            "image": [".jpg", ".jpeg", ".png", ".tiff", ".bmp", ".gif"],
            "pdf": [".pdf"],
        }
        self.converter = None
        self.scan_service = DocumentScanService()
        self.ocr_fix_service = DocumentOcrFixService()
        self.metadata_service = DocumentMetadataService()

    async def scan_directory(
        self, directory: str, extensions: list[str], force=False, limit=0
    ) -> list[DocumentProcessingResult]:
        return await self.scan_service.scan_directory(
            directory, extensions, force, limit
        )

    async def scan_file(
        self, filename: str, directory: str, force=False
    ) -> list[DocumentProcessingResult]:
        return await self.scan_service.scan_file(filename, directory, force)

    async def fix_ocr_directory(
        self, directory: str, force=False, limit=0
    ) -> list[DocumentProcessingResult]:
        return await self.ocr_fix_service.fix_ocr_directory(directory, force, limit)

    async def generate_metadata_directory(
        self, directory: str, receipt_service: ReceiptService, force=False, limit=0
    ) -> list[DocumentProcessingResult]:
        return await self.metadata_service.generate_metadata_directory(
            directory, receipt_service, force, limit
        )
