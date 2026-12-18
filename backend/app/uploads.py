"""Read one page locally. Source bytes and OCR drafts live only for this request."""
import asyncio
import base64
import hmac
import io
import os
import secrets
import time
from functools import lru_cache
from threading import BoundedSemaphore

import pypdfium2 as pdfium
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import Field
from starlette.concurrency import run_in_threadpool

from app.accounts import owner
from app.schemas import Contract
from app.services import tts_service as tts
from app.services.document_instructions import (
    free_text_entries, header, looks_like_document, read_table, scan_transcript,
)

router = APIRouter()
MAX_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 20_000_000
reader_slot = BoundedSemaphore(1)
scan_voice_key = secrets.token_bytes(32)


class ScanAudio(Contract):
    transcript: str = Field(min_length=1, max_length=1500)
    token: str = Field(pattern=r"^[0-9]{1,12}\.[0-9a-f]{64}$")


def scan_voice_signature(identity, expiry, transcript):
    payload = f"{identity}.{expiry}.{transcript}".encode("utf-8")
    return hmac.digest(scan_voice_key, payload, "sha256").hex()


def add_scan_audio(entries, identity):
    if os.getenv("CM_AUDIO_MODE", "research") != "research":
        return
    expiry = str(int(time.time()) + 3600)
    for entry in entries:
        transcript = scan_transcript(entry)
        if transcript:
            signature = scan_voice_signature(identity, expiry, transcript)
            entry["scan_audio"] = {"transcript":transcript, "token":f"{expiry}.{signature}"}


@router.post("/api/prescription-scan-audio")
async def play_scan_summary(audio: ScanAudio, request: Request, identity: str = Depends(owner)):
    expiry, signature = audio.token.split(".")
    expected = scan_voice_signature(identity, expiry, audio.transcript)
    if not hmac.compare_digest(expected, signature) or int(expiry) <= time.time():
        raise HTTPException(403, "Upload the prescription again to refresh its audio.")
    if os.getenv("CM_AUDIO_MODE", "research") != "research":
        raise HTTPException(403, "Scan read-back is available in research mode.")
    voice_slot = request.app.state.scan_voice_slot
    try:
        await asyncio.wait_for(voice_slot.acquire(), timeout=60)
    except asyncio.TimeoutError:
        raise HTTPException(429, "The audio queue is busy. Try again in a moment.") from None
    try:
        if await request.is_disconnected():
            return Response(status_code=204)
        clip = await run_in_threadpool(tts.synthesize_scan_summary, audio.transcript)
    except tts.SpeechUnavailable:
        raise HTTPException(503, "Kannada audio is temporarily unavailable.") from None
    finally:
        voice_slot.release()
    return Response(clip.data, media_type=clip.media_type,
                    headers={"Cache-Control": "private, no-store"})


@lru_cache(maxsize=1)
def reader():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR()


def read_layout(image):
    import numpy as np
    image = image.convert("RGB")
    image.thumbnail((1900, 1900))
    # A white margin helps recognition near the page edges.
    padded = ImageOps.expand(image, border=20, fill="white")
    try:
        rows, _ = reader()(np.asarray(padded)[:, :, ::-1].copy())
    except Exception as exc:
        raise HTTPException(503, "The local image reader is unavailable. You can type the instruction.") from exc
    cells = []
    for points, text, score in rows or []:
        xs, ys = zip(*points)
        cells.append({"text":text, "score":float(score), "x":(min(xs)-20)/image.width,
                      "y":((min(ys)+max(ys))/2-20)/image.height, "h":(max(ys)-min(ys))/image.height})
    return cells


def read_image(image):
    return "\n".join(c["text"] for c in read_layout(image))


def preview(image):
    image = image.convert("RGB")
    image.thumbnail((1500, 1500))
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=84)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")


