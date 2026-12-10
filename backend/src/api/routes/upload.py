from fastapi import APIRouter, status, HTTPException
from src.api.deps import SessionDep, CurrentUser, ValidateDep
from src.core.cloudinary import upload_img_conversation
from src import crud
from src.schemas import BaseFile
from fastapi.concurrency import run_in_threadpool

router = APIRouter(tags=["upload"], prefix="/uploads")

@router.post("/images", status_code=status.HTTP_200_OK, response_model=BaseFile)
async def upload_message_image(session: SessionDep, current_user: CurrentUser, validated_img: ValidateDep) -> str:
    if not validated_img:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No file uploaded")
    
    result = await run_in_threadpool(upload_img_conversation, validated_img, current_user.id)
    img_url = result["secure_url"]

    if not img_url:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Upload failed")

    file = crud.create_file(session, img_url, result["public_id"], current_user.id)
    res = BaseFile(id=file.id, url=img_url)
    
    return res