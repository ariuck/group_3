"""Pre-decode validation for uploaded inspection images."""
import io
import warnings

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

MAX_IMAGE_PIXELS = 20_000_000
MAX_IMAGE_SIDE = 10_000
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}


class ImageValidationError(ValueError):
    pass


class ImageDimensionsTooLarge(ImageValidationError):
    pass


def decode_uploaded_image(raw):
    """Inspect image headers and dimensions before allocating decoded pixels."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as source:
                if source.format not in ALLOWED_IMAGE_FORMATS:
                    raise ImageValidationError("지원하지 않는 이미지 형식입니다. JPEG, PNG, WEBP만 가능합니다.")
                width, height = source.size
                if width < 1 or height < 1:
                    raise ImageValidationError("이미지 크기가 올바르지 않습니다.")
                if width > MAX_IMAGE_SIDE or height > MAX_IMAGE_SIDE or width * height > MAX_IMAGE_PIXELS:
                    raise ImageDimensionsTooLarge("이미지 해상도가 너무 큽니다. 최대 2,000만 픽셀까지 가능합니다.")
                if max(width / height, height / width) > 8:
                    raise ImageValidationError("이미지 가로·세로 비율이 올바르지 않습니다.")
                source.verify()
    except ImageDimensionsTooLarge:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ImageDimensionsTooLarge("이미지 해상도가 너무 큽니다. 최대 2,000만 픽셀까지 가능합니다.") from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        if isinstance(exc, ImageValidationError):
            raise
        raise ImageValidationError("유효하지 않거나 손상된 이미지 파일입니다.") from exc

    image = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ImageValidationError("이미지를 디코딩할 수 없습니다.")
    return image
