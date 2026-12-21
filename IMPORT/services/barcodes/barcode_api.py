from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, field_validator
import barcode
from barcode.writer import ImageWriter
from io import BytesIO
import base64
import hashlib
import re
import qrcode

app = FastAPI(title="Barcode + QR + GS1 API")

SUPPORTED_TYPES = list(barcode.PROVIDED_BARCODES) + ["qr", "gs1"]


# --------------------------
# Validation Helpers
# --------------------------

def validate_ean13(data):
    return re.fullmatch(r"\d{12,13}", data)

def validate_ean8(data):
    return re.fullmatch(r"\d{7,8}", data)

def validate_upc(data):
    return re.fullmatch(r"\d{11,12}", data)

def validate_code39(data):
    return re.fullmatch(r"[A-Z0-9\-.$/+% ]+", data)

def validate_gs1(data):
    # Basic GS1 AI format: (01)12345678901234(10)ABC123
    return re.fullmatch(r"(\(\d{2,4}\)[^\(\)]+)+", data)


# --------------------------
# Request model
# --------------------------

class BarcodeRequest(BaseModel):
    data: str
    barcode_type: str = "code128"
    width: int = 300
    height: int = 100
    output_format: str = "image"

    @field_validator("barcode_type")
    def validate_type(cls, v):
        if v not in SUPPORTED_TYPES:
            raise ValueError(f"Unsupported type: {v}")
        return v


# --------------------------
# Cache (simple memory)
# --------------------------

cache = {}

def cache_key(data, barcode_type, width, height):
    return hashlib.md5(f"{data}:{barcode_type}:{width}:{height}".encode()).hexdigest()


# --------------------------
# Core generator
# --------------------------

def generate_barcode(data, barcode_type, width, height):

    # -------- Validation --------
    if barcode_type == "ean13" and not validate_ean13(data):
        raise HTTPException(400, "EAN13 requires 12–13 digits")

    if barcode_type == "ean8" and not validate_ean8(data):
        raise HTTPException(400, "EAN8 requires 7–8 digits")

    if barcode_type == "upc" and not validate_upc(data):
        raise HTTPException(400, "UPC requires 11–12 digits")

    if barcode_type == "code39" and not validate_code39(data):
        raise HTTPException(400, "Invalid Code39 characters")

    if barcode_type == "gs1":
        if not validate_gs1(data):
            raise HTTPException(400, "Invalid GS1 format")
        barcode_type = "code128"  # GS1 uses Code128 encoding
        data = f"\xf1{data}"  # FNC1 prefix (simplified)

    # -------- QR Code --------
    if barcode_type == "qr":
        qr = qrcode.QRCode(box_size=10, border=2)
        qr.add_data(data)
        qr.make(fit=True)

        img = qr.make_image(fill="black", back_color="white")

        buffer = BytesIO()
        img.save(buffer, format="PNG")
        return buffer.getvalue()

    # -------- Standard Barcode --------
    try:
        barcode_class = barcode.get_barcode_class(barcode_type)

        writer_options = {
            "module_width": max(width / 1000, 0.1),
            "module_height": max(height / 10, 10),
            "write_text": True,
        }

        buffer = BytesIO()
        barcode_obj = barcode_class(data, writer=ImageWriter())
        barcode_obj.write(buffer, options=writer_options)

        return buffer.getvalue()

    except Exception as e:
        raise HTTPException(500, str(e))


# --------------------------
# Endpoint
# --------------------------

@app.get("/generate")
def generate(
    data: str,
    barcode_type: str = "code128",
    width: int = Query(300, ge=100, le=2000),
    height: int = Query(100, ge=50, le=1000),
    output_format: str = "image"
):

    key = cache_key(data, barcode_type, width, height)

    if key in cache:
        result = cache[key]
    else:
        result = generate_barcode(data, barcode_type, width, height)
        cache[key] = result

    if output_format == "base64":
        return {"image": base64.b64encode(result).decode()}

    return StreamingResponse(BytesIO(result), media_type="image/png")


# --------------------------
# Types endpoint
# --------------------------

@app.get("/types")
def types():
    return {"supported_types": SUPPORTED_TYPES}
