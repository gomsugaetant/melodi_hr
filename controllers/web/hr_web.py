from __future__ import annotations

from base.components import admin_layout
from core.page_builder import Component, Page
from core.routing import Request, Response
from core.routing.decorator import require_permission


class HRWebController:
    """Contrôleur Web SPA pour MELODI RH (/admin/melodi_hr/). Zéro requête DB."""

    @staticmethod
    @require_permission("melodi_hr.hr:read")
    async def index(request: Request, response: Response):
        content = Component(module_name="melodi_hr", name="hr_shell")
        content.add_template("spa/hr_shell.html")
        page = Page("MELODI RH", admin_layout(content))
        return await response.render_page(page)
