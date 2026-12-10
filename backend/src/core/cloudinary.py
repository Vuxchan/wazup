import cloudinary
import cloudinary.uploader
import cloudinary.api
from src.core.config import settings
from fastapi import UploadFile
from typing import Any
from uuid import UUID, uuid4
from typing import List

cloudinary.config( 
    cloud_name = settings.CLOUDINARY_CLOUD_NAME, 
    api_key = settings.CLOUDINARY_API_KEY, 
    api_secret = settings.CLOUDINARY_API_SECRET,
    secure=True
)

def upload_img_avatar(file: UploadFile, user_id: UUID) -> Any:
    result = cloudinary.uploader.upload(file.file, transformation=[
        {"width": 200, "height": 200, "crop": "fill"},
        {"quality": "auto"}
    ], folder="chat_app/avatars", resource_type="image", public_id=f"{str(user_id)}")
    return result

def upload_img_conversation(file: UploadFile, conversation_id: UUID) -> Any:
    result = cloudinary.uploader.upload(file.file, transformation=[
        {"quality": "auto", "fetch_format": "auto"},
        {"width": 1024, "height": 1024, "crop": "limit"}
    ], folder=f"wazup/conversation/{conversation_id}", resource_type="image", public_id=f"{str(uuid4())}")
    return result

def delete_by_public_id(public_id: str) -> str:
    result = cloudinary.uploader.destroy(public_id)
    return result["result"]

def delete_orphan_files(public_ids: List[str]) -> List[str]:
    result = cloudinary.api.delete_resources(public_ids, timeout=30)
    return result["deleted"].keys()