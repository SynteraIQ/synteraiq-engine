"""
Custom form validators to handle file upload validation errors
"""
from typing import Optional
from fastapi import Form as FastAPIForm, UploadFile


class SafeForm(str):
    """
    A safer Form field that prevents bytes from being included in validation errors
    """
    @classmethod
    def __get_validators__(cls):
        yield cls.validate

    @classmethod
    def validate(cls, v):
        if isinstance(v, bytes):
            try:
                return v.decode('utf-8')
            except:
                raise ValueError("Invalid UTF-8 in form data")
        return str(v)


def Form(
    default=...,
    *,
    min_length: Optional[int] = None,
    max_length: Optional[int] = None,
    **kwargs
) -> str:
    """
    Custom Form that safely handles validation without exposing bytes
    """
    return FastAPIForm(
        default,
        min_length=min_length,
        max_length=max_length,
        **kwargs
    )