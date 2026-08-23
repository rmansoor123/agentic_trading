"""Pure indicator math and flag classification (no web/IO).

Technical functions operate on pandas Series/DataFrame and return a float or a
small dict, or None when there is insufficient history. Flag classification and
assembly live in `flags.py`; relative-strength helpers in `relative.py`.
"""
