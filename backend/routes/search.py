import io
import mimetypes
import time
from pathlib import Path
from uuid import uuid4
from typing import List, Optional

from utils.image_utils import parse_list
from fastapi import (
    APIRouter,
    BackgroundTasks,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
)
from PIL import Image, ImageOps, UnidentifiedImageError
from routes.routes_helper import SearchResponse, sanitize
from image_search.db.connection import get_table
from image_search.vector_search import run_vector_search
from starlette.concurrency import run_in_threadpool
from utils.aws_helper import upload_file
from constants import (
    DATABASE_PATH,
    ENVIRONMENT,
    TABLE_NAME,
    R2_BUCKET_NAME,
    R2_ENDPOINT,
    UPLOAD_FOLDER_FABRIC,
)
from routes.routes_helper import allowed_file
from utils.logger import logThis
from utils.profanity import ProfanityError, filter_profanity_from_query
from werkzeug.utils import secure_filename


router = APIRouter(
    prefix="/search",
)


def _search_index(query, limit: int, categories: List[str]) -> List[str]:
    table = get_table(DATABASE_PATH, TABLE_NAME)
    if table is None:
        raise HTTPException(
            status_code=503, detail="Fabric search index is not available."
        )
    _, paths = run_vector_search(table, query, limit=limit, category=categories)
    return paths


def _decode_search_image(image_bytes: bytes) -> Image.Image:
    try:
        with Image.open(io.BytesIO(image_bytes)) as source:
            if source.width * source.height > 40_000_000:
                raise ValueError("Image exceeds the pixel limit")
            oriented = ImageOps.exif_transpose(source)
            oriented.thumbnail((1024, 1024))
            rgba = oriented.convert("RGBA")
            image = Image.new("RGB", rgba.size, "white")
            image.paste(rgba, mask=rgba.getchannel("A"))
            return image
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        Image.DecompressionBombError,
    ) as exc:
        raise HTTPException(
            status_code=400, detail="The uploaded image could not be read."
        ) from exc


def _save_upload(filename: str, image_bytes: bytes) -> None:
    try:
        key = f"{uuid4().hex}{Path(filename).suffix.lower()}"
        if ENVIRONMENT == "development" and not (R2_BUCKET_NAME and R2_ENDPOINT):
            folder = Path(UPLOAD_FOLDER_FABRIC)
            folder.mkdir(parents=True, exist_ok=True)
            (folder / key).write_bytes(image_bytes)
        else:
            content_type = mimetypes.guess_type(key)[0] or "application/octet-stream"
            upload_file(
                image_bytes,
                f"uploaded/search/{key}",
                content_type=content_type,
            )
    except Exception:
        logThis.exception("Could not save the image search upload")


