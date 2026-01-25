"""
Pydantic models for request validation
"""
from pydantic import BaseModel, Field
from typing import List, Optional, Literal

class RegisterModel(BaseModel):
    username: str = Field(..., min_length=3, max_length=30)
    email: str = Field(..., pattern=r"^\S+@\S+\.\S+$")
    password: str = Field(..., min_length=6)

class PostModel(BaseModel):
    email: Optional[str] = None
    content: str = Field(..., min_length=1)
    video_url: Optional[str] = None
    tags: List[str] = []
    visibility: Literal['public', 'friends', 'private'] = 'public'
    unlock_at: Optional[str] = None
    pieces: Optional[int] = None
