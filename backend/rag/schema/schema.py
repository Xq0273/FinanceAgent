from typing import List, Dict, Any, Union, Optional, Tuple, Literal, TypedDict


class PdfParserElement(TypedDict):
    type: Literal["text", "header", "table", "image", "caption"]
    content: Union[str, bytes]
    page_number: int
    bbox: Tuple[float, float, float, float]
    metadata: Dict[str, Any]
