# Misty attribution

`misty_belief.py` and `misty_search.py` adapt core algorithms from [Brian Liou's Misty](https://github.com/brianhliou/misty/tree/db06fc7b1e2fd37956af3ecdd1ec0fc59aa11334) at revision `db06fc7b1e2fd37956af3ecdd1ec0fc59aa11334`. The adapted source is available under GPL-3.0-or-later. See `misty-LICENSE.txt` for the license text.

The adaptation uses the course referee for move generation, observations and game outcomes. It bounds belief enumeration and search by the arena clock, uses an in-process evaluation, and optionally blends offline opponent reply statistics into the search. The course referee carries its original attribution and GPL-2.0-or-later notice in `credits.txt`.
