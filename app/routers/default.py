from fastapi import APIRouter, Response

from app.constants import APP_NAME

router = APIRouter()


@router.get("/")
def homepage() -> Response:
    return Response(APP_NAME)
