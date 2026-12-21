import uuid
import warnings
from pathlib import PurePosixPath
from PIL import Image, UnidentifiedImageError
from django.core.exceptions import ValidationError
from django.utils import timezone


def event_image_path(instance, filename):
    suffix = PurePosixPath(filename).suffix.lower()
    return f"event_images/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{suffix}"


def validate_event_image(value):
    if not value:
        return
    formats = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}
    suffix = PurePosixPath(value.name).suffix.lower()
    if suffix not in formats:
        raise ValidationError("Выберите изображение JPG, PNG или WEBP.")
    try:
        if value.size > 5 * 1024 * 1024:
            raise ValidationError("Размер изображения не должен превышать 5 МБ.")
        value.open("rb")
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(value) as picture:
                if picture.format != formats[suffix]:
                    raise ValidationError("Расширение файла не соответствует формату изображения.")
                if picture.width * picture.height > 20_000_000:
                    raise ValidationError("Изображение не должно содержать больше 20 млн пикселей.")
                picture.verify()
            value.seek(0)
            with Image.open(value) as picture:
                picture.load()
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ValidationError("Изображение слишком большое: допустимо до 20 млн пикселей.") from None
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
        raise ValidationError("Не удалось прочитать изображение. Выберите исправный JPG, PNG или WEBP.") from None
    finally:
        try:
            value.seek(0)
        except (OSError, ValueError):
            pass