@router.post("", response_model=SearchResponse)
async def image_search(
    request: Request,
    background_tasks: BackgroundTasks,
    file: Optional[UploadFile] = File(None),
    search_term: Optional[str] = Form(None),
    category: Optional[List[str]] = Form(None),
    limit: Optional[int] = Form(None),
    page: Optional[int] = Form(None),
    per_page: Optional[int] = Form(None),
    archive_upload: bool = Form(True),
):
    """
    Unified search endpoint.
    - Supports JSON requests (MCP tools)
    - Supports multipart form-data (file upload + search_term)

    Rate limited to 30 searches per minute per IP.
    """

    try:
        # Handle JSON vs Form
        content_type = request.headers.get("content-type", "")
        parsed_categories = parse_list(category)
        sanitized_categories = sanitize(parsed_categories)

        if "application/json" in content_type:
            body = await request.json()
            if not isinstance(body, dict):
                raise HTTPException(status_code=400, detail="Expected a search object.")
            search_term = body.get("search_term")
            limit = body.get("limit", 5)
            page = body.get("page", 1)
            per_page = body.get("per_page", 10)
            sanitized_categories = sanitize(parse_list(body.get("category")))
        else:
            # Normalize empty file from Swagger UI
            if file is not None and getattr(file, "filename", "") == "":
                file = None

            # Use form defaults
            limit = limit or 20
            page = page or 1
            per_page = per_page or limit or 10

        # Ensure per_page is never None for arithmetic operations
        per_page = per_page or limit or 10
        page = page or 1

        if any(type(value) is not int for value in (page, per_page)) or (
            limit is not None and type(limit) is not int
        ):
            raise HTTPException(status_code=400, detail="Invalid search pagination.")
        limit = max(1, min(50, limit or 20))

        if search_term is not None and not isinstance(search_term, str):
            raise HTTPException(status_code=400, detail="Invalid search term.")
        if search_term:
            search_term = search_term.strip()
        if search_term:
            try:
                search_term = filter_profanity_from_query(search_term, mode="api")
            except ProfanityError as e:
                raise HTTPException(status_code=400, detail=str(e))

        # Validate pagination
        if per_page < 1 or per_page > 50:
            per_page = 10
        if page < 1:
            page = 1

        # IMAGE SEARCH
        if file and file.filename:
            if not allowed_file(file.filename):
                raise HTTPException(status_code=400, detail="Unsupported file type.")

            filename = secure_filename(file.filename)
            image_bytes = await file.read(5 * 1024 * 1024 + 1)
            if not image_bytes or len(image_bytes) > 5 * 1024 * 1024:
                raise HTTPException(
                    status_code=400, detail="Image must be between 1 byte and 5 MB."
                )
            image = await run_in_threadpool(_decode_search_image, image_bytes)

            search_start = time.time()
            limit = limit or 20
            image_paths = await run_in_threadpool(
                _search_index, image, limit, sanitized_categories
            )
            search_time = time.time() - search_start
            logThis.info(
                f"Vector search took {search_time:.4f}s", extra={"color": "green"}
            )

            # Pagination
            total_results = len(image_paths)
            total_pages: int = max(1, (total_results + per_page - 1) // per_page)
            if page is None:
                page = 1
            if page > total_pages:
                page = total_pages

            offset = (page - 1) * per_page
            paginated_results = image_paths[offset : offset + per_page]

            if archive_upload:
                background_tasks.add_task(_save_upload, filename, image_bytes)

            return {
                "message": (
                    "Similar fabric images found"
                    if image_paths
                    else "No similar fabric images found"
                ),
                "results": paginated_results,
                "pagination": {
                    "page": page,
                    "per_page": per_page,
                    "total_results": total_results,
                    "total_pages": total_pages,
                    "has_next": page < total_pages,
                    "has_prev": page > 1,
                },
            }

        # TEXT SEARCH
        elif search_term:
            search_start = time.time()
            limit = limit or 20
            all_results = await run_in_threadpool(
                _search_index, search_term, limit, sanitized_categories
            )

            search_time = time.time() - search_start
            logThis.info(
                f"Text search took {search_time:.4f}s", extra={"color": "green"}
            )

            total_results = len(all_results)
            total_pages = max(1, (total_results + per_page - 1) // per_page)
            if page is None:
                page = 1
            if page > total_pages:
                page = total_pages

            offset = (page - 1) * per_page
            paginated_results = all_results[offset : offset + per_page]

            return {
                "message": "success",
                "results": paginated_results,
                "pagination": {
                    "page": page,
                    "per_page": per_page,
                    "total_results": total_results,
                    "total_pages": total_pages,
                    "has_next": page < total_pages,
                    "has_prev": page > 1,
                },
            }

        # Invalid request
        else:
            raise HTTPException(status_code=400, detail="Missing search term or file.")

    except HTTPException:
        raise
    except Exception as exc:
        logThis.exception("Fabric index search failed")
        raise HTTPException(
            status_code=503, detail="Fabric search is temporarily unavailable."
        ) from exc
