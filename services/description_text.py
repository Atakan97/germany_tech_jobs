"""Keep visible description text, paragraphs and list items without AI dependencies."""

import html
import re
from html.parser import HTMLParser


BLOCK_TAGS = {
    "address", "article", "blockquote", "br", "div", "h1", "h2", "h3",
    "h4", "h5", "h6", "hr", "li", "ol", "p", "pre", "section",
    "table", "td", "th", "tr", "ul", "html", "body", "main", "dl", "dt", "dd",
}
INLINE_TAGS = {"a", "b", "code", "em", "i", "small", "span", "strong", "sub", "sup", "u"}
HTML_TAG_PATTERN = re.compile(
    r"</?(?:" + "|".join(sorted(BLOCK_TAGS | INLINE_TAGS | {"script", "style", "head", "img"}))
    + r")\b[^>]*>", re.IGNORECASE,
)


class DescriptionHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text_parts = []
        self.hidden_tag = None

    def handle_starttag(self, tag, attributes):
        if self.hidden_tag is not None:
            return
        if tag in {"script", "style", "head"}:
            self.hidden_tag = tag
        elif tag in BLOCK_TAGS:
            self.text_parts.append("\n")
        elif tag not in INLINE_TAGS and tag != "img":
            self.text_parts.append(self.get_starttag_text())

    def handle_endtag(self, tag):
        if self.hidden_tag is not None:
            if tag == self.hidden_tag:
                self.hidden_tag = None
            return
        if tag in BLOCK_TAGS:
            self.text_parts.append("\n")
        elif tag not in INLINE_TAGS and tag != "img":
            self.text_parts.append(f"</{tag}>")

    def handle_data(self, text):
        if self.hidden_tag is None:
            self.text_parts.append(text)


def clean_description(text: str) -> str:
    # Plain text may contain examples such as XML <Customer> tags.
    if HTML_TAG_PATTERN.search(text):
        parser = DescriptionHTMLParser()
        parser.feed(text)
        parser.close()
        text = "".join(parser.text_parts)
    else:
        text = html.unescape(text)
    paragraphs = []
    for paragraph in text.splitlines():
        cleaned_paragraph = " ".join(paragraph.split())
        if cleaned_paragraph:
            paragraphs.append(cleaned_paragraph)
    return "\n".join(paragraphs)

