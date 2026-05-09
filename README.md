# Bionic Synth PDF 📖⚡

A specialized Python utility that converts standard PDF files into a **Bionic Reading** format using **Synthetic Bold** rendering.

---

## 🌟 Overview

Most Bionic Reading converters work by extracting text, bolding parts of words, and re-generating a PDF. This often results in broken layouts, lost images, or altered fonts. 

**Bionic Synth** is different. It performs a surgical modification of the PDF's internal **Content Stream**. Instead of changing the font or reflowing text, it uses PDF **Text Rendering Mode 2 (Fill + Stroke)** to synthetically thicken the prefix of every word.

### Why this approach?
- **Perfect Layout Preservation:** Every image, margin, and line break stays exactly where it was.
- **No Font Dependencies:** It works by "stroking" the existing glyphs, so you don't need to install bold versions of the original fonts.
- **Native PDF Performance:** The resulting file is a standard PDF that remains searchable and selectable.

---

## 🛠 Features

- **Zero Reflow:** Maintaining the exact visual integrity of the document.
- **Smart Bionic Algorithm:** Dynamically calculates prefix length based on word size.
- **Low-Level Stream Editing:** Directly manipulates PDF operators (`Tj`, `TJ`, `Tr`, `w`).
- **Efficient Processing:** Uses `zlib` for stream compression and `pypdf` for structure handling.

---

## 🚀 Getting Started

### Prerequisites
- Python 3.8+
- `pypdf` library

### Installation
```bash
pip install pypdf
