# -*- coding: utf-8 -*-
"""
build_docx.py — збирає звіт лабораторної роботи у форматі Word (.docx).

Текст, таблиці та зображення беруться з того самого HTML, що й для PDF
(build_reports.py), тому обидва варіанти звіту завжди однакові за змістом.

Запуск:
    python tools/build_docx.py        # звіт ЛР2
    python tools/build_docx.py 3      # звіт ЛР3
"""
import base64
import io
import os
import re
import sys
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import build_reports
from PIL import Image
from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

LABS = {
    2: ("Лабораторна_2_Звіт", "Звіт_ЛР2.docx",
        "Розробка графічної оболонки (GUI) клієнтської частини",
        build_reports.lab2),
    3: ("Лабораторна_3_Звіт", "Звіт_ЛР3.docx",
        "Розробка серверної частини, TCP-протокол і підключення до БД",
        build_reports.lab3),
}

BODY_FONT = "Times New Roman"
MONO_FONT = "Consolas"
CONTENT_CM = 17.8
VOID = {"br", "img", "meta", "link", "hr"}


# ==========================================================================
# Розбір HTML
# ==========================================================================
class Node:
    __slots__ = ("tag", "attrs", "children")

    def __init__(self, tag, attrs):
        self.tag = tag
        self.attrs = attrs
        self.children = []


class TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root", {})
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, dict(attrs))
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].children.append(Node(tag, dict(attrs)))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def find_first(node, tag):
    for child in node.children:
        if isinstance(child, str):
            continue
        if child.tag == tag:
            return child
        found = find_first(child, tag)
        if found is not None:
            return found
    return None


def find_all(node, tag):
    result = []
    for child in node.children:
        if isinstance(child, str):
            continue
        if child.tag == tag:
            result.append(child)
        result.extend(find_all(child, tag))
    return result


def text_of(node):
    if isinstance(node, str):
        return node
    if node.tag == "br":
        return "\n"
    return "".join(text_of(child) for child in node.children)


def squash(text):
    return re.sub(r"\s+", " ", text)


# ==========================================================================
# Оформлення документа
# ==========================================================================
def apply_font(run, name, size=None, bold=False, italic=False):
    run.font.name = name
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), name)
    if size is not None:
        run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic


def shade(paragraph, color):
    properties = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    properties.append(shd)


def frame(paragraph, color="C9D1D6"):
    properties = paragraph._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    for edge in ("top", "left", "bottom", "right"):
        line = OxmlElement("w:" + edge)
        line.set(qn("w:val"), "single")
        line.set(qn("w:sz"), "4")
        line.set(qn("w:space"), "4")
        line.set(qn("w:color"), color)
        borders.append(line)
    properties.append(borders)


def add_inline(paragraph, node, size=12, bold=False, italic=False):
    for child in node.children:
        if isinstance(child, str):
            value = squash(child)
            if not value:
                continue
            if not paragraph.text.strip():
                value = value.lstrip()
                if not value:
                    continue
            run = paragraph.add_run(value)
            apply_font(run, BODY_FONT, size, bold, italic)
            continue
        if child.tag == "br":
            paragraph.add_run().add_break()
        elif child.tag == "code":
            value = squash(text_of(child)).strip()
            if value:
                run = paragraph.add_run(value)
                apply_font(run, MONO_FONT, 9.5, bold, italic)
        elif child.tag in ("strong", "b"):
            add_inline(paragraph, child, size, True, italic)
        elif child.tag in ("em", "i"):
            add_inline(paragraph, child, size, bold, True)
        else:
            add_inline(paragraph, child, size, bold, italic)


def heading_lines(node):
    lines, current = [], []
    for child in node.children:
        if isinstance(child, str):
            current.append(child)
        elif child.tag == "br":
            lines.append("".join(current))
            current = []
        else:
            current.append(text_of(child))
    lines.append("".join(current))
    return [squash(line).strip() for line in lines if squash(line).strip()]


