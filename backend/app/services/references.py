"""Collision-resistant document references, without rewriting historical references."""
from uuid import uuid4


def document_reference(prefix, day):
    return f'{prefix}-{day:%Y%m%d}-{uuid4().int % (10 ** 16):016d}'
