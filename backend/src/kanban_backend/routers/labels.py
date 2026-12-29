from __future__ import annotations

import re

from fastapi import APIRouter, Depends

from .. import auth
from ..errors import ApiError, not_found
from ..models import CreateLabelInput, Label, RenameLabelInput, User
from ..store import new_id, store
from .projects import get_project_or_404

router = APIRouter(tags=["Labels"])

_PALETTE = ["#3b82f6", "#8b5cf6", "#ef4444", "#f97316", "#10b981", "#06b6d4", "#eab308"]


_HEX_COLOR = re.compile(r"#(?:[0-9a-f]{3}|[0-9a-f]{6})")


def _clean_color(color: str | None) -> str | None:
    """A label color as lowercase `#rgb`/`#rrggbb`, None if not given.

    The frontend uses it directly as a CSS background color, so anything
    else would just render as no color at all.
    """
    if color is None or not color.strip():
        return None
    color = color.strip().lower()
    if not _HEX_COLOR.fullmatch(color):
        raise ApiError(400, "Label color must be a hex color such as #3b82f6")
    return color


def get_label_or_404(label_id: str) -> Label:
    label = store.labels.get(label_id)
    if label is None:
        raise not_found("Label not found")
    return label


@router.get("/projects/{projectId}/labels", response_model=list[Label])
def list_labels(projectId: str, user: User = Depends(auth.get_current_user)) -> list[Label]:
    get_project_or_404(projectId)
    auth.require_member(projectId, user)
    return store.labels.where(Label.projectId == projectId, order_by=(Label.name, Label.id))


@router.post("/projects/{projectId}/labels", status_code=201, response_model=Label)
def create_label(
    projectId: str, input: CreateLabelInput, user: User = Depends(auth.get_current_user)
) -> Label:
    get_project_or_404(projectId)
    auth.require_admin(projectId, user)

    name = input.name.strip().lower()
    if not name:
        raise ApiError(400, "Label name is required")
    if store.labels.first(Label.projectId == projectId, Label.name == name) is not None:
        raise ApiError(409, "That label already exists")

    existing_count = store.labels.count(Label.projectId == projectId)
    color = _clean_color(input.color) or _PALETTE[existing_count % len(_PALETTE)]
    label = Label(id=new_id("label"), projectId=projectId, name=name, color=color)
    store.labels[label.id] = label
    return label


@router.patch("/labels/{labelId}", response_model=Label)
def rename_label(labelId: str, input: RenameLabelInput, user: User = Depends(auth.get_current_user)) -> Label:
    label = get_label_or_404(labelId)
    auth.require_admin(label.projectId, user)

    # Same rules as create_label - otherwise a rename is a back door to a
    # blank or duplicate label name.
    name = input.name.strip().lower()
    if not name:
        raise ApiError(400, "Label name is required")
    duplicate = store.labels.first(
        Label.projectId == label.projectId, Label.name == name, Label.id != label.id
    )
    if duplicate is not None:
        raise ApiError(409, "That label already exists")

    label.name = name
    return label


@router.delete("/labels/{labelId}", status_code=204)
def delete_label(labelId: str, user: User = Depends(auth.get_current_user)) -> None:
    label = get_label_or_404(labelId)
    auth.require_admin(label.projectId, user)
    store.remove_label_everywhere(labelId)
    store.labels.pop(labelId, None)
