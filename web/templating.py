"""Motor de templates (Jinja2) partilhado pelos controllers: o "V" do MVC."""
import inspect
from pathlib import Path

from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

# A assinatura de TemplateResponse mudou entre versoes do Starlette:
#   antiga: (name, {"request": request, ...})     nova: (request, name, context)
_REQUEST_FIRST = next(iter(inspect.signature(templates.TemplateResponse).parameters)) == "request"


def render(request, name: str, context: dict | None = None, status_code: int = 200):
    context = dict(context or {})
    if _REQUEST_FIRST:
        return templates.TemplateResponse(request, name, context, status_code=status_code)
    context["request"] = request
    return templates.TemplateResponse(name, context, status_code=status_code)
