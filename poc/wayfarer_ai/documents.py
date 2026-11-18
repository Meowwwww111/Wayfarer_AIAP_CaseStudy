"""Bounded decoding of already-admitted sanitized artifacts, never sanitization.

Call through PermittedEvidenceBroker: it obtains trusted authorization before
fetching content. This internal decoder is not a raw upload/permission endpoint.
PDF text extraction is isolated and never runs OCR or embedded actions.
"""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import hashlib
from io import BytesIO
import json
import logging
import math
import multiprocessing
import os
import warnings

from pydantic import TypeAdapter, ValidationError
from .contracts import EvidencePage
from .errors import BoundaryError

JSON_MEDIA_TYPE = 'application/vnd.wayfarer.sections+json'
PDF_MEDIA_TYPE = 'application/pdf'


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError()
        result[key] = value
    return result


def _pdf_worker(content, pages, connection, cpu_seconds):
    # Library warnings and arbitrary parser exceptions stay inside the worker.
    logging.disable(logging.CRITICAL)
    warnings.simplefilter('ignore')
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024, 256 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds))
        with open(os.devnull, 'w') as sink, redirect_stdout(sink), redirect_stderr(sink):
            from pypdf import PdfReader, apply_configuration, Configuration
            # Process-local configuration; never relax the host's parser limits.
            configuration = Configuration(maximum_declared_stream_length=1_000_000,
                array_based_stream_maximum_output_length=1_000_000, array_maximum_element_count=10000,
                dictionary_maximum_element_count=10000, jbig2_maximum_output_length=1_000_000,
                lzw_maximum_output_length=1_000_000, run_length_maximum_output_length=1_000_000,
                zlib_maximum_output_length=1_000_000, zlib_maximum_recovery_input_length=1_000_000,
                brotli_maximum_output_length=1_000_000, image_maximum_buffer_size=1_000_000,
                stream_decoding_work_maximum_length=4_000_000, stream_parsing_work_maximum_count=100000,
                page_tree_maximum_entries=500, page_tree_maximum_depth=32,
                jbig2dec_binary=None, disable_legacy_handling=True)
            with apply_configuration(configuration):
                output = _extract_pdf_pages(PdfReader, content, pages)
            connection.send((True, output))
    except Exception as exc:
        try:
            code = 'BUDGET_EXHAUSTED' if isinstance(exc, MemoryError) or type(exc).__name__ == 'LimitReachedError' else 'INVALID_PROVENANCE'
            connection.send((False, code))
        except (OSError, EOFError):
            pass
    finally:
        connection.close()


def _extract_pdf_pages(PdfReader, content, pages):
    reader = PdfReader(BytesIO(content), strict=True)
    if reader.is_encrypted or len(reader.pages) > 500 or any(page > len(reader.pages) for page in pages):
        raise ValueError()
    output = []
    total = 0
    for number in pages:
        text = reader.pages[number - 1].extract_text() or ''
        total += len(text)
        if len(text) > 20000 or total > 200000:
            raise MemoryError()
        output.append({'page': number, 'sections': [{'section': 'body', 'anchor': f'page-{number}-text',
                       'text': text, 'readable': bool(text.strip())}]})
    return output

class AdmittedDocumentDecoder:
    def __init__(self, *, max_bytes=5_000_000, timeout_seconds=5.0):
        if type(max_bytes) is not int or not 1 <= max_bytes <= 5_000_000:
            raise BoundaryError('INVALID_SCHEMA')
        if type(timeout_seconds) not in (int, float) or not 0 < timeout_seconds <= 30:
            raise BoundaryError('INVALID_SCHEMA')
        self.max_bytes = max_bytes
        self.timeout_seconds = timeout_seconds

    def decode(self, document, allowed_pages):
        try:
            content = document.content
            if type(content) is not bytes or not content or len(content) > self.max_bytes:
                raise BoundaryError('BUDGET_EXHAUSTED')
            if (type(allowed_pages) is not list or not 1 <= len(allowed_pages) <= 50
                    or any(type(p) is not int or p < 1 for p in allowed_pages)
                    or len(set(allowed_pages)) != len(allowed_pages)):
                raise BoundaryError('INVALID_SCHEMA')
            if hashlib.sha256(content).hexdigest() != document.reference.digest:
                raise BoundaryError('INVALID_PROVENANCE')
            if document.mediaType == JSON_MEDIA_TYPE:
                raw = json.loads(content, object_pairs_hook=_pairs,
                                 parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
            elif document.mediaType == PDF_MEDIA_TYPE:
                raw = self._pdf(content, allowed_pages)
            else:
                raise BoundaryError('INVALID_SCHEMA')
            pages = TypeAdapter(list[EvidencePage]).validate_python(raw, strict=True)
            if len(pages) > 500 or len({p.page for p in pages}) != len(pages):
                raise BoundaryError('INVALID_PROVENANCE')
            if not set(allowed_pages).issubset({p.page for p in pages}):
                raise BoundaryError('INVALID_PROVENANCE')
            selected = [p for p in pages if p.page in allowed_pages]
            if sum(len(s.text) for p in selected for s in p.sections) > 200000:
                raise BoundaryError('BUDGET_EXHAUSTED')
            return selected
        except BoundaryError:
            raise
        except (ValidationError, ValueError, TypeError, AttributeError, RecursionError, UnicodeError):
            raise BoundaryError('INVALID_SCHEMA') from None

    def _pdf(self, content, allowed_pages):
        context = multiprocessing.get_context('spawn')
        receive, send = context.Pipe(duplex=False)
        process = context.Process(target=_pdf_worker, args=(content, allowed_pages, send, max(1, math.ceil(self.timeout_seconds))), daemon=True)
        try:
            process.start()
            send.close()
            if not receive.poll(self.timeout_seconds):
                raise BoundaryError('TIMEOUT')
            success, value = receive.recv()
            if not success:
                raise BoundaryError(value)
            return value
        except BoundaryError:
            raise
        except (OSError, EOFError, ValueError, TypeError):
            raise BoundaryError('INVALID_PROVENANCE') from None
        finally:
            receive.close()
            send.close()
            if process.pid is not None:
                process.join(timeout=0.1)
                if process.is_alive():
                    process.terminate()
                    process.join(timeout=1)
                if process.is_alive():
                    process.kill()
                    process.join(timeout=1)
                process.close()
