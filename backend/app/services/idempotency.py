from fastapi import HTTPException


def validate_replay(existing, actor_id, actor_field, fields):
    if getattr(existing, actor_field) != actor_id:
        raise HTTPException(status_code=409, detail="Request key belongs to a different original request.")
    for name, expected in fields.items():
        if getattr(existing, name) != expected:
            raise HTTPException(status_code=409, detail="Request key was already used for different details. Refresh the saved record before retrying.")
