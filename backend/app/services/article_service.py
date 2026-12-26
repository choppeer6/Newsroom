"""Read article history and export exactly the approved delivery version."""

import asyncio
from typing import Literal

from app.core.errors import BusyError, ConflictError, NotFoundError
from app.core.utils import generate_id
from app.graph.state import NewsTaskState
from app.schemas.article import ArticleVersion
from app.schemas.domain import DeliveryPackage
from app.schemas.enums import (
    ChiefDecision,
    FactCheckOverallResult,
    HumanDecision,
    SpecialCheckResult,
    TaskStatus,
)
from app.services.article_export import ArticleExport, ExportFormat, render_export
from app.services.task_service import TaskService


def approved_package(
    task_id: str, state: NewsTaskState, snapshot: ArticleVersion | None
) -> DeliveryPackage:
    """Bind exports from both runners to one saved, approved revision."""
    package = state.delivery_package
    fact = state.fact_check_report
    special = state.special_check_report
    if state.task_status not in {TaskStatus.PENDING_REVIEW, TaskStatus.DELIVERED}:
        raise ConflictError("当前任务尚未完成审核，不能导出审核稿")
    if (
        package is None
        or fact is None
        or special is None
        or state.edited_article is None
        or not (
            state.chief_decision == ChiefDecision.APPROVE
            or state.human_decision == HumanDecision.APPROVE
        )
        or fact.overall_result == FactCheckOverallResult.FAILED
        or special.result == SpecialCheckResult.BLOCKED
    ):
        raise ConflictError("交付材料或审核结果无效，不能导出审核稿")
    if snapshot is None:
        raise ConflictError("交付稿件的历史版本缺失，不能导出")
    if (
        not (task_id == state.task_id == snapshot.task_id == package.task_id == special.task_id)
        or not (
            package.article_id == state.article_id == snapshot.article_id
            == fact.article_id == special.article_id
        )
        or not (
            package.article_version == state.article_version == snapshot.version_number
            == fact.article_version == special.article_version
        )
        or package.fact_check_report_id != fact.report_id
        or package.special_check_report_id != special.report_id
    ):
        raise ConflictError("交付材料与稿件、报告版本不一致")
    if (
        snapshot.title != state.edited_article.title
        or snapshot.content != state.edited_article.content
        or (package.title is not None and package.title != snapshot.title)
        or (package.content is not None and package.content != snapshot.content)
    ):
        raise ConflictError("交付稿件内容与已保存版本不一致")

    # Older packages only contain identifiers. Resolve in delivery order.
    ids = set(package.source_ids)
    if not ids or len(ids) != len(package.source_ids):
        raise ConflictError("交付包来源列表为空或重复，不能导出")
    sources = {}
    for source in state.research_sources:
        if source.source_id in ids:
            if source.source_id in sources:
                raise ConflictError("交付来源编号不唯一，不能导出")
            sources[source.source_id] = source
    if ids != sources.keys():
        raise ConflictError("交付包绑定的来源缺失，不能导出")
    if len({s.source_id for s in package.sources}) != len(package.sources):
        raise ConflictError("交付材料中的来源编号重复，不能导出")
    for saved in package.sources:
        current = sources.get(saved.source_id)
        if current and (
            current.title != saved.title or current.locator != saved.locator
            or (saved.publisher is not None and saved.publisher != current.publisher)
            or (saved.published_at is not None and saved.published_at != current.published_at)
        ):
            raise ConflictError("交付材料与参考来源不一致，不能导出")

    return package.model_copy(update={
        "title": snapshot.title,
        "content": snapshot.content,
        "sources": [sources[key] for key in package.source_ids],
        "fact_check_summary": package.fact_check_summary or fact.overall_result.value,
        "special_check_summary": package.special_check_summary
        or f"{special.result.value}（{special.summary}）",
    })


class ArticleService:
    def __init__(self, tasks: TaskService) -> None:
        self._tasks = tasks

    async def get_current(self, task_id: str) -> ArticleVersion:
        state = await self._tasks.get_task(task_id)
        if state.article_version is None:
            raise NotFoundError("稿件尚未生成")
        return await self._tasks.get_article_version(task_id, state.article_version)

    async def export(
        self, task_id: str, *, format: ExportFormat | Literal["delivery"]
    ) -> ArticleExport:
        await self._tasks.get_task(task_id)
        token = generate_id("EXPORT")
        if not await self._tasks.try_acquire_lock(task_id, token):
            raise BusyError("任务正在执行，请稍后导出")
        try:
            state = await self._tasks.get_task(task_id)
            package = state.delivery_package
            snapshot = None
            if package is not None:
                try:
                    snapshot = await self._tasks.get_article_version(
                        task_id, package.article_version
                    )
                except NotFoundError as exc:
                    raise ConflictError("交付稿件的历史版本缺失，不能导出") from exc
            approved = approved_package(task_id, state, snapshot)
            return await asyncio.to_thread(render_export, approved, format)
        finally:
            await self._tasks.release_lock(task_id, token)