def inspect_page(data, mime, number, analyze=False, with_preview=True):
    pages, picture = 1, None
    boxes = []
    if mime == "text/plain":
        try:
            text = data.decode("utf-8-sig")
        except UnicodeError:
            raise HTTPException(422, "Save the text file as UTF-8 and try again.") from None
        if any(ord(c) < 32 and c not in "\r\n\t" for c in text):
            raise HTTPException(415, "Choose a plain text file, PDF, JPEG or PNG.")
        method = "Text file"
    elif mime == "application/pdf":
        try:
            with pdfium.PdfDocument(data) as doc:
                pages = len(doc)
                if not 1 <= number <= pages:
                    raise HTTPException(422, "Choose a page in this PDF.")
                page = doc[number - 1]
                width, height = page.get_size()
                if min(width, height) <= 0:
                    raise ValueError("Invalid page size")
                bitmap = page.render(scale=min(2.5, 1900 / max(width,height)))
                picture = bitmap.to_pil().convert("RGB")
                text = page.get_textpage().get_text_bounded()
        except (pdfium.PdfiumError, ValueError, IndexError, OSError):
            raise HTTPException(422, "This PDF could not be opened. Upload an unlocked copy or a clear photo.") from None
        method = "PDF text" if text.strip() else "Scanned PDF · OCR"
        if analyze and (not text.strip() or any(header(line) for line in text.splitlines())
                        or "frequency" in text.lower()):
            boxes = read_layout(picture)
            if not text.strip():
                text = "\n".join(c["text"] for c in boxes)
        elif not text.strip():
            text = read_image(picture)
    elif mime in ("image/jpeg", "image/png"):
        try:
            with Image.open(io.BytesIO(data), formats=["JPEG","PNG"]) as source:
                if source.width * source.height > MAX_PIXELS:
                    raise HTTPException(413, "Resize this image to 20 megapixels or less.")
                oriented = ImageOps.exif_transpose(source).convert("RGBA")
                picture = Image.new("RGB", oriented.size, "white")
                picture.paste(oriented, mask=oriented.getchannel("A"))
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
            raise HTTPException(422, "The photo could not be opened. Choose a valid JPEG or PNG.") from None
        method = "Photo · OCR"
        if analyze:
            boxes = read_layout(picture)
            text = "\n".join(c["text"] for c in boxes)
        else:
            text = read_image(picture)
    else:
        raise HTTPException(415, "Choose a PDF, JPEG, PNG or UTF-8 text file.")
    if number > pages:
        raise HTTPException(422, "This file has only one page.")
    if len(text) > 50000:
        raise HTTPException(422, "This page contains too much text. Upload a shorter excerpt.")
    result = {"text": text.strip(), "method": method, "pages": pages, "page": number,
              "preview": preview(picture) if picture and with_preview else None}
    if analyze:
        entries = read_table(boxes) if boxes else None
        if entries is None:
            # Flattened table cells cannot safely be assigned to a medicine.
            headings = {header(line) for line in text.splitlines()}
            has_table_headings = "frequency" in headings and "name" in headings
            entries = [] if has_table_headings or looks_like_document(text) else free_text_entries(text)
        result["entries"] = entries
    return result


@router.post("/api/prescription-upload")
async def upload(request: Request, page: int = Query(1, ge=1), analyze: bool = False,
                 with_preview: bool = True, identity: str = Depends(owner)):
    mime = request.headers.get("content-type", "").split(";")[0].lower()
    if mime not in {"application/pdf", "image/jpeg", "image/png", "text/plain"}:
        raise HTTPException(415, "Choose a PDF, JPEG, PNG or UTF-8 text file.")
    if not reader_slot.acquire(blocking=False):
        raise HTTPException(429, "Another file is being read. Please try again in a moment.")
    try:
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > MAX_BYTES:
                raise HTTPException(413, "Choose a file of 8 MB or less.")
            data.extend(chunk)
        if not data:
            raise HTTPException(422, "The file is empty.")
        result = await run_in_threadpool(inspect_page, bytes(data), mime, page, analyze, with_preview)
        entries = result.get("entries", ())
        saved = [entry for entry in entries if entry["fields"] or entry["check_text"]]
        if saved:
            await run_in_threadpool(request.app.state.store.save_prescription_page,
                                    identity, tts.digest(bytes(data)), page, saved)
        add_scan_audio(entries, identity)
        return result
    finally:
        reader_slot.release()

