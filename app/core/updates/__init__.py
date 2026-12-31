"""The packaged app keeps itself up to date (docs/packaging_plan.md, 8f; how a version is published: docs/release.md).

``feed``: what the owner offers, signed. ``service``: looks once a day, fetches in the background, installs. ``regulations``:
newer regulations put in place. ``setup_program``: runs the app's own installer. ``opening``: a version that does not open
offers the one before. When it installs by itself from the tray: desktop/quiet_update.py. ``routes``: the page «Ứng dụng».
"""
