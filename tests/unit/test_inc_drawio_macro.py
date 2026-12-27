"""Unit tests for the draw.io macro `inc-drawio`, which embeds an existing diagram."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from confluence_markdown_exporter.confluence import Page

OWN_PAGE_ID = 100
SOURCE_PAGE_ID = 200


def _attachments(page_id: int, name: str) -> list[SimpleNamespace]:
    return [
        SimpleNamespace(
            id=f"{page_id}-{title}",
            file_id="",
            title=title,
            export_path=Path(f"{page_id}/{file_name}"),
        )
        for title, file_name in ((name, f"{name}.drawio"), (f"{name}.png", f"{name}.png"))
    ]


def _page(page_id: int, attachments: list[SimpleNamespace], **params: str) -> Page:
    """Create a page with one `inc-drawio` macro that has the given parameters."""
    storage_params = "".join(
        f'<ac:parameter ac:name="{name}">{value}</ac:parameter>' for name, value in params.items()
    )
    return Page.model_construct(
        id=page_id,
        title="Page",
        base_url="https://example.com",
        body='<div class="conf-macro output-block" data-macro-name="inc-drawio" '
        'data-macro-id="id-1"><div class="drawio-macro" data-macroid="id-1"></div></div>',
        body_export="",
        body_storage='<ac:structured-macro ac:name="inc-drawio" ac:macro-id="id-1">'
        f"{storage_params}</ac:structured-macro>",
        editor2="",
        attachments=attachments,
    )


def _convert(page: Page) -> str:
    with patch.object(
        Page.Converter, "_get_path_for_href", lambda _self, path, _style: path.as_posix()
    ):
        return Page.Converter(page).convert(page.body).strip()


def _link(page_id: int) -> str:
    return f"[![network]({page_id}/network.png)]({page_id}/network.drawio)"


def test_diagram_of_another_page_is_linked_and_exported() -> None:
    """The diagram comes from the page in `pageId`, not from a namesake on this page."""
    own = _attachments(OWN_PAGE_ID, "network")
    source = _page(SOURCE_PAGE_ID, _attachments(SOURCE_PAGE_ID, "network"))
    page = _page(OWN_PAGE_ID, own, diagramName="network", pageId=str(SOURCE_PAGE_ID))

    with patch.object(Page, "from_id", return_value=source) as from_id:
        assert _convert(page) == _link(SOURCE_PAGE_ID)
        exported = page._attachments_for_export()

    from_id.assert_called_with(SOURCE_PAGE_ID, "https://example.com")
    assert [a for a in exported if a not in own] == source.attachments


@pytest.mark.parametrize("params", [{}, {"pageId": str(OWN_PAGE_ID)}])
def test_diagram_of_the_same_page_is_linked_and_exported(params: dict[str, str]) -> None:
    """Without `pageId`, the draw.io app looks for the diagram on the current page."""
    page = _page(
        OWN_PAGE_ID, _attachments(OWN_PAGE_ID, "network"), diagramName="network", **params
    )

    with patch.object(Page, "from_id", side_effect=AssertionError):
        assert _convert(page) == _link(OWN_PAGE_ID)
        assert page._attachments_for_export() == page.attachments


@pytest.mark.parametrize(
    "params",
    [
        {"service": "GDrive", "sFileId": "file-1"},
        {"service": "OneDrive", "odriveId": "file-1"},
        {"diagramUrl": "https://example.com/network.drawio"},
        {"csvFileUrl": "https://example.com/network.csv"},
    ],
)
def test_external_diagram_leaves_a_comment(params: dict[str, str]) -> None:
    """A diagram outside Confluence must not be replaced by a namesake on this page."""
    page = _page(
        OWN_PAGE_ID, _attachments(OWN_PAGE_ID, "network"), diagramName="network", **params
    )

    assert _convert(page) == "<!-- DrawIO diagram `network` is stored outside Confluence -->"


def test_diagram_of_an_inaccessible_page_leaves_a_comment() -> None:
    """A source page that cannot be read has no attachments."""
    page = _page(OWN_PAGE_ID, [], diagramName="network", pageId=str(SOURCE_PAGE_ID))

    with patch.object(Page, "from_id", return_value=_page(SOURCE_PAGE_ID, [])):
        assert _convert(page) == "<!-- DrawIO diagram `network` not found -->"
        assert page._attachments_for_export() == []


def test_macro_of_an_included_page_leaves_a_comment() -> None:
    """A macro id unknown to this page's storage belongs to an included page."""
    page = _page(OWN_PAGE_ID, _attachments(OWN_PAGE_ID, "network"), diagramName="network")
    page.body = page.body.replace("id-1", "id-of-included-page")

    assert _convert(page) == "<!-- DrawIO diagram (source not found) -->"
