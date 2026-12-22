"""Turns the docs page into Markdown, so an agent can read it without the page around it."""

from html.parser import HTMLParser
import re

RAW = re.compile(r"https://github\.com/([^/]+/[^/]+)/blob/")


class Reader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.out = []
        self.lists = []
        self.link = None
        self.pre = False
        self.reading = False
        self.button = False
        self.cells = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "article":
            self.reading = True
        if not self.reading:
            return
        if tag == "button":
            self.button = True
        elif tag in ("h2", "h3"):
            self.out.append("\n\n" + "#" * int(tag[1]) + " ")
        elif tag in ("p", "table"):
            self.out.append("\n\n")
        elif tag in ("ul", "ol"):
            self.lists.append(0 if tag == "ol" else None)
            self.out.append("\n")
        elif tag == "li":
            if self.lists[-1] is None:
                self.out.append("\n- ")
            else:
                self.lists[-1] += 1
                self.out.append(f"\n{self.lists[-1]}. ")
        elif tag == "pre":
            self.pre = True
            self.out.append("\n\n```" + attrs.get("data-language", "") + "\n")
        elif tag == "code" and not self.pre:
            self.out.append("`")
        elif tag == "strong":
            self.out.append("**")
        elif tag == "span" and attrs.get("class") == "stopMeta":
            self.out.append(": ")
        elif tag == "a":
            # Links within the page have nothing to point to here.
            href = attrs["href"]
            self.link = None if href.startswith("#") else RAW.sub(r"https://raw.githubusercontent.com/\1/", href)
            self.out.append("[" if self.link else "")
        elif tag == "tr":
            self.out.append("\n|")
            self.cells = 0
        elif tag in ("td", "th"):
            self.out.append(" ")
            self.cells += 1

    def handle_endtag(self, tag):
        if not self.reading:
            return
        if tag == "article":
            self.reading = False
        elif tag == "button":
            self.button = False
        elif tag in ("ul", "ol"):
            self.lists.pop()
        elif tag == "pre":
            self.pre = False
            self.out.append("\n```")
        elif tag == "code" and not self.pre:
            self.out.append("`")
        elif tag == "strong":
            self.out.append("**")
        elif tag == "a":
            self.out.append(f"]({self.link})" if self.link else "")
        elif tag in ("td", "th"):
            self.out.append(" |")
        elif tag == "thead":
            self.out.append("\n|" + " --- |" * self.cells)

    def handle_data(self, text):
        if self.reading and not self.button:
            if not self.pre:
                text = re.sub(r"\s+", " ", text)
                if "".join(self.out[-3:])[-1:] in ("", " ", "\n"):
                    text = text.lstrip()
            self.out.append(text)


def markdown(page):
    reader = Reader()
    reader.feed(page)
    text = "".join(reader.out)
    return re.sub(r"[ \t]+\n", "\n", re.sub(r"\n{3,}", "\n\n", text)).strip() + "\n"
