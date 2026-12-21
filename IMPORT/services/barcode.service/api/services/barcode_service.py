from .generators import *
from .GS1parser import parse_gs1, gs1_to_code128
from ..loggingconfig import logger
import hashlib
from ..cache import cache


def make_cache_key(data, barcode_type):
    return hashlib.md5(f"{data}:{barcode_type}".encode()).hexdigest()

def generate(data, barcode_type):
    
    key = make_cache_key(data, barcode_type)

    # Check cache
    cached = cache.get(key)
    if cached:
        logger.info(f"Serving barcode FROM CACHE type={barcode_type}")
        return cached

    logger.info(f"Generating NEW barcode type={barcode_type}")

    try:

        match barcode_type:
            case "qr":
                result = generate_qr(data)
            case "datamatrix":
                result = generate_datamatrix(data)
            case "pdf417":
                result = generate_pdf417(data)
            case "gs1":
                parse_gs1(data)
                encoded = gs1_to_code128(data)
                result = generate_code128(encoded)
            case "ean13":
                result = generate_ean13(data)
            case "code128" :
                result = generate_code128(data)
            case _:
                logger.debug(f"Generated default: code128")
                result = generate_code128(data)

        if result is not None: cache.set(key, result)

        return result

    except Exception as e:
        logger.error(f"Generation failed: {barcode_type} error={e}")
        raise
