# Traffic Legal Library — Vietnamese Traffic Law Library

Traffic Legal Library is a lightweight desktop application built entirely with the **Python standard library** (`tkinter`, `json`, `re`, `unicodedata`, and `dataclasses`). It **requires no third-party packages**, **does not require a virtual environment**, and **does not use a database such as SQLite or SQL**.

## Project Structure

- `main.py`: application entry point.
- `config.py`: path configuration and the `ensure_directories()` helper.
- `run.bat`: launch the application on Windows with a double-click.
- `core/`:
  - `models.py`: data types `UnitType`, `DocumentRecord`, and `LegalUnitRecord`.
  - `algorithms.py`: binary search (`binary_search_by_id`) and inverted-index algorithms (`build_inverted_index`, `query_inverted_index`).
  - `document_parser.py`: reads `.txt` files page by page and parses the `Chapter → Article → Clause → Point` structure.
  - `topic_classifier.py`: classifies topics and legal roles using keywords.
  - `simple_query.py`: maps common scenarios to search terms and normalizes Vietnamese text without diacritics.
  - `library_store.py`: the `LibraryStore` class manages documents, pages, legal units, search history, and saved results in JSON (`data/library.json`).
- `gui/`: the `Tkinter` interface (`app.py` contains `TrafficLawApp`; `main_window.py` contains `MainWindow`).
- `data/documents/`: `.txt` files containing laws and decrees (`55-vbhn-vpqh.txt`, `168-nd-cp.txt`, and `238-ndcp.txt`).

## Requirements and How to Run

1. Install **Python 3.10 or later**, keeping the **Tkinter** option enabled and selecting **Add python.exe to PATH**.
2. Double-click **`run.bat`** or run:

```powershell
python main.py
```

On the first run, if `data/library.json` does not exist, the application automatically imports all `.txt` files from `data/documents/`.

## Main Features

- **Search dashboard**: quickly search by keyword or choose a common scenario.
- **Common topics**: browse legal provisions grouped into nine common traffic topics.
- **Keyword search**: search Vietnamese text with or without diacritics; match *All words*, *Any word*, or an *Exact phrase*; recognize references such as `Article X, Clause Y, Point Z`; filter by document, topic, unit type, or legal role; highlight search terms; and adjust text size with `A−` and `A+`.
- **Saved results**: save citations to revisit or copy later.
- **Legal documents**: manage documents, import additional `.txt` files, or rescan the `data/documents/` directory.
- **Article–Clause–Point structure**: browse the document tree and read content with its context.
- **Page-by-page document reader**: read each document page within the application.
