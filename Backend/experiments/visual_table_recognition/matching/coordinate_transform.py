"""Image pixels <-> canonical PDF points. Images are pdfium renders of the displayed page (CropBox and page rotation
already applied), so the only transform left is the render scale. PyMuPDF words are moved into the same space with
page.rotation_matrix (extractors/pdf_text.py)."""


def to_points(box, dpi: int):
    return [v * 72 / dpi for v in box]


def to_pixels(box, dpi: int):
    return [v * dpi / 72 for v in box]
