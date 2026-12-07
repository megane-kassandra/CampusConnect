import base64
import io

import qrcode
from qrcode.constants import ERROR_CORRECT_M


class QRImageRenderer:
    """Adapter autour de la librairie `qrcode`. L'image ne contient que l'URL."""

    def render_png(self, url: str) -> bytes:
        qr = qrcode.QRCode(error_correction=ERROR_CORRECT_M, box_size=8, border=2)
        qr.add_data(url)
        qr.make(fit=True)
        buffer = io.BytesIO()
        qr.make_image(fill_color="black", back_color="white").save(buffer, format="PNG")
        return buffer.getvalue()

    def render_data_uri(self, url: str) -> str:
        return "data:image/png;base64," + base64.b64encode(self.render_png(url)).decode()
