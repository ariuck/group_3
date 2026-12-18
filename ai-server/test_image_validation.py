"""AI server image upload validation tests."""
import io
import unittest

from PIL import Image

from image_validation import ImageDimensionsTooLarge, ImageValidationError, decode_uploaded_image


def make_image(size=(640, 480), image_format="JPEG"):
    buffer = io.BytesIO()
    Image.new("RGB", size, "white").save(buffer, format=image_format)
    return buffer.getvalue()


class ImageValidationTests(unittest.TestCase):
    def test_accepts_normal_camera_image(self):
        decoded = decode_uploaded_image(make_image((4848, 2704)))
        self.assertEqual(decoded.shape[:2], (2704, 4848))

    def test_rejects_excessive_pixel_count_before_decode(self):
        with self.assertRaises(ImageDimensionsTooLarge):
            decode_uploaded_image(make_image((5000, 5000)))

    def test_rejects_extreme_aspect_ratio(self):
        with self.assertRaises(ImageValidationError):
            decode_uploaded_image(make_image((9000, 500)))

    def test_rejects_unsupported_format(self):
        with self.assertRaises(ImageValidationError):
            decode_uploaded_image(make_image((640, 480), "BMP"))

    def test_rejects_corrupted_image(self):
        with self.assertRaises(ImageValidationError):
            decode_uploaded_image(b"not-an-image")


if __name__ == "__main__":
    unittest.main()
