"""Generated models: field names that Python or pydantic does not allow as they are."""

from __future__ import annotations

import keyword
from typing import Any, Dict, Iterator, Type

import pydantic

from medisync._generated import connect_types, live_types, platform_types
from medisync._models import BaseModel
from medisync.types import Note

from .support import json_answer, mock_api

NOTE: Dict[str, Any] = {
    "encounter_id": "enc_4711",
    "model": "ms-notes-2",
    "fields": [
        {
            "id": "blutdruck_sys",
            "state": "value",
            "value": 145,
            "detail": None,
            "evidence": [{"quote": "Der Blutdruck liegt heute bei 145 zu 90.", "segment": 0}],
            "confidence": 0.88,
        }
    ],
}


def _models() -> Iterator[Type[BaseModel]]:
    for module in (platform_types, connect_types, live_types):
        for value in vars(module).values():
            if isinstance(value, type) and issubclass(value, BaseModel) and value is not BaseModel:
                yield value


def test_note_fields_reads_as_in_the_docs() -> None:
    client, _, _ = mock_api([json_answer(200, NOTE)])
    note = client.notes.create(transcript="Der Blutdruck liegt heute bei 145 zu 90.", form={"sections": []})
    assert isinstance(note, Note)
    assert [f.id for f in note.fields] == ["blutdruck_sys"]
    assert note.fields[0].value == 145
    assert note.fields is note.fields_
    assert note.to_dict()["fields"][0]["id"] == "blutdruck_sys"
    assert "fields" not in (note.model_extra or {})


def test_a_model_built_by_name_or_by_alias_has_both_names() -> None:
    by_alias = Note.model_validate(NOTE)
    by_name = Note(encounter_id=None, model="ms-notes-2", fields_=[])
    assert by_alias.fields == by_alias.fields_ and by_name.fields == []


def test_every_renamed_field_also_answers_to_its_api_name() -> None:
    renamed = 0
    for model in _models():
        for name, info in model.model_fields.items():
            api_name = info.alias
            if api_name is None or name != f"{api_name}_" or keyword.iskeyword(api_name) or hasattr(pydantic.BaseModel, api_name):
                continue
            renamed += 1
            assert isinstance(vars(model).get(api_name), property), f"{model.__name__}.{api_name}"
    assert renamed >= 4
