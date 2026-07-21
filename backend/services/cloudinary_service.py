import cloudinary
import cloudinary.uploader
import os
from dotenv import load_dotenv
load_dotenv()

cloudinary.config(
    cloud_name=os.getenv('CLOUDINARY_CLOUD_NAME'),
    api_key=os.getenv('CLOUDINARY_API_KEY'),
    api_secret=os.getenv('CLOUDINARY_API_SECRET')
)

async def upload_image(filepath: str) -> str:
    result = cloudinary.uploader.upload(
        filepath,
        folder='autosocial',
        transformation=[
            {'width': 1080, 'height': 1080, 'crop': 'fill', 'gravity': 'center'}
        ]
    )
    return result['secure_url']
