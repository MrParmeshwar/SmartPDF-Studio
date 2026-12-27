# Components used to build the Windows application

The application license covers the project's own code. The notices folder includes upstream package notices, Python's license and GPLv3 and LGPLv3 texts. Some upstream wheels include only short notices. Version links below lead to the package releases. They are an inventory, not a complete corresponding-source mirror.

- PyMuPDF and MuPDF use the AGPL option. See LICENSE and [Artifex](https://artifex.com/licensing).
- PySide6 and shiboken6 use LGPLv3. See the [Qt source archives](https://download.qt.io/archive/qt/) and [Qt for Python](https://code.qt.io/cgit/pyside/pyside-setup.git/). Compatible replacement of shared libraries and reverse engineering for debugging changes are permitted. With the app closed, back up and replace compatible files under 3.0.2/_internal (Qt6*.dll) and its PySide6 and shiboken6 folders or rebuild from source. Test on a separate copy.
- Tesseract and its models are separately installed. The office package does not distribute them.
- Build tooling includes PyInstaller 6.22.3 with its bootloader exception and Inno Setup 6. Python version 3.12.10.
- Before distributing binaries externally, verify corresponding source availability for the exact Qt, MuPDF and other covered builds, nested native dependencies, notices, and distribution method. Publish the application source on its own until this review is complete.

| Package | Version |
| --- | --- |
| [aiohappyeyeballs](https://pypi.org/project/aiohappyeyeballs/2.7.1/) | 2.7.1 |
| [aiohttp](https://pypi.org/project/aiohttp/3.14.5/) | 3.14.5 |
| [aiosignal](https://pypi.org/project/aiosignal/1.4.0/) | 1.4.0 |
| [asn1crypto](https://pypi.org/project/asn1crypto/1.5.1/) | 1.5.1 |
| [attrs](https://pypi.org/project/attrs/26.1.0/) | 26.1.0 |
| [certifi](https://pypi.org/project/certifi/2026.11.20/) | 2026.11.20 |
| [cffi](https://pypi.org/project/cffi/2.1.1/) | 2.1.1 |
| [cryptography](https://pypi.org/project/cryptography/51.0.1/) | 51.0.1 |
| [et_xmlfile](https://pypi.org/project/et_xmlfile/2.0.0/) | 2.0.0 |
| [frozenlist](https://pypi.org/project/frozenlist/1.8.0/) | 1.8.0 |
| [idna](https://pypi.org/project/idna/3.22/) | 3.22 |
| [lxml](https://pypi.org/project/lxml/6.2.1/) | 6.2.1 |
| [multidict](https://pypi.org/project/multidict/7.3.0/) | 7.3.0 |
| [openpyxl](https://pypi.org/project/openpyxl/3.1.5/) | 3.1.5 |
| [oscrypto](https://pypi.org/project/oscrypto/1.3.0/) | 1.3.0 |
| [packaging](https://pypi.org/project/packaging/26.4/) | 26.4 |
| [pillow](https://pypi.org/project/pillow/12.3.0/) | 12.3.0 |
| [propcache](https://pypi.org/project/propcache/0.5.4/) | 0.5.4 |
| [pycparser](https://pypi.org/project/pycparser/3.12/) | 3.12 |
| [pyHanko](https://pypi.org/project/pyHanko/0.38.2/) | 0.38.2 |
| [pyhanko-certvalidator](https://pypi.org/project/pyhanko-certvalidator/0.33.2/) | 0.33.2 |
| [PyMuPDF](https://pypi.org/project/PyMuPDF/1.27.2.3/) | 1.27.2.3 |
| [PySide6_Essentials](https://pypi.org/project/PySide6_Essentials/6.12.1/) | 6.12.1 |
| [pytesseract](https://pypi.org/project/pytesseract/0.3.13/) | 0.3.13 |
| [python-docx](https://pypi.org/project/python-docx/1.2.0/) | 1.2.0 |
| [shiboken6](https://pypi.org/project/shiboken6/6.12.1/) | 6.12.1 |
| [typing_extensions](https://pypi.org/project/typing_extensions/4.16.0/) | 4.16.0 |
| [tzdata](https://pypi.org/project/tzdata/2026.6/) | 2026.6 |
| [tzlocal](https://pypi.org/project/tzlocal/5.4.5/) | 5.4.5 |
| [uritools](https://pypi.org/project/uritools/7.0.3/) | 7.0.3 |
| [yarl](https://pypi.org/project/yarl/1.25.1/) | 1.25.1 |
