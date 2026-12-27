from typing import Any
from fastapi import APIRouter, Depends, HTTPException, status

from app.models.schemas import ChatAskRequest, ChatAskResponse
from app.services import rag_service
from app.services.auth_service import get_current_user
from app.services.embedding_service import EmbeddingError
from app.services.ollama_service import (
    OllamaError,
    OllamaModelNotFoundError,
    OllamaUnavailableError,
)
from app.services.rag_service import EmptyQuestionError, NoDocumentsAvailableError
from app.services.vector_service import VectorStoreError

router = APIRouter(prefix="/chat", tags=["Chat"])


@router.post("/ask", response_model=ChatAskResponse)
def ask_knowvia(
    payload: ChatAskRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> ChatAskResponse:
    try:
        result = rag_service.ask_question(payload.question, user_id=current_user["id"])
        return ChatAskResponse(**result)
    except EmptyQuestionError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except NoDocumentsAvailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except (OllamaUnavailableError, OllamaModelNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except OllamaError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    except (EmbeddingError, VectorStoreError) as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc
