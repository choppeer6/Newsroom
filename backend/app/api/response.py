from typing import TypeVar

from fastapi import Request, Response

from app.schemas.api import ApiResponse
from app.services.article_export import ArticleExport

T = TypeVar("T")


def get_request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "")


def ok(request: Request, data: T, *, message: str = "ok", code: int = 0) -> ApiResponse[T]:
    return ApiResponse(
        code=code,
        message=message,
        data=data,
        request_id=get_request_id(request),
    )


def article_attachment(exported: ArticleExport) -> Response:
    return Response(
        content=exported.content,
        media_type=exported.media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{exported.filename}"',
            "X-Article-Version": str(exported.version),
            "X-Export-Not-Published": "true",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
