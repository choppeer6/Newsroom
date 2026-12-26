"""Render approved article files in memory. No database or network access."""

import re
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from typing import Literal
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from app.core.errors import ConflictError
from app.schemas.domain import DeliveryPackage, ResearchSource

ExportFormat = Literal["txt", "md", "docx", "zip"]
MEDIA_TYPES = {
    "txt": "text/plain",
    "md": "text/markdown",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "zip": "application/zip",
}


@dataclass(frozen=True)
class ArticleExport:
    content: bytes
    filename: str
    media_type: str
    version: int


def _reference_lines(index: int, source: ResearchSource) -> list[str]:
    lines = [f"{index}. [{source.source_id}] {source.title}"]
    if source.url:
        lines.append(f"URL: {source.url}")
    elif source.document_id:
        lines.append(f"内部资料: {source.locator}")
    if source.publisher:
        lines.append(f"发布机构: {source.publisher}")
    if source.published_at:
        lines.append(f"发布时间: {source.published_at.isoformat()}")
    return lines


def _text(package: DeliveryPackage, *, markdown: bool) -> bytes:
    references = "\n\n".join(
        "\n   ".join(_reference_lines(index, source))
        for index, source in enumerate(package.sources, start=1)
    )
    title = f"# {package.title}" if markdown else package.title
    heading = "## 参考来源" if markdown else "参考来源"
    return f"{title}\n\n{package.content}\n\n{heading}\n\n{references}".encode("utf-8")


def _archive(entries: dict[str, bytes], prepared_at: datetime) -> bytes:
    # Use the delivery time, not the instant of download or the ZIP epoch.
    timestamp = prepared_at.timetuple()[:6]
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        for name, content in entries.items():
            archive.writestr(ZipInfo(name, timestamp), content, compress_type=ZIP_DEFLATED)
    return stream.getvalue()


def _word(package: DeliveryPackage) -> bytes:
    document = Document()
    document.core_properties.author = "Newsroom"
    document.core_properties.created = package.prepared_at
    document.core_properties.modified = package.prepared_at
    document.core_properties.subject = f"{package.article_id} v{package.article_version}"
    section = document.sections[0]
    section.left_margin = section.right_margin = Inches(1)
    for name, size, east_asia in (
        ("Normal", 12, "宋体"), ("Title", 18, "黑体"), ("Heading 1", 15, "黑体"),
    ):
        style = document.styles[name]
        style.font.name = "Times New Roman"
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor(0, 0, 0)
        fonts = style.element.rPr.rFonts
        for key in list(fonts.attrib):
            if key.lower().endswith("theme"):
                del fonts.attrib[key]
        fonts.set(qn("w:eastAsia"), east_asia)
        style.paragraph_format.line_spacing = 1.15
        style.paragraph_format.space_after = Pt(6)
    title = document.styles["Title"]
    title.font.bold = True
    title.paragraph_format.keep_with_next = True
    for border in title.element.xpath("./w:pPr/w:pBdr/w:bottom"):
        border.set(qn("w:val"), "nil")

    document.add_heading(package.title, 0).alignment = WD_ALIGN_PARAGRAPH.CENTER
    # Keep blank paragraphs, tabs and spaces. Word uses native paragraph breaks.
    for line in re.split(r"\r\n?|\n", package.content):
        document.add_paragraph(line)
    document.add_heading("参考来源", 1)
    for index, source in enumerate(package.sources, start=1):
        label, *details = _reference_lines(index, source)
        paragraph = document.add_paragraph(label)
        paragraph.paragraph_format.keep_together = True
        for detail in details:
            paragraph.add_run().add_break()
            if source.url and detail.startswith("URL: "):
                link = OxmlElement("w:hyperlink")
                link.set(qn("r:id"), paragraph.part.relate_to(
                    source.url, RT.HYPERLINK, is_external=True
                ))
                run = paragraph.add_run(source.url)
                run.font.underline = True
                run.font.color.rgb = RGBColor.from_string("245589")
                link.append(run._r)
                paragraph._p.append(link)
            else:
                paragraph.add_run(detail)

    stream = BytesIO()
    document.save(stream)
    with ZipFile(stream) as parts:
        return _archive(
            {name: parts.read(name) for name in parts.namelist()}, package.prepared_at
        )


def render_delivery_markdown(package: DeliveryPackage) -> str:
    lines = [
        f"# {package.title or '（未提供标题）'}",
        "",
        f"> 任务 {package.task_id} · 稿件 {package.article_id} 第 "
        f"{package.article_version} 版 · 材料包 {package.package_id}",
        "",
        package.content or "（未提供正文）",
        "",
        "## 来源清单",
    ]
    if package.sources:
        for index, source in enumerate(package.sources, start=1):
            locator = source.locator
            lines.append(
                f"{index}. [{source.source_id}] {source.title}"
                + (f" — {locator}" if locator else "")
            )
    else:
        lines.append("（无关联来源）")
    lines.extend(
        [
            "",
            "## 核查与检查结论",
            f"- 事实核查（{package.fact_check_report_id}）：{package.fact_check_summary or '（未提供）'}",
            f"- 专项检查（{package.special_check_report_id}）：{package.special_check_summary or '（未提供）'}",
            "",
            "> 本文件为待发布材料，由用户复核后自行提交外部渠道；系统不执行对外发布。",
            "",
        ]
    )
    return "\n".join(lines)


def render_export(
    package: DeliveryPackage, format: ExportFormat | Literal["delivery"]
) -> ArticleExport:
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "_", package.article_id)[:64]
    version = package.article_version
    base = f"newsroom_{safe_id}_v{version}"
    if format == "delivery":
        return ArticleExport(
            render_delivery_markdown(package).encode("utf-8"),
            f"{safe_id}-v{version}.md", MEDIA_TYPES["md"], version,
        )
    if format not in MEDIA_TYPES:
        raise ValueError("不支持的导出格式")
    if format in {"txt", "md"}:
        content = _text(package, markdown=format == "md")
    else:
        try:
            content = _word(package)
        except ValueError as exc:
            raise ConflictError("稿件或来源含 Word 不支持的字符，请下载 TXT 或 Markdown") from exc
        if format == "zip":
            content = _archive({
                f"{base}.docx": content,
                f"{base}.txt": _text(package, markdown=False),
                f"{base}.md": _text(package, markdown=True),
                "交付材料.md": render_delivery_markdown(package).encode("utf-8"),
            }, package.prepared_at)
    return ArticleExport(content, f"{base}.{format}", MEDIA_TYPES[format], version)
