"""Wayfinding on the Bách khoa campus, from config/wayfinding/ (OpenStreetMap data; no map service is called).
What each module does; no code here.

- ``places``: buildings, rooms, gates and landmarks, and how a text names one (``find``).
- ``graph``: the walking graph and the shortest route between two points.
- ``addresses``: house numbers of the streets around the campus as starting points.
- ``directions``: the answer to «chỉ đường đến X từ Y» (text, Google Maps link, route image action).
- ``render``: the PNG of a route, in data/wayfinding/out (the app serves it at /v1/wayfinding/image/<id>).
- ``next_class``: the next saved class with a room (the study profile graph and the reminder store).
- ``transfers``: the walk between two classes of a day, and whether the break is long enough.
"""
