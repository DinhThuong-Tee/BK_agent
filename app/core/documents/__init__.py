"""Word, PowerPoint, Excel, PDF and text files read and edited as bytes (docs/computer_files.md «Bản sửa»). Nothing here
knows where a file is: the copies are app/core/file_copies.py's.

- ``formats``: which kind a file is; its text as the model reads it; the same file with some of that text changed.
- ``ooxml``: the zip of XML of a Word, PowerPoint or Excel file, and the text of its paragraphs. An edit replaces only the
  bytes of the words that change, so everything else of the file stays as it was.
- ``word_slides``, ``sheets``, ``pdf``: the edits of each kind; ``new_word``: a new Word file from Markdown.
- ``office``: Microsoft Office, when it is on this computer: a file as a PDF, to show its pages, and old formats as new.
"""
