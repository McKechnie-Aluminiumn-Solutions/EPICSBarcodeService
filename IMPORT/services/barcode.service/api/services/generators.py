from barcode import get_barcode_class
from barcode.writer import ImageWriter
from io import BytesIO
import qrcode
from pylibdmtx.pylibdmtx import encode
from pdf417gen import encode as pdf417_encode, render_image


def generate_ean13(data):
    """
    Generate EAN-13 barcode.
    Accepts 12 or 13 digits:
    - 12 → checksum auto-generated
    - 13 → assumes valid checksum
    """
    if not data.isdigit():
        raise ValueError(f"EAN13 must contain only digits - {data}")

    if len(data) not in (12, 13):
        raise ValueError(f"EAN13 must be 12 or 13 digits long - {data}")

    buffer = BytesIO()
    cls = get_barcode_class("ean13")
    cls(data, writer=ImageWriter()).write(buffer)

    return buffer.getvalue()

def generate_code128(data):
    buffer = BytesIO()
    cls = get_barcode_class("code128")
    cls(data, writer=ImageWriter()).write(buffer)
    return buffer.getvalue()


def generate_qr(data):
    qr = qrcode.make(data)
    buffer = BytesIO()
    qr.save(buffer, format="PNG")
    return buffer.getvalue()


def generate_datamatrix(data):
    encoded = encode(data.encode())
    return encoded.png


def generate_pdf417(data):
    codes = pdf417_encode(data)
    image = render_image(codes)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
