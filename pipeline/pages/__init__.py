"""The shared base for the pages that come after Bahawalpur and Multan: Poora Pakistan first, then Lahore, Karachi, Islamabad,
Faisalabad, Quetta and the north.

One page = one folder, cities/<page>/, read by config.py. Nothing about a page is written in this code: its colours, font, badge,
title plate, sounds, voices and the edits it uses are all in its city.json (see cities/PAGES.md).

reel.py      picks the edit, the voice and the background sound for a reel, and renders it (STYLE "pages.reel" in city.json)
brand.py     what is ours on the picture: badge, title, caption, creator's name, end card
pictures.py  free photos from Wikimedia Commons, with their makers' names
camera.py    how a photo or a clip moves
graphics.py  drawn scenes, such as the turning Earth
sounds.py    background sound, effects and the page's own sound sign
private.py   keeps finished reels in a private draft release, never in this public repository
edits/       one file for each edit
"""