def add_title_page(doc, lab, topic_text):
    def line(text, size, bold=False, italic=False, before=0, after=0,
             align=WD_ALIGN_PARAGRAPH.CENTER):
        paragraph = doc.add_paragraph()
        paragraph.alignment = align
        paragraph.paragraph_format.space_before = Pt(before)
        paragraph.paragraph_format.space_after = Pt(after)
        paragraph.paragraph_format.first_line_indent = Cm(0)
        paragraph.paragraph_format.line_spacing = 1.15
        run = paragraph.add_run(text)
        apply_font(run, BODY_FONT, size, bold, italic)
        return paragraph

    line("МІНІСТЕРСТВО ОСВІТИ І НАУКИ УКРАЇНИ", 12)
    line("НАЦІОНАЛЬНИЙ УНІВЕРСИТЕТ «ЛЬВІВСЬКА ПОЛІТЕХНІКА»", 12)
    line("Кафедра електронних обчислювальних машин", 12)
    line("Дисципліна «Інженерія програмного забезпечення»", 12, before=8)

    line("ЗВІТ", 16, before=150)
    line("з лабораторної роботи №{0}".format(lab), 12, before=2)
    topic = line("Тема: {0}".format(topic_text), 13, italic=True, before=14)
    topic.paragraph_format.left_indent = Cm(1.2)
    topic.paragraph_format.right_indent = Cm(1.2)
    line(build_reports.VARIANT, 12.5, bold=True, before=16)

    line("Виконала: студентка {0}".format(build_reports.STUDENT), 12,
         before=260, align=WD_ALIGN_PARAGRAPH.RIGHT)
    who = line("Перевірив(ла): ______________________", 12,
               align=WD_ALIGN_PARAGRAPH.RIGHT)
    who.paragraph_format.right_indent = Cm(0.5)
    line("Львів — 2026", 12, before=75)


def add_heading(doc, node):
    lines = heading_lines(node)
    if node.tag == "h1":
        for index, text in enumerate(lines):
            paragraph = doc.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph.paragraph_format.first_line_indent = Cm(0)
            paragraph.paragraph_format.space_before = Pt(0)
            paragraph.paragraph_format.space_after = Pt(2 if index == 0 else 14)
            paragraph.paragraph_format.keep_with_next = True
            if index == 0:
                paragraph.paragraph_format.page_break_before = True
            run = paragraph.add_run(text)
            apply_font(run, BODY_FONT, 16, True)
        return

    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.first_line_indent = Cm(0)
    paragraph.paragraph_format.keep_with_next = True
    if node.tag == "h2":
        paragraph.paragraph_format.space_before = Pt(14)
        paragraph.paragraph_format.space_after = Pt(8)
        size = 14
    else:
        paragraph.paragraph_format.space_before = Pt(10)
        paragraph.paragraph_format.space_after = Pt(6)
        size = 12.5
    add_inline(paragraph, node, size=size, bold=True)


def add_paragraph(doc, node):
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    paragraph.paragraph_format.first_line_indent = Cm(1.25)
    add_inline(paragraph, node, size=12)


def add_list(doc, node):
    for item in node.children:
        if isinstance(item, str) or item.tag != "li":
            continue
        paragraph = doc.add_paragraph(style="List Bullet")
        paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        paragraph.paragraph_format.left_indent = Cm(1.4)
        paragraph.paragraph_format.first_line_indent = Cm(-0.45)
        paragraph.paragraph_format.space_after = Pt(3)
        add_inline(paragraph, item, size=12)


def column_widths(count):
    if count == 3:
        return (0.24, 0.28, 0.48)
    if count == 2:
        return (0.4, 0.6)
    return tuple([1.0 / count] * count)


def add_table(doc, node):
    rows = find_all(node, "tr")
    if not rows:
        return
    cells = [[cell for cell in row.children
              if not isinstance(cell, str) and cell.tag in ("th", "td")]
             for row in rows]
    count = max(len(row) for row in cells)
    table = doc.add_table(rows=len(cells), cols=count)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    widths = column_widths(count)

    for index, width in enumerate(widths):
        table.columns[index].width = Cm(CONTENT_CM * width)

    for row_index, row_cells in enumerate(cells):
        header = row_index == 0
        for column, cell_node in enumerate(row_cells):
            cell = table.cell(row_index, column)
            cell.width = Cm(CONTENT_CM * widths[column])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
            paragraph = cell.paragraphs[0]
            paragraph.paragraph_format.first_line_indent = Cm(0)
            paragraph.paragraph_format.line_spacing = 1.0
            paragraph.paragraph_format.space_after = Pt(1)
            paragraph.paragraph_format.space_before = Pt(1)
            if header:
                shade_cell(cell, "E9EDF0")
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            value = squash(text_of(cell_node)).strip()
            run = paragraph.add_run(value)
            apply_font(run, BODY_FONT, 9.5, header)

    for row in table.rows:
        properties = row._tr.get_or_add_trPr()
        cant_split = OxmlElement("w:cantSplit")
        properties.append(cant_split)
    header_properties = table.rows[0]._tr.get_or_add_trPr()
    repeat = OxmlElement("w:tblHeader")
    repeat.set(qn("w:val"), "true")
    header_properties.append(repeat)

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(0)
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.line_spacing = Pt(6)


