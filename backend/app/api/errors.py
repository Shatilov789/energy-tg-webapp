"""Ukrainian texts for the framework's own error replies (unknown route, wrong method and the like).

Our endpoints raise errors with Ukrainian texts already; this only replaces the default English
phrase that Starlette puts in when an error carries no text of its own.
"""

from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from starlette.exceptions import HTTPException as StarletteHTTPException

_UKRAINIAN = {
    HTTPStatus.BAD_REQUEST: "Некоректний запит",
    HTTPStatus.UNAUTHORIZED: "Потрібна авторизація",
    HTTPStatus.FORBIDDEN: "Доступ заборонено",
    HTTPStatus.NOT_FOUND: "Не знайдено",
    HTTPStatus.METHOD_NOT_ALLOWED: "Цей метод не підтримується",
    HTTPStatus.REQUEST_ENTITY_TOO_LARGE: "Запит завеликий",
    HTTPStatus.TOO_MANY_REQUESTS: "Забагато запитів, спробуйте пізніше",
    HTTPStatus.INTERNAL_SERVER_ERROR: "Помилка сервера",
}


def ukrainian_detail(status_code: int, detail: object) -> object:
    """The Ukrainian text in place of the default English phrase; any other detail stays as is."""
    try:
        status = HTTPStatus(status_code)
    except ValueError:
        return detail
    if detail == status.phrase:
        return _UKRAINIAN.get(status, "Не вдалося виконати запит")
    return detail


async def _http_error(request: Request, exc: StarletteHTTPException):
    exc.detail = ukrainian_detail(exc.status_code, exc.detail)
    return await http_exception_handler(request, exc)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, _http_error)