def shade_cell(cell, color):
    properties = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    properties.append(shd)


def add_pre(doc, node):
    text = text_of(node).strip("\n")
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.left_indent = Cm(0.3)
    paragraph.paragraph_format.right_indent = Cm(0.3)
    paragraph.paragraph_format.first_line_indent = Cm(0)
    paragraph.paragraph_format.space_before = Pt(4)
    paragraph.paragraph_format.space_after = Pt(8)
    paragraph.paragraph_format.line_spacing = 1.1
    shade(paragraph, "F5F7F8")
    frame(paragraph)
    lines = text.split("\n")
    for index, line in enumerate(lines):
        run = paragraph.add_run(line.rstrip())
        apply_font(run, MONO_FONT, 8.6)
        if index < len(lines) - 1:
            run.add_break()


def add_figure(doc, node):
    image = find_first(node, "img")
    caption = find_first(node, "figcaption")
    if image is None:
        return
    data = base64.b64decode(image.attrs.get("src", "").split(",", 1)[1])
    with Image.open(io.BytesIO(data)) as bitmap:
        width_px, height_px = bitmap.size

    width_cm = CONTENT_CM
    height_cm = width_cm * height_px / width_px
    match = re.search(r"max-height:\s*([\d.]+)mm", image.attrs.get("style", ""))
    if match:
        limit = float(match.group(1)) / 10.0
        if height_cm > limit:
            height_cm = limit
            width_cm = limit * width_px / height_px

    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.first_line_indent = Cm(0)
    paragraph.paragraph_format.space_before = Pt(6)
    paragraph.paragraph_format.space_after = Pt(2)
    paragraph.paragraph_format.keep_with_next = True
    paragraph.add_run().add_picture(io.BytesIO(data), width=Cm(width_cm))

    if caption is not None:
        line = doc.add_paragraph()
        line.alignment = WD_ALIGN_PARAGRAPH.CENTER
        line.paragraph_format.first_line_indent = Cm(0)
        line.paragraph_format.space_after = Pt(10)
        add_inline(line, caption, size=10.5, italic=True)


def make_document():
    document = Document()
    section = document.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(1.8)
    section.left_margin = Cm(1.6)
    section.right_margin = Cm(1.6)

    normal = document.styles["Normal"]
    normal.font.name = BODY_FONT
    normal.font.size = Pt(12)
    rpr = normal.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), BODY_FONT)
    normal.paragraph_format.line_spacing = 1.4
    normal.paragraph_format.space_after = Pt(7)
    return document


BLOCKS = {
    "h1": add_heading,
    "h2": add_heading,
    "h3": add_heading,
    "p": add_paragraph,
    "ul": add_list,
    "table": add_table,
    "pre": add_pre,
    "figure": add_figure,
}


def build(lab=2):
    folder, name, topic, builder = LABS[lab]
    parser = TreeBuilder()
    parser.feed(builder())
    body = find_first(parser.root, "body")
    document = make_document()
    add_title_page(document, lab, topic)
    for node in body.children:
        if isinstance(node, str):
            continue
        if node.tag == "div" and "title" in node.attrs.get("class", ""):
            continue
        handler = BLOCKS.get(node.tag)
        if handler is not None:
            handler(document, node)

    out_dir = os.path.join(build_reports.DOCS, folder)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, name)
    document.save(path)
    return path


def main(argv):
    lab = int(argv[0]) if argv else 2
    path = build(lab)
    print("звіт DOCX: {0} ({1:.0f} КБ)".format(
        path, os.path.getsize(path) / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
